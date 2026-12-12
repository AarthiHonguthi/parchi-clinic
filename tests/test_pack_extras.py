"""Medicines the pharmacist adds while packing: bill, stock, and what the patient never sees."""

import pytest


def approved_visit(client, phone="9876500061"):
    pid = client.post(
        "/api/patients/register", json={"phone": phone, "name": "Lily", "age": 34}
    ).json()["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Dolo 650 subah shaam paanch din"},
    )
    client.post(f"/api/visits/{vid}/end")
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    return pid, vid


def medicine(client, brand):
    return next(m for m in client.get("/api/shelf").json() if m["brand"] == brand)


def test_extra_shows_in_packing_with_price_and_stock(client):
    _, vid = approved_visit(client)
    crocin = medicine(client, "Crocin 500")
    r = client.post(f"/api/pharmacy/{vid}/extras", json={"medicine_id": crocin["id"], "qty": 4})
    assert r.status_code == 200
    row = r.json()[0]
    assert (row["brand"], row["qty"], row["price_paise"]) == (
        "Crocin 500",
        4,
        crocin["price_paise"],
    )
    order = next(v for v in client.get("/api/pharmacy/packing").json() if v["id"] == vid)
    assert [e["brand"] for e in order["extras"]] == ["Crocin 500"]
    assert order["extras"][0]["in_stock"] == crocin["stock"]


def test_adding_the_same_medicine_again_sets_the_quantity(client):
    _, vid = approved_visit(client)
    crocin = medicine(client, "Crocin 500")["id"]
    client.post(f"/api/pharmacy/{vid}/extras", json={"medicine_id": crocin, "qty": 2})
    rows = client.post(f"/api/pharmacy/{vid}/extras", json={"medicine_id": crocin, "qty": 6}).json()
    assert [(e["qty"]) for e in rows] == [6]


def test_give_bills_and_takes_stock_for_extras(client):
    _, vid = approved_visit(client)
    crocin = medicine(client, "Crocin 500")
    dolo_before = medicine(client, "Dolo 650")["stock"]
    client.post(f"/api/pharmacy/{vid}/extras", json={"medicine_id": crocin["id"], "qty": 5})
    give = client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "x-1"}).json()
    lines = {ln["brand"]: ln for ln in give["bill"]["lines"]}
    assert lines["Dolo 650"]["qty"] == 10 and not lines["Dolo 650"].get("extra")
    assert lines["Crocin 500"]["qty"] == 5 and lines["Crocin 500"]["extra"] is True
    assert lines["Crocin 500"]["amount_paise"] == 5 * crocin["price_paise"]
    assert give["bill"]["total_paise"] == 10 * 200 + 5 * crocin["price_paise"]
    assert medicine(client, "Crocin 500")["stock"] == crocin["stock"] - 5
    assert medicine(client, "Dolo 650")["stock"] == dolo_before - 10


def test_extra_beyond_stock_stays_pending(client):
    _, vid = approved_visit(client)
    azithral = medicine(client, "Azithral 500")
    client.post(
        f"/api/pharmacy/{vid}/extras",
        json={"medicine_id": azithral["id"], "qty": azithral["stock"] + 3},
    )
    give = client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "x-2"}).json()
    line = next(ln for ln in give["bill"]["lines"] if ln["brand"] == "Azithral 500")
    assert line["qty"] == azithral["stock"] and line["pending"] == 3


def test_extras_never_reach_the_patient(client):
    pid, vid = approved_visit(client)
    crocin = medicine(client, "Crocin 500")["id"]
    client.post(f"/api/pharmacy/{vid}/extras", json={"medicine_id": crocin, "qty": 5})
    client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "x-3"})
    texts = " ".join(m["text"] for m in client.get(f"/api/messages/{pid}").json()["messages"])
    assert "Dolo 650" in texts
    assert "Crocin" not in texts
    visit = client.get(f"/api/visits/{vid}").json()
    assert [i["brand"] for i in visit["items"]] == ["Dolo 650"]


def test_remove_extra_before_packing(client):
    _, vid = approved_visit(client)
    crocin = medicine(client, "Crocin 500")["id"]
    extra = client.post(
        f"/api/pharmacy/{vid}/extras", json={"medicine_id": crocin, "qty": 2}
    ).json()
    assert client.delete(f"/api/pharmacy/extras/{extra[0]['id']}").status_code == 200
    give = client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "x-4"}).json()
    assert [ln["brand"] for ln in give["bill"]["lines"]] == ["Dolo 650"]


def test_extras_only_on_an_order_waiting_to_be_packed(client):
    pid = client.post("/api/patients/register", json={"phone": "9876500062"}).json()["patient"][
        "id"
    ]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    draft = client.post(f"/api/patients/{pid}/queue").json()["id"]
    crocin = medicine(client, "Crocin 500")["id"]
    body = {"medicine_id": crocin, "qty": 1}
    assert client.post(f"/api/pharmacy/{draft}/extras", json=body).status_code == 409
    _, vid = approved_visit(client)
    client.post(f"/api/pharmacy/{vid}/give", json={"request_id": "x-5"})
    assert client.post(f"/api/pharmacy/{vid}/extras", json=body).status_code == 409


@pytest.mark.parametrize("qty", [0, -2, 1000])
def test_extra_quantity_is_checked(client, qty):
    _, vid = approved_visit(client)
    crocin = medicine(client, "Crocin 500")["id"]
    body = {"medicine_id": crocin, "qty": qty}
    assert client.post(f"/api/pharmacy/{vid}/extras", json=body).status_code == 400


def test_only_the_pharmacist_can_add_extras(anon):
    from tests.conftest import STAFF_IDS

    for role in ("doctor", "compounder"):
        anon.post(
            "/api/auth/login",
            json={"role": role, "staff_id": STAFF_IDS[role], "password": "demo1234"},
        )
        r = anon.post("/api/pharmacy/1/extras", json={"medicine_id": 1, "qty": 1})
        assert r.status_code == 403
