import hashlib
import re
import secrets

from sqlmodel import Session, select

from models import Owner

# 32 letters and digits with nothing easy to confuse (no 0/O, 1/I): 20 of them is 100 bits.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 20
GROUP = 4


def format_code(raw: str) -> str:
    """ABCDEFGHJKLMNPQRSTUV -> ABCD-EFGH-JKLM-NPQR-STUV"""
    return "-".join(raw[i:i + GROUP] for i in range(0, len(raw), GROUP))


def new_access_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    return format_code(raw)


def normalize(code: str | None) -> str:
    """Forgive spaces, dashes and lower case when someone types or pastes their code."""
    return re.sub(r"[^A-Za-z0-9]", "", code or "").upper()


def hash_code(code: str | None) -> str:
    """Only this hash is stored, so a copy of the database can't be used to log in.
    (A fast hash is fine here: the code is long and random, not a human-chosen password.)"""
    return hashlib.sha256(normalize(code).encode()).hexdigest()


def create_owner(session: Session, name: str) -> tuple[Owner, str]:
    """Create an owner and return it with its access code. The code is shown once and never stored."""
    code = new_access_code()
    owner = Owner(name=name, access_code_hash=hash_code(code))
    session.add(owner)
    session.commit()
    session.refresh(owner)
    return owner, code


def owner_for_code(session: Session, code: str | None) -> Owner | None:
    if not normalize(code):
        return None
    return session.exec(select(Owner).where(Owner.access_code_hash == hash_code(code))).first()