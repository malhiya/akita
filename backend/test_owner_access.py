import re

import pytest
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from models import Owner
from owner_access import (
    create_owner, format_code, hash_code, new_access_code, normalize, owner_for_code,
)

CODE_SHAPE = r"[A-HJ-NP-Z2-9]{4}(-[A-HJ-NP-Z2-9]{4}){4}"


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def test_codes_are_five_groups_of_four_without_confusing_characters():
    assert re.fullmatch(CODE_SHAPE, new_access_code())


def test_codes_are_different_each_time():
    assert len({new_access_code() for _ in range(200)}) == 200


def test_format_groups_in_fours():
    assert format_code("ABCDEFGHJKLMNPQRSTUV") == "ABCD-EFGH-JKLM-NPQR-STUV"


def test_normalize_forgives_case_spaces_and_dashes():
    assert normalize(" abcd-efgh jklm_npqr stuv ") == "ABCDEFGHJKLMNPQRSTUV"
    assert normalize(None) == "" and normalize("") == ""


def test_the_hash_is_stable_and_ignores_formatting():
    assert hash_code("ABCD-EFGH-JKLM-NPQR-STUV") == hash_code("abcdefghjklmnpqrstuv")
    assert hash_code("ABCD-EFGH-JKLM-NPQR-STUV") != hash_code("ABCD-EFGH-JKLM-NPQR-STUW")
    assert re.fullmatch(r"[0-9a-f]{64}", hash_code("ABCD"))


def test_creating_an_owner_returns_the_code_but_stores_only_its_hash(session):
    owner, code = create_owner(session, "Sam")
    assert owner.id and owner.name == "Sam"
    assert re.fullmatch(CODE_SHAPE, code)
    stored = session.exec(select(Owner)).one()
    assert stored.access_code_hash == hash_code(code)
    assert normalize(code) not in (stored.access_code_hash or "")
    assert code not in str(stored.model_dump())


def test_the_code_finds_its_owner_however_it_is_typed(session):
    owner, code = create_owner(session, "Sam")
    for typed in (code, code.lower(), normalize(code), f"  {code}  ", code.replace("-", " ")):
        found = owner_for_code(session, typed)
        assert found is not None and found.id == owner.id


def test_each_code_finds_only_its_own_owner(session):
    a, code_a = create_owner(session, "Sam")
    b, code_b = create_owner(session, "Alex")
    assert owner_for_code(session, code_a).id == a.id
    assert owner_for_code(session, code_b).id == b.id


def test_a_wrong_or_empty_code_finds_nobody(session):
    _, code = create_owner(session, "Sam")
    wrong = code[:-1] + ("A" if code[-1] != "A" else "B")
    assert owner_for_code(session, wrong) is None
    assert owner_for_code(session, "") is None
    assert owner_for_code(session, None) is None
    assert owner_for_code(session, "----") is None


def test_owners_without_a_code_cannot_be_found_by_an_empty_code(session):
    session.add(Owner(name="Old owner"))   # created before codes existed: no hash
    session.commit()
    assert owner_for_code(session, "") is None
    assert owner_for_code(session, None) is None