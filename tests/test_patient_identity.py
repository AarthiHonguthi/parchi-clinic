"""A patient is phone + name: one phone (a family's, or the one demo phone) holds several."""

import sqlite3

import pytest

PHONE = "9876512345"


def reg(client, name=None, phone=PHONE):
    body = {"phone": phone} | ({"name": name} if name is not None else {})
    return client.post("/api/patients/register", json=body).json()


def test_same_phone_new_name_is_a_new_patient(client):
    a = reg(client, "Trishna")
    b = reg(client, "Demo_Patient")
    assert a["new"] and b["new"]
    assert a["patient"]["id"] != b["patient"]["id"]
    assert b["patient"]["name"] == "Demo_Patient"


def test_same_phone_same_name_is_the_same_patient(client):
    a = reg(client, "Asha Rani")
    b = reg(client, "  asha rani ")
    assert not b["new"]
    assert b["patient"]["id"] == a["patient"]["id"]
    assert b["patient"]["name"] == "Asha Rani"  # the stored name is kept as first written


def test_no_name_brings_back_the_latest_patient_on_that_phone(client):
    reg(client, "Ravi")
    latest = reg(client, "Meena")
    again = reg(client)
    assert not again["new"]
    assert again["patient"]["id"] == latest["patient"]["id"]


def test_no_name_on_a_new_phone_still_registers(client):
    r = reg(client, phone="9876512399")
    assert r["new"] and r["patient"]["name"] is None


def test_each_patient_on_a_shared_phone_has_their_own_consent_and_history(client):
    a = reg(client, "Kamla")["patient"]["id"]
    b = reg(client, "Sunil")["patient"]["id"]
    client.post(f"/api/patients/{a}/consent", json={"yes": True})
    people = {p["id"]: p for p in client.get("/api/patients").json()}
    assert people[a]["consent_at"] and not people[b]["consent_at"]


def test_database_refuses_a_duplicate_phone_and_name(client):
    from app import config

    conn = sqlite3.connect(config.DATA_DIR / "parchi.db")
    conn.execute(
        "INSERT INTO patient (clinic_id, phone, name) VALUES (1, ?, 'Gita')", ("9876512377",)
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO patient (clinic_id, phone, name) VALUES (1, ?, ' GITA')", ("9876512377",)
        )
    conn.close()
