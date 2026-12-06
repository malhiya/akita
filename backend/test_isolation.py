from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute

from main import app, get_ai_client, get_current_owner

PET = {"name": "Kat", "species": "Cat", "age": 3}

# The only routes that work without an access code.
PUBLIC_ROUTES = {
    ("GET", "/"),
    ("POST", "/owners"),
    ("GET", "/share/{token}/schedule"),
    ("GET", "/share/{token}/calendar.ics"),
}


def day(offset=0):
    return (date.today() + timedelta(days=offset)).isoformat()


def task_body(name="walk", time="08:00"):
    return {
        "name": name, "category": "walk", "priority": "high", "duration_minutes": 30,
        "scheduled_time": time, "start_date": day(), "frequency": "once",
    }


def bearer(code):
    return {"Authorization": f"Bearer {code}"}


def sign_up(client, name):
    body = client.post("/owners", json={"name": name}).json()
    return SimpleNamespace(id=body["id"], headers=bearer(body["access_code"]))


@pytest.fixture(autouse=True)
def no_ai(client):
    app.dependency_overrides[get_ai_client] = lambda: None
    yield
    app.dependency_overrides.pop(get_ai_client, None)


@pytest.fixture(name="world")
def world_fixture(client):
    """Alex owns a pet with two tasks. Sam is a second, separate owner."""
    a = sign_up(client, "Alex")
    b = sign_up(client, "Sam")
    pet = client.post(f"/owners/{a.id}/pets", json=PET, headers=a.headers).json()["id"]
    task = client.post(f"/pets/{pet}/tasks", json=task_body("walk"), headers=a.headers).json()["id"]
    task2 = client.post(
        f"/pets/{pet}/tasks", json=task_body("feed", "09:00"), headers=a.headers
    ).json()["id"]
    return SimpleNamespace(a=a, b=b, pet=pet, task=task, task2=task2)


# ---------- one owner can't reach another's data (Sam tries Alex's) ----------

def test_someone_elses_owner_id_answers_like_one_that_does_not_exist(client, world):
    theirs = client.get(f"/owners/{world.a.id}", headers=world.b.headers)
    missing = client.get("/owners/9999", headers=world.b.headers)
    assert theirs.status_code == missing.status_code == 404
    assert theirs.json() == missing.json()


def test_an_owner_can_look_up_themselves(client, world):
    res = client.get(f"/owners/{world.a.id}", headers=world.a.headers)
    assert res.status_code == 200 and res.json()["name"] == "Alex"


def test_another_owner_cannot_list_or_add_pets(client, world):
    h = world.b.headers
    assert client.get(f"/owners/{world.a.id}/pets", headers=h).status_code == 404
    assert client.post(f"/owners/{world.a.id}/pets", json=PET, headers=h).status_code == 404
    pets = client.get(f"/owners/{world.a.id}/pets", headers=world.a.headers).json()
    assert [p["name"] for p in pets] == ["Kat"]


def test_another_owner_cannot_change_or_delete_a_pet(client, world):
    h = world.b.headers
    assert client.patch(f"/pets/{world.pet}", json={"name": "Hacked"}, headers=h).status_code == 404
    assert client.delete(f"/pets/{world.pet}", headers=h).status_code == 404
    pets = client.get(f"/owners/{world.a.id}/pets", headers=world.a.headers).json()
    assert [p["name"] for p in pets] == ["Kat"]


def test_another_owner_cannot_see_or_add_tasks_on_a_pet(client, world):
    h = world.b.headers
    assert client.get(f"/pets/{world.pet}/tasks", headers=h).status_code == 404
    assert client.post(f"/pets/{world.pet}/tasks", json=task_body(), headers=h).status_code == 404
    assert client.get(f"/owners/{world.a.id}/tasks", headers=h).status_code == 404
    tasks = client.get(f"/owners/{world.a.id}/tasks", headers=world.a.headers).json()
    assert len(tasks) == 2


def test_another_owner_cannot_read_change_or_delete_a_task(client, world):
    h = world.b.headers
    assert client.get(f"/tasks/{world.task}", headers=h).status_code == 404
    assert client.patch(f"/tasks/{world.task}", json={"name": "Hacked"}, headers=h).status_code == 404
    assert client.delete(f"/tasks/{world.task}", headers=h).status_code == 404
    mine = client.get(f"/tasks/{world.task}", headers=world.a.headers)
    assert mine.status_code == 200 and mine.json()["name"] == "walk"


def test_another_owner_cannot_read_schedule_conflicts_or_busy_time(client, world):
    h = world.b.headers
    query = {"owner_id": world.a.id, "start": day(), "end": day(7)}
    assert client.get("/schedule", params=query, headers=h).status_code == 404
    assert client.get("/conflicts", params=query, headers=h).status_code == 404
    busy = {"start": day(), "end": day(7)}
    assert client.get(f"/owners/{world.a.id}/busy", params=busy, headers=h).status_code == 404


def test_another_owner_cannot_upload_or_clear_a_calendar(client, world):
    h = world.b.headers
    upload = {"ics": "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", "tz": "UTC"}
    assert client.post(f"/owners/{world.a.id}/calendar", json=upload, headers=h).status_code == 404
    assert client.delete(f"/owners/{world.a.id}/calendar", headers=h).status_code == 404


