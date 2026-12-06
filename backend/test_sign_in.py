import re

from models import Owner

CODE_SHAPE = r"[A-HJ-NP-Z2-9]{4}(-[A-HJ-NP-Z2-9]{4}){4}"


def bearer(code):
    return {"Authorization": f"Bearer {code}"}


def make_owner(client, name="Sam"):
    body = client.post("/owners", json={"name": name}).json()
    return body["id"], body["access_code"]


def wrong_version(code):
    return code[:-1] + ("A" if code[-1] != "A" else "B")


def test_creating_an_owner_returns_the_code_once(client):
    res = client.post("/owners", json={"name": "Sam"})
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "Sam" and body["id"]
    assert re.fullmatch(CODE_SHAPE, body["access_code"])
    assert "access_code_hash" not in body


def test_looking_up_an_owner_never_shows_the_hash(client):
    owner_id, _ = make_owner(client)
    res = client.get(f"/owners/{owner_id}")
    assert res.status_code == 200
    assert set(res.json()) == {"id", "name"}


def test_me_returns_the_owner_for_a_valid_code(client):
    owner_id, code = make_owner(client)
    res = client.get("/me", headers=bearer(code))
    assert res.status_code == 200
    assert res.json() == {"id": owner_id, "name": "Sam"}


def test_me_forgives_lower_case_and_missing_dashes(client):
    owner_id, code = make_owner(client)
    typed = code.lower().replace("-", "")
    res = client.get("/me", headers=bearer(typed))
    assert res.status_code == 200
    assert res.json()["id"] == owner_id


def test_each_code_signs_in_its_own_owner(client):
    a_id, a_code = make_owner(client, "Sam")
    b_id, b_code = make_owner(client, "Alex")
    assert client.get("/me", headers=bearer(a_code)).json() == {"id": a_id, "name": "Sam"}
    assert client.get("/me", headers=bearer(b_code)).json() == {"id": b_id, "name": "Alex"}


def test_me_without_a_code_is_401(client):
    assert client.get("/me").status_code == 401


def test_me_with_a_wrong_code_is_401(client):
    _, code = make_owner(client)
    assert client.get("/me", headers=bearer(wrong_version(code))).status_code == 401


def test_me_with_the_wrong_scheme_is_401(client):
    _, code = make_owner(client)
    res = client.get("/me", headers={"Authorization": f"Basic {code}"})
    assert res.status_code == 401


def test_a_401_tells_the_client_to_send_a_bearer_code(client):
    res = client.get("/me")
    assert res.headers["www-authenticate"] == "Bearer"


def test_owners_created_before_codes_cannot_sign_in(client, session):
    session.add(Owner(name="Old owner"))   # no access code hash
    session.commit()
    res = client.get("/me", headers=bearer("ABCD-EFGH-JKLM-NPQR-STUV"))
    assert res.status_code == 401


def test_the_sign_in_error_does_not_say_whether_a_code_exists(client, anon):
    _, code = make_owner(client)
    missing = anon.get("/me")
    wrong = anon.get("/me", headers=bearer(wrong_version(code)))
    assert missing.json() == wrong.json()