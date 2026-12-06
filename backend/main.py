import logging
import uuid
from datetime import date, datetime, time, timedelta
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import SQLModel, Session, col, create_engine, select
from suggestions import Suggestion, SuggestRequest, suggest_fix
from conflicts import busy_occurrence, busy_overlaps, detect_conflicts
from group_merge import merge_grouped
from groq_client import get_client
from models import (
    Conflict,
    LinkRequest,
    LinkResponse,
    Occurrence,
    Owner,
    OwnerCreate,
    OwnerCreated,
    OwnerRead,
    Pet,
    PetCreate,
    PetUpdate,
    Task,
    TaskCreate,
    TaskRead,
    TaskUpdate,
    BusyBlock,
    BusyRead,
    CalendarImportResult,
    CalendarUpload,
    ShareLink,
    ShareRead
)
from owner_access import create_owner as create_owner_with_code, owner_for_code
from parse_service import ParseRequest, ParseResponse, parse_lines
from recurrence import build_rrule, expand_occurrences, parse_rrule
from calendar_import import CalendarImportError, parse_busy_blocks, split_by_day
from ics_feed import build_feed
from sharing import get_or_create_link, owner_for_token, revoke_link


logger = logging.getLogger(__name__)

DATABASE_URL = "sqlite:///akita.db"
engine = create_engine(DATABASE_URL)


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_ai_client():
    """None means 'no AI': a missing key or any setup failure falls back to keywords."""
    try:
        return get_client()
    except Exception as e:
        logger.warning("Groq client unavailable, using keyword fallback: %s", e)
        return None


AiClientDep = Annotated[Any, Depends(get_ai_client)]

# The access code arrives as "Authorization: Bearer <code>". auto_error=False lets us answer
# with our own 401, and keeps a missing header and a wrong code looking identical.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_owner(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Owner:
    owner = owner_for_code(session, credentials.credentials if credentials else None)
    if owner is None:
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid access code",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return owner


CurrentOwner = Annotated[Owner, Depends(get_current_owner)]


# Another owner's things answer exactly like things that don't exist (404), so nobody can
# learn whether an id belongs to someone else.

def require_owner(owner: Owner, owner_id: int) -> None:
    """The route is about owner_id: it must be the signed-in owner."""
    if owner_id != owner.id:
        raise HTTPException(status_code=404, detail="Owner not found")


def owned_pet(session: Session, owner: Owner, pet_id: int) -> Pet:
    pet = session.get(Pet, pet_id)
    if not pet or pet.owner_id != owner.id:
        raise HTTPException(status_code=404, detail="Pet not found")
    return pet


def owned_task(session: Session, owner: Owner, task_id: int) -> Task:
    task = session.get(Task, task_id)
    pet = session.get(Pet, task.pet_id) if task else None
    if not task or not pet or pet.owner_id != owner.id:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    SQLModel.metadata.create_all(engine)


@app.get("/")
def read_root():
    return {"status": "ok"}


@app.post("/owners", response_model=OwnerCreated)
def create_owner(owner_in: OwnerCreate, session: SessionDep):
    """Create a guest. The access code in the response is shown once and never stored."""
    owner, code = create_owner_with_code(session, owner_in.name)
    return OwnerCreated(id=owner.id, name=owner.name, access_code=code)


@app.get("/me", response_model=OwnerRead)
def read_me(owner: CurrentOwner):
    """Who does this access code belong to? Used to check a code when someone enters it."""
    return owner


@app.get("/owners/{owner_id}", response_model=OwnerRead)
def get_owner(owner_id: int, owner: CurrentOwner):
    require_owner(owner, owner_id)
    return owner


@app.post("/owners/{owner_id}/pets", response_model=Pet)
def create_pet(owner_id: int, pet_in: PetCreate, session: SessionDep, owner: CurrentOwner):
    require_owner(owner, owner_id)
    pet = Pet(**pet_in.model_dump(), owner_id=owner_id)
    session.add(pet)
    session.commit()
    session.refresh(pet)
    return pet


@app.get("/owners/{owner_id}/pets", response_model=list[Pet])
def list_pets(owner_id: int, session: SessionDep, owner: CurrentOwner):
    require_owner(owner, owner_id)
    pets = session.exec(select(Pet).where(Pet.owner_id == owner_id)).all()
    return pets