def test_another_owner_cannot_parse_notes_or_ask_for_fixes_in_your_name(client, world):
    h = world.b.headers
    parse = {"owner_id": world.a.id, "text": "walk Kat every day at 8am"}
    assert client.post("/parse", json=parse, headers=h).status_code == 404
    suggest = {
        "owner_id": world.a.id, "a_task_ids": [world.task], "b_task_ids": [], "dates": [day()],
    }    
    assert client.post("/conflicts/suggest", json=suggest, headers=h).status_code == 404


def test_another_owner_cannot_link_your_tasks(client, world):
    res = client.post(
        "/tasks/link", json={"task_ids": [world.task, world.task2]}, headers=world.b.headers
    )
    assert res.status_code == 404
    assert client.get(f"/tasks/{world.task}", headers=world.a.headers).json()["group_id"] is None


def test_your_own_task_cannot_be_linked_with_someone_elses(client, world):
    pet = client.post(f"/owners/{world.b.id}/pets", json=PET, headers=world.b.headers).json()["id"]
    mine = client.post(f"/pets/{pet}/tasks", json=task_body(), headers=world.b.headers).json()["id"]
    res = client.post(
        "/tasks/link", json={"task_ids": [mine, world.task]}, headers=world.b.headers
    )
    assert res.status_code == 404


def test_another_owner_cannot_manage_your_share_link(client, world):
    token = client.post(f"/owners/{world.a.id}/share", headers=world.a.headers).json()["token"]
    h = world.b.headers
    assert client.get(f"/owners/{world.a.id}/share", headers=h).status_code == 404
    assert client.post(f"/owners/{world.a.id}/share", headers=h).status_code == 404
    assert client.delete(f"/owners/{world.a.id}/share", headers=h).status_code == 404
    assert client.get(f"/owners/{world.a.id}/share", headers=world.a.headers).json() == {"token": token}
    assert client.get(f"/share/{token}/calendar.ics").status_code == 200


# ---------- no code, or a wrong one ----------

def locked_routes(w):
    a, pet, task = w.a.id, w.pet, w.task
    window = {"start": day(), "end": day(7)}
    return [
        ("get", "/me", {}),
        ("get", f"/owners/{a}", {}),
        ("post", f"/owners/{a}/pets", {"json": PET}),
        ("get", f"/owners/{a}/pets", {}),
        ("patch", f"/pets/{pet}", {"json": {"name": "X"}}),
        ("delete", f"/pets/{pet}", {}),
        ("post", f"/pets/{pet}/tasks", {"json": task_body()}),
        ("get", f"/pets/{pet}/tasks", {}),
        ("get", f"/tasks/{task}", {}),
        ("patch", f"/tasks/{task}", {"json": {"name": "X"}}),
        ("delete", f"/tasks/{task}", {}),
        ("get", f"/owners/{a}/tasks", {}),
        ("get", "/schedule", {"params": {"owner_id": a, **window}}),
        ("get", "/conflicts", {"params": {"owner_id": a, **window}}),
        ("post", "/conflicts/suggest", {"json": {
            "owner_id": a, "a_task_ids": [task], "b_task_ids": [], "dates": [day()],
        }}),
        ("post", f"/owners/{a}/calendar", {"json": {"ics": "x", "tz": "UTC"}}),
        ("get", f"/owners/{a}/busy", {"params": window}),
        ("delete", f"/owners/{a}/calendar", {}),
        ("post", "/tasks/link", {"json": {"task_ids": [task, w.task2]}}),
        ("post", "/parse", {"json": {"owner_id": a, "text": "walk Kat daily"}}),
        ("get", f"/owners/{a}/share", {}),
        ("post", f"/owners/{a}/share", {}),
        ("delete", f"/owners/{a}/share", {}),
    ]


@pytest.mark.parametrize(
    "headers",
    [{}, bearer("ABCD-EFGH-JKLM-NPQR-STUV")],
    ids=["no code", "wrong code"],
)
def test_every_locked_route_answers_401_without_a_valid_code(anon, world, headers):
    for method, path, kwargs in locked_routes(world):
        res = getattr(anon, method)(path, headers=headers, **kwargs)
        assert res.status_code == 401, f"{method.upper()} {path} answered {res.status_code}"


def test_public_routes_need_no_code(anon, client):
    assert anon.get("/").status_code == 200
    assert anon.post("/owners", json={"name": "Sam"}).status_code == 200
    assert anon.get("/share/nope/calendar.ics").status_code == 404
    window = {"start": day(), "end": day(7)}
    assert anon.get("/share/nope/schedule", params=window).status_code == 404


def _checks_the_code(dependant):
    return any(d.call is get_current_owner or _checks_the_code(d) for d in dependant.dependencies)


def test_every_route_is_locked_unless_it_is_on_the_public_list():
    """Fails when a route is added without a lock, so a forgotten one can't slip through."""
    unlocked = {
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute) and not _checks_the_code(route.dependant)
        for method in route.methods
    }
    assert unlocked == PUBLIC_ROUTES