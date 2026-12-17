"""End to end through the API with no keys, against a real SQLite file. No mocks."""

import sqlite3

import pytest

from app import db


def register(client, phone="9876500011", consent=True):
    r = client.post(
        "/api/patients/register", json={"phone": phone, "name": "Lily", "age": 34}
    ).json()
    pid = r["patient"]["id"]
    if consent:
        client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    return pid


def visit_with(client, lines, phone="9876500011"):
    pid = register(client, phone)
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    for speaker, text in lines:
        client.post(f"/api/visits/{vid}/lines", json={"speaker": speaker, "text": text})
    return pid, vid, client.post(f"/api/visits/{vid}/end").json()


def test_seeded_clinic(client):
    shelf = client.get("/api/shelf").json()
    assert len(shelf) == 40  # 14 demo medicines + 26 common clinic medicines with prices
    pan = next(m for m in shelf if m["brand"] == "Pan 40")
    assert pan["expired_stock"] == 10  # the expired batch is there, but not usable stock
    assert pan["stock"] == 60


def test_no_recording_without_consent(client):
    pid = register(client, consent=False)
    assert client.post(f"/api/patients/{pid}/queue").status_code == 403


def test_spoken_phone_registration(client):
    r = client.post(
        "/api/patients/register", json={"phone": "nau aath saat chhe paanch zero zero zero nau nau"}
    )
    assert r.status_code == 200
    assert r.json()["patient"]["phone"] == "9876500099"


def test_full_visit_no_keys(client):
    pid, vid, d = visit_with(
        client,
        [
            ("Patient", "Main Combiflam le raha tha"),
            ("Doctor", "Dolo 650 subah shaam khane ke baad paanch din"),
            ("Doctor", "Pan subah khali pet"),
        ],
    )
    assert d["provider"] == "rules"
    assert d["patient_mentioned"] == ["Combiflam"]
    assert [i["status"] for i in d["items"]] == ["green", "yellow"]

    # The gate: the server refuses while a row is yellow.
    assert client.post(f"/api/visits/{vid}/approve").status_code == 409
    assert vid not in [v["id"] for v in client.get("/api/pharmacy/packing").json()]

    pan = d["items"][1]
    pan40 = next(o for o in pan["options"] if o["brand"] == "Pan 40")
    client.patch(
        f"/api/visits/{vid}/items/{pan['id']}",
        json={"medicine_id": pan40["medicine_id"], "days": 7},
    )
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    client.post(f"/api/visits/{vid}/approve")  # double tap: nothing is sent twice

    # The doctor's approval sends the parchi: PDF and voice note, before the pharmacist acts.
    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    assert [m["kind"] for m in msgs].count("pdf") == 1
    voice = next(m for m in msgs if m["kind"] == "voice")
    assert "Dolo 650, subah aur raat, khane ke baad, paanch din" in voice["text"]
    assert "Combiflam" not in voice["text"]

    give = client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "r-1"}).json()
    lines = {ln["brand"]: ln for ln in give["bill"]["lines"]}
    assert lines["Dolo 650"]["qty"] == 10
    assert lines["Pan 40"]["batches"][0]["batch_no"] == "P-2504"  # expired P-2207 skipped
    assert give["bill"]["total_paise"] == 10 * 200 + 7 * 700

    # Double tap: same request_id gives the same bill, stock moves once.
    again = client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "r-1"}).json()
    assert again["repeat"] is True
    dolo = next(m for m in client.get("/api/shelf").json() if m["brand"] == "Dolo 650")
    assert dolo["stock"] == 110

    after = client.get(f"/api/messages/{pid}").json()["messages"]
    assert len(after) == len(msgs)  # giving the medicines sends nothing new


def test_red_row_for_medicine_not_on_shelf(client):
    _, vid, d = visit_with(client, [("Doctor", "Augmentin do baar paanch din")])
    assert d["items"][0]["status"] == "red"
    # Not on this clinic's shelf: nothing reaches the pharmacist or the patient.
    assert client.post(f"/api/visits/{vid}/approve").status_code == 409
    assert vid not in [v["id"] for v in client.get("/api/pharmacy/packing").json()]
    # The doctor removes the row; with nothing left there is nothing to approve.
    client.delete(f"/api/visits/{vid}/items/{d['items'][0]['id']}")
    assert client.post(f"/api/visits/{vid}/approve").status_code == 409