@app.patch("/pets/{pet_id}", response_model=Pet)
def update_pet(pet_id: int, pet_in: PetUpdate, session: SessionDep, owner: CurrentOwner):
    pet = owned_pet(session, owner, pet_id)
    update_data = pet_in.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(pet, key, value)
    session.add(pet)
    session.commit()
    session.refresh(pet)
    return pet


@app.delete("/pets/{pet_id}")
def delete_pet(pet_id: int, session: SessionDep, owner: CurrentOwner):
    pet = owned_pet(session, owner, pet_id)

    for task in session.exec(select(Task).where(Task.pet_id == pet_id)).all():
        session.delete(task)

    session.delete(pet)
    session.commit()
    return {"ok": True}

@app.post("/pets/{pet_id}/tasks", response_model=Task)
def create_task(pet_id: int, task_in: TaskCreate, session: SessionDep, owner: CurrentOwner):
    owned_pet(session, owner, pet_id)

    rrule = build_rrule(task_in.frequency, task_in.scheduled_day)
    data = task_in.model_dump(exclude={"frequency", "scheduled_day"})
    task = Task(**data, pet_id=pet_id, rrule=rrule)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


@app.get("/pets/{pet_id}/tasks", response_model=list[Task])
def list_tasks(pet_id: int, session: SessionDep, owner: CurrentOwner):
    owned_pet(session, owner, pet_id)
    return session.exec(select(Task).where(Task.pet_id == pet_id)).all()


@app.delete("/tasks/{task_id}")
def delete_task(task_id: int, session: SessionDep, owner: CurrentOwner):
    task = owned_task(session, owner, task_id)
    session.delete(task)
    session.commit()
    return {"ok": True}

@app.get("/owners/{owner_id}/tasks", response_model=list[Task])
def list_owner_tasks(owner_id: int, session: SessionDep, owner: CurrentOwner):
    require_owner(owner, owner_id)
    return session.exec(
        select(Task).join(Pet).where(Pet.owner_id == owner_id)
    ).all()


def check_range(start: date, end: date) -> None:
    if end < start:
        raise HTTPException(status_code=422, detail="end must not be before start")
    if (end - start).days > 366:
        raise HTTPException(status_code=422, detail="range cannot exceed one year")


def collect_occurrences(
    session: Session, owner_id: int, start: date, end: date, pet_id: int | None = None
) -> tuple[list[Occurrence], dict[int, Task]]:
    """Every occurrence in the range, one per task (NOT merged), plus the tasks by id."""
    query = select(Task, Pet).where(Task.pet_id == Pet.id, Pet.owner_id == owner_id)
    if pet_id is not None:
        query = query.where(Pet.id == pet_id)

    occurrences: list[Occurrence] = []
    tasks: dict[int, Task] = {}
    for task, pet in session.exec(query).all():
        tasks[task.id] = task
        for day in expand_occurrences(task.rrule, task.start_date, task.end_date, start, end):
            occurrences.append(Occurrence(
                task_id=task.id, pet_id=pet.id, pet_name=pet.name, name=task.name,
                category=task.category, priority=task.priority, occurs_on=day,
                time=task.scheduled_time, duration_minutes=task.duration_minutes,
                group_id=task.group_id,
            ))
    return sorted(occurrences, key=lambda o: (o.occurs_on, o.time)), tasks

def load_busy(session: Session, owner_id: int, start: date, end: date) -> list[tuple[date, int, int]]:
    """The owner's uploaded calendar as (day, start_minute, end_minute) pieces."""
    rows = session.exec(
        select(BusyBlock).where(
            BusyBlock.owner_id == owner_id, BusyBlock.day >= start, BusyBlock.day <= end
        )
    ).all()
    return [(r.day, r.start_minute, r.end_minute) for r in rows]


@app.get("/schedule", response_model=list[Occurrence])
def get_schedule(
    owner_id: int,
    start: date,
    end: date,
    session: SessionDep,
    owner: CurrentOwner,
    pet_id: int | None = None,
):
    require_owner(owner, owner_id)
    check_range(start, end)
    occurrences, _ = collect_occurrences(session, owner_id, start, end, pet_id)
    return merge_grouped(occurrences)


@app.get("/conflicts", response_model=list[Conflict])
def get_conflicts(owner_id: int, start: date, end: date, session: SessionDep, owner: CurrentOwner):
    require_owner(owner, owner_id)
    check_range(start, end)
    occurrences, tasks = collect_occurrences(session, owner_id, start, end)
    # one day past the end, so an event running past midnight meets early-morning busy time
    busy = load_busy(session, owner_id, start, end + timedelta(days=1))
    return detect_conflicts(merge_grouped(occurrences), tasks, busy)


@app.post("/conflicts/suggest", response_model=Suggestion)
def suggest_conflict_fix(
    req: SuggestRequest, session: SessionDep, client: AiClientDep, owner: CurrentOwner
):
    require_owner(owner, req.owner_id)
    if not req.dates:
        raise HTTPException(status_code=422, detail="dates cannot be empty")
    first, last = min(req.dates), max(req.dates)
    check_range(first, last)

    occurrences, _ = collect_occurrences(session, req.owner_id, first, last)
    wanted = set(req.dates)
    on_those_days = [o for o in occurrences if o.occurs_on in wanted]
    merged = merge_grouped([o for o in occurrences if o.occurs_on == first])
    busy = load_busy(session, req.owner_id, first, last + timedelta(days=1))

    def find(ids: list[int]):
        return next((m for m in merged if set(m.task_ids) == set(ids)), None)

    a = find(req.a_task_ids)
    if a is None:
        raise HTTPException(status_code=404, detail="That conflict no longer exists")
    if req.b_task_ids:
        b = find(req.b_task_ids)
    else:  # the other side is the owner's calendar
        hits = busy_overlaps(a, busy)
        b = busy_occurrence(*hits[0][:3]) if hits else None
    if b is None:
        raise HTTPException(status_code=404, detail="That conflict no longer exists")
    return suggest_fix(client, a, b, on_those_days, [p for p in busy if p[0] in wanted])

IMPORT_DAYS = 120

@app.post("/owners/{owner_id}/calendar", response_model=CalendarImportResult)
def import_calendar(
    owner_id: int, upload: CalendarUpload, session: SessionDep, owner: CurrentOwner
):
    require_owner(owner, owner_id)
    first = upload.today or date.today()
    last = first + timedelta(days=IMPORT_DAYS)
    try:
        blocks = parse_busy_blocks(upload.ics, upload.tz, first, last)
    except CalendarImportError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # Only after a successful parse: a bad upload leaves the old calendar in place.
    for old in session.exec(select(BusyBlock).where(BusyBlock.owner_id == owner_id)).all():
        session.delete(old)
    pieces = split_by_day(blocks)
    for day, start_minute, end_minute in pieces:
        session.add(BusyBlock(owner_id=owner_id, day=day, start_minute=start_minute, end_minute=end_minute))
    session.commit()
    return CalendarImportResult(blocks=len(pieces), start=first, end=last)


@app.get("/owners/{owner_id}/busy", response_model=list[BusyRead])
def list_busy(owner_id: int, start: date, end: date, session: SessionDep, owner: CurrentOwner):
    require_owner(owner, owner_id)
    check_range(start, end)
    rows = session.exec(
        select(BusyBlock)
        .where(BusyBlock.owner_id == owner_id, BusyBlock.day >= start, BusyBlock.day <= end)
        .order_by(BusyBlock.day, BusyBlock.start_minute)
    ).all()
    return [
        BusyRead(
            start=datetime.combine(r.day, time.min) + timedelta(minutes=r.start_minute),
            end=datetime.combine(r.day, time.min) + timedelta(minutes=r.end_minute),
        )
        for r in rows
    ]


@app.delete("/owners/{owner_id}/calendar")
def clear_calendar(owner_id: int, session: SessionDep, owner: CurrentOwner):
    require_owner(owner, owner_id)
    for old in session.exec(select(BusyBlock).where(BusyBlock.owner_id == owner_id)).all():
        session.delete(old)
    session.commit()
    return {"ok": True}

@app.post("/tasks/link", response_model=LinkResponse)
def link_tasks(req: LinkRequest, session: SessionDep, owner: CurrentOwner):
    """Give several tasks one shared group_id so they show as one calendar event."""
    ids = list(dict.fromkeys(req.task_ids))
    if len(ids) < 2:
        raise HTTPException(status_code=422, detail="need at least two different tasks to link")

    # Every task must be the signed-in owner's; anyone else's counts as not found.
    tasks = [owned_task(session, owner, i) for i in ids]

    existing = sorted({t.group_id for t in tasks if t.group_id})
    group_id = existing[0] if existing else uuid.uuid4().hex

    to_update = {t.id: t for t in tasks}
    if existing:  # joining groups: everyone already in them comes along
        for t in session.exec(select(Task).where(col(Task.group_id).in_(existing))).all():
            to_update[t.id] = t

    for t in to_update.values():
        t.group_id = group_id
        session.add(t)
    session.commit()
    return LinkResponse(group_id=group_id, task_ids=sorted(to_update))


