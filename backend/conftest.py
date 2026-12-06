import re

import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlmodel.pool import StaticPool

from main import app, get_session


def _owner_named_in(url, kwargs):
    """The owner id a request is about: in the path, the query or the JSON body (else None)."""
    match = re.search(r"/owners/(\d+)", str(url)) or re.search(r"owner_id=(\d+)", str(url))
    if match:
        return int(match.group(1))
    for key in ("params", "json"):
        data = kwargs.get(key)
        if isinstance(data, dict) and isinstance(data.get("owner_id"), int):
            return data["owner_id"]
    return None


class SigningClient(TestClient):
    """A test client that signs in by itself, so ordinary tests don't have to send codes.

    It remembers the access code returned when an owner is created. A request that names an
    owner (/owners/3/..., owner_id=3) is sent with that owner's code; any other request
    (/pets/..., /tasks/...) uses the code of the owner most recently named or created.
    A test that sets its own Authorization header is left alone.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.codes = {}  # owner id -> access code
        self.current = None  # the code used when a request doesn't name an owner

    def request(self, method, url, *args, **kwargs):
        headers = dict(kwargs.get("headers") or {})
        if not any(name.lower() == "authorization" for name in headers):
            owner_id = _owner_named_in(url, kwargs)
            if owner_id in self.codes:
                self.current = self.codes[owner_id]
            if self.current:
                headers["Authorization"] = f"Bearer {self.current}"
                kwargs["headers"] = headers

        response = super().request(method, url, *args, **kwargs)

        if method.upper() == "POST" and str(url) == "/owners" and response.status_code == 200:
            body = response.json()
            self.codes[body["id"]] = body["access_code"]
            self.current = body["access_code"]
        return response


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session):
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    client = SigningClient(app)
    yield client
    app.dependency_overrides.clear()


@pytest.fixture(name="anon")
def anon_fixture(client):
    """A client that never sends an access code. (Uses `client` so the test database is set up.)"""
    return TestClient(app)

@pytest.fixture(name="signed_in")
def signed_in_fixture(client):
    """Creates an owner (id 1 in a fresh test database) and signs the client in as them.
    For tests that only need *someone* signed in, e.g. to ask about an id that doesn't exist."""
    return client.post("/owners", json={"name": "Signed In"}).json()["id"]