def test_same_as_last_time(client):
    r = client.post(
        "/api/patients/register", json={"phone": "9876500003"}
    ).json()  # seeded, consented
    pid = r["patient"]["id"]
    last = client.get(f"/api/patients/{pid}/last").json()
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    v = client.post(f"/api/visits/{vid}/same-as-last").json()
    assert [i["brand"] for i in v["items"]] == [i["brand"] for i in last["items"]]
    assert all(i["status"] in ("green", "yellow") for i in v["items"])


def test_correction_counts_toward_error_rate(client):
    _, vid, d = visit_with(client, [("Doctor", "Dolo 650 subah shaam paanch din")])
    crocin = next(m for m in client.get("/api/shelf").json() if m["brand"] == "Crocin 500")
    client.patch(
        f"/api/visits/{vid}/items/{d['items'][0]['id']}", json={"medicine_id": crocin["id"]}
    )
    client.post(f"/api/visits/{vid}/approve")
    assert client.get("/api/stats").json()["drug_name_corrections"] == 1


def test_stock_ledger_is_append_only(client):
    client.get("/api/health")
    with db.session() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE stock_movement SET delta = 999")


def test_pharmacist_phrases(client):
    assert (
        client.post("/api/pharmacy/command", json={"text": "pack ho gaya"}).json()["action"]
        == "ready"
    )
    r = client.post("/api/pharmacy/command", json={"text": "kal dekhenge"}).json()
    assert r["action"] is None
    assert r["message"] == "Didn't catch that. Say it again."


def test_final_transcript_keeps_voice_hints_from_live_clips(client):
    from app.modules.visits import service

    r = client.post("/api/patients/register", json={"phone": "9876500002"}).json()
    vid = client.post(f"/api/patients/{r['patient']['id']}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    doc, pat = [1.0, 0.0, 0.1], [0.0, 1.0, 0.1]
    client.post(
        f"/api/visits/{vid}/lines", json={"text": "kya hua", "voiceprint": doc, "t0": 0, "t1": 4}
    )
    client.post(
        f"/api/visits/{vid}/lines", json={"text": "bukhar", "voiceprint": pat, "t0": 4, "t1": 9}
    )
    segments = [
        {"start": 0.5, "end": 3.5, "text": "Haan bataiye, kya hua?", "unclear": False},
        {"start": 4.5, "end": 8.5, "text": "Mujhe do din se bukhar hai", "unclear": False},
    ]
    with db.session() as conn:
        assert service.use_final_transcript(conn, vid, segments) == 2
        lines = service._raw_lines(conn, vid)
    assert [ln["text"] for ln in lines] == ["Haan bataiye, kya hua?", "Mujhe do din se bukhar hai"]
    assert lines[0]["vp"] == doc and lines[1]["vp"] == pat
    assert [ln["speaker"] for ln in lines] == ["Doctor", "Patient"]


def test_history_and_parchi_link(client, anon):
    # Farida's approved visit (seed) is given; the patient's parchi link works.
    packing = client.get("/api/pharmacy/packing").json()
    vid = packing[0]["id"]
    pid = packing[0]["patient_id"]
    client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "hist-1"})
    h = client.get(f"/api/patients/{pid}/history").json()
    assert [v["id"] for v in h["visits"]][0] == vid
    assert "transcript" not in h["visits"][0]
    page = client.get(h["visits"][0]["parchi"])
    assert page.status_code == 200 and "Glycomet 500" in page.text
    link = h["visits"][0]["patient_link"]
    assert anon.get(link).status_code == 200  # the patient needs no sign-in
    assert anon.get(link[:-3] + "xyz").status_code == 404  # tampered link


def test_compounder_cannot_open_medical_history(anon):
    anon.post(
        "/api/auth/login",
        json={"role": "compounder", "staff_id": "CMP-001", "password": "demo1234"},
    )
    assert anon.get("/api/patients/1/history").status_code == 403