REQUIRED_ON_PATCH = ("name", "category", "priority", "duration_minutes", "scheduled_time", "start_date")


def to_read(task: Task) -> TaskRead:
    return TaskRead(**task.model_dump(), **parse_rrule(task.rrule))


@app.get("/tasks/{task_id}", response_model=TaskRead)
def get_task(task_id: int, session: SessionDep, owner: CurrentOwner):
    return to_read(owned_task(session, owner, task_id))


@app.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(task_id: int, task_in: TaskUpdate, session: SessionDep, owner: CurrentOwner):
    task = owned_task(session, owner, task_id)

    changes = task_in.model_dump(exclude_unset=True)
    frequency = changes.pop("frequency", None)
    scheduled_day = changes.pop("scheduled_day", None)

    # 1. Validate everything before touching the task
    for field in REQUIRED_ON_PATCH:
        if field in changes and changes[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be empty")

    new_start = changes.get("start_date", task.start_date)
    new_end = changes["end_date"] if "end_date" in changes else task.end_date
    if new_end and new_end < new_start:
        raise HTTPException(status_code=422, detail="end_date cannot be before start_date")

    new_rrule = task.rrule
    if frequency is not None or scheduled_day is not None:
        current = parse_rrule(task.rrule)
        try:
            new_rrule = build_rrule(
                frequency or current["frequency"],
                scheduled_day or current["scheduled_day"],
            )
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

    # 2. Apply
    for field, value in changes.items():
        setattr(task, field, value)
    task.rrule = new_rrule

    session.add(task)
    session.commit()
    session.refresh(task)
    return to_read(task)


@app.post("/parse", response_model=ParseResponse)
def parse_tasks(req: ParseRequest, session: SessionDep, client: AiClientDep, owner: CurrentOwner):
    require_owner(owner, req.owner_id)
    pets = session.exec(select(Pet).where(Pet.owner_id == owner.id)).all()
    if req.pet_id is not None and req.pet_id not in {p.id for p in pets}:
        raise HTTPException(status_code=404, detail="Pet not found")
    return parse_lines(client, pets, req.text, req.pet_id, req.today or date.today())

SHARE_PAST_DAYS = 7
SHARE_DAYS = 120


def owner_from_token(session: Session, token: str) -> int:
    owner_id = owner_for_token(session, token)
    if owner_id is None:
        raise HTTPException(status_code=404, detail="Share link not found")
    return owner_id


@app.get("/owners/{owner_id}/share", response_model=ShareRead)
def get_share(owner_id: int, session: SessionDep, owner: CurrentOwner):
    """Does this owner have a link yet? token is null if not."""
    require_owner(owner, owner_id)
    link = session.exec(select(ShareLink).where(ShareLink.owner_id == owner_id)).first()
    return ShareRead(token=link.token if link else None)


@app.post("/owners/{owner_id}/share", response_model=ShareRead)
def create_share(owner_id: int, session: SessionDep, owner: CurrentOwner):
    """Create the owner's share link, or return the one they already have."""
    require_owner(owner, owner_id)
    return ShareRead(token=get_or_create_link(session, owner_id).token)


@app.delete("/owners/{owner_id}/share", status_code=204)
def delete_share(owner_id: int, session: SessionDep, owner: CurrentOwner):
    """Revoke the link. Anyone using it gets a 404 from then on."""
    require_owner(owner, owner_id)
    revoke_link(session, owner_id)


@app.get("/share/{token}/schedule", response_model=list[Occurrence])
def shared_schedule(token: str, start: date, end: date, session: SessionDep):
    owner_id = owner_from_token(session, token)
    check_range(start, end)
    occurrences, _ = collect_occurrences(session, owner_id, start, end)
    return merge_grouped(occurrences)


@app.get("/share/{token}/calendar.ics")
def shared_calendar(token: str, session: SessionDep):
    owner_id = owner_from_token(session, token)
    today = date.today()
    occurrences, _ = collect_occurrences(
        session, owner_id, today - timedelta(days=SHARE_PAST_DAYS), today + timedelta(days=SHARE_DAYS)
    )
    owner = session.get(Owner, owner_id)
    text = build_feed(merge_grouped(occurrences), f"{owner.name}'s pet schedule")
    return Response(
        content=text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="akita.ics"'},
    )