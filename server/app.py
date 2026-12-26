"""HTTP API around the engine, with stored plans and a background monitor."""

# Annotations stay eager here: FastAPI must resolve the `Me` dependency defined inside create_app.
import asyncio
import json
import logging
import secrets
import smtplib
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from email.message import EmailMessage
from typing import Annotated, Any
from urllib.parse import unquote, urlparse

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, text

from accesspath import __version__
from accesspath.clock import NY
from accesspath.llm import ChatLLM
from accesspath.models import Preferences
from accesspath.monitor import Plan, check
from accesspath.places import all_places
from accesspath.service import Service
from accesspath.snapshot import Snapshot

from .database import AlertRow, PlanRow, SnapshotRow, User, connect, hash_token, new_token
from .settings import Settings

log = logging.getLogger("accesspath")


def event(name: str, **fields: Any) -> None:
    """Structured log line. Callers pass counts and timings only, never request text or plans."""
    log.info(json.dumps({"event": name, **fields}))


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    prefs: Preferences = Field(default_factory=Preferences)
    previous: dict[str, Any] | None = None
    use_demo: bool = False


class NewPlan(BaseModel):
    label: str = Field("Visit", max_length=80)
    place: str
    start: datetime
    minutes: int = Field(60, ge=5, le=1440)
    weekly: bool = False
    until: datetime | None = None
    prefs: Preferences = Field(default_factory=Preferences)


class Calendar(BaseModel):
    ics: str = Field(max_length=1_000_000)
    consent: bool


async def fetch_feeds(client: httpx.AsyncClient) -> dict[str, Any]:
    async def get(sid: str, url: str) -> tuple[str, Any]:
        for wait in (0, 2):
            await asyncio.sleep(wait)
            try:
                r = await client.get(url, timeout=20)
                r.raise_for_status()
                return sid, r.json()
            except (httpx.HTTPError, ValueError):
                continue
        return sid, None

    return dict(await asyncio.gather(*(get(s, u) for s, u in Service.feeds().items())))


def make_llm(cfg: Settings, client: httpx.AsyncClient) -> ChatLLM | None:
    if not (cfg.llm_url and cfg.llm_model):
        return None

    async def post(body: dict[str, Any]) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {cfg.llm_key}"} if cfg.llm_key else {}
        r = await client.post(f"{cfg.llm_url.rstrip('/')}/chat/completions", json=body, headers=headers, timeout=20)
        r.raise_for_status()
        return r.json()

    return ChatLLM(cfg.llm_model, post)


def send_email(cfg: Settings, to: str, subject: str, body: str) -> None:
    url = urlparse(cfg.smtp_url)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg.mail_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(url.hostname or "", url.port or 587, timeout=15) as smtp:
        smtp.starttls()
        if url.username:
            smtp.login(unquote(url.username), unquote(url.password or ""))
        smtp.send_message(msg)


def create_app(cfg: Settings | None = None, fetch: Callable | None = None, schedule: bool = True) -> FastAPI:
    cfg = cfg or Settings()
    sessions = connect(cfg.database_url)
    client = httpx.AsyncClient(headers={"User-Agent": f"AccessPath/{__version__}"}, follow_redirects=True)
    service = Service(make_llm(cfg, client))
    fetch = fetch or (lambda: fetch_feeds(client))

    async def refresh() -> int:
        """Fetch, store, then re-check every active plan. Returns the number of new alerts."""
        started = time.perf_counter()
        snap = service.refresh(await fetch())
        with sessions.begin() as db:
            db.add(SnapshotRow(body=snap.model_dump_json()))
            newest = select(SnapshotRow.id).order_by(SnapshotRow.id.desc()).limit(50).scalar_subquery()
            db.execute(delete(SnapshotRow).where(SnapshotRow.id.not_in(newest)))
        with sessions() as db:
            rows = db.scalars(select(PlanRow)).all()
        sent = 0
        for row in rows:
            sent += len(await check_row(row.id))
        event("refresh", notices=len(snap.notices), plans=len(rows), alerts=sent,
              sources={s.id: s.status for s in snap.sources},
              ms=round((time.perf_counter() - started) * 1000))  # fmt: skip
        return sent

    async def check_row(plan_id: str) -> list[dict[str, Any]]:
        with sessions() as db:
            row = db.get(PlanRow, plan_id)
            user = db.get(User, row.user_id) if row else None
        if not row or not user:
            return []
        plan, alerts = await check(Plan.model_validate(row.data), service.agent(False), datetime.now(NY))
        out = [a.model_dump(mode="json") for a in alerts]
        with sessions.begin() as db:
            current = db.get(PlanRow, plan_id)
            if not current:
                return []
            current.data = {**current.data, "seen": plan.seen}
            for a in out:
                if not db.get(AlertRow, a["id"]):
                    db.add(AlertRow(id=a["id"], user_id=user.id, plan_id=plan_id, data=a))
        if out and user.email and cfg.smtp_url:
            body = "\n\n".join(f"{a['title']}\n{a['detail']}\n{a['url']}" for a in out)
            try:
                await asyncio.to_thread(send_email, cfg, user.email, "Access update for your plan", body)
            except (OSError, smtplib.SMTPException) as exc:
                event("email_failed", error=type(exc).__name__)
        return out

    async def loop() -> None:
        while True:
            await asyncio.sleep(cfg.refresh_minutes * 60)
            try:
                await refresh()
            except Exception as exc:
                event("refresh_failed", error=type(exc).__name__)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        with sessions() as db:
            last = db.scalars(select(SnapshotRow).order_by(SnapshotRow.id.desc()).limit(1)).first()
        if last:
            service.load(Snapshot.model_validate_json(last.body))
        await refresh()
        task = asyncio.create_task(loop()) if schedule else None
        yield
        if task:
            task.cancel()
        await client.aclose()

    app = FastAPI(title="AccessPath AI", version=__version__, lifespan=lifespan)
    app.state.refresh = refresh
    app.add_middleware(CORSMiddleware, allow_origins=cfg.allowed_origins, allow_methods=["*"],
                       allow_headers=["Authorization", "Content-Type"])  # fmt: skip
    recent: dict[str, deque[float]] = defaultdict(deque)

    def limited(request: Request) -> None:
        who = request.client.host if request.client else "unknown"
        q, now = recent[who], time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= cfg.requests_per_minute:
            raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
        q.append(now)
        if len(recent) > 5000:
            for k in [k for k, v in recent.items() if not v or now - v[-1] > 60]:
                del recent[k]

    def current_user(authorization: Annotated[str, Header()] = "") -> User:
        token = authorization.removeprefix("Bearer ").strip()
        with sessions() as db:
            user = db.scalar(select(User).where(User.token_hash == hash_token(token))) if token else None
        if not user:
            raise HTTPException(401, "Sign in again to see your plans.")
        return user

    Me = Annotated[User, Depends(current_user)]

    def own_plan(db: Any, user: User, plan_id: str) -> PlanRow:
        row = db.get(PlanRow, plan_id)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "Plan not found.")
        return row

    @app.get("/health")
    def health() -> dict[str, Any]:
        with sessions() as db:
            db.execute(text("select 1"))
        return {"status": "ok", "version": __version__, "sources": service.sources(), "llm": bool(service.llm)}

    @app.post("/ask", dependencies=[Depends(limited)])
    async def ask(body: Ask) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            out = await service.ask(body.text, body.prefs.model_dump(), body.previous, body.use_demo)
        except ValueError as exc:
            raise HTTPException(422, "We couldn't read that request.") from exc
        event("ask", status=out["status"], tools=len(out["activity"]), withheld=len(out["withheld"]),
              ms=round((time.perf_counter() - started) * 1000))  # fmt: skip
        return out

    @app.get("/places")
    def places() -> dict[str, Any]:
        return service.places()

    @app.get("/sources")
    def sources() -> list[dict[str, Any]]:
        return service.sources()

    @app.post("/check", dependencies=[Depends(limited)])
    async def check_plans(body: Annotated[list[Plan], Field(max_length=100)]) -> dict[str, Any]:
        """Stateless check for plans kept on the caller's device. Nothing is stored."""
        return await service.check_plans([p.model_dump(mode="json") for p in body])

    @app.post("/users", status_code=201, dependencies=[Depends(limited)])
    def create_user() -> dict[str, str]:
        token = new_token()
        with sessions.begin() as db:
            db.add(User(id=secrets.token_hex(16), token_hash=hash_token(token)))
        return {"token": token}

    @app.put("/me/email", status_code=204)
    def set_email(
        user: Me, email: Annotated[str | None, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")] = None
    ) -> None:
        with sessions.begin() as db:
            db.get_one(User, user.id).email = email

    @app.delete("/me", status_code=204)
    def delete_me(user: Me) -> Response:
        with sessions.begin() as db:
            db.execute(delete(AlertRow).where(AlertRow.user_id == user.id))
            db.execute(delete(PlanRow).where(PlanRow.user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))
        return Response(status_code=204)

    @app.get("/plans")
    def list_plans(user: Me) -> list[dict[str, Any]]:
        with sessions() as db:
            return [r.data for r in db.scalars(select(PlanRow).where(PlanRow.user_id == user.id))]

    @app.post("/plans", status_code=201)
    async def add_plan(body: NewPlan, user: Me) -> dict[str, Any]:
        if body.place not in all_places():
            raise HTTPException(422, "We don't know that place.")
        plan = Plan(id=secrets.token_hex(16), **body.model_dump())
        with sessions.begin() as db:
            if len(db.scalars(select(PlanRow.id).where(PlanRow.user_id == user.id)).all()) >= 100:
                raise HTTPException(409, "You can save up to 100 plans. Delete one first.")
            db.add(PlanRow(id=plan.id, user_id=user.id, data=plan.model_dump(mode="json")))
        await check_row(plan.id)
        with sessions() as db:
            return db.get_one(PlanRow, plan.id).data

    @app.patch("/plans/{plan_id}")
    def pause_plan(plan_id: str, paused: bool, user: Me) -> dict[str, Any]:
        with sessions.begin() as db:
            row = own_plan(db, user, plan_id)
            row.data = {**row.data, "paused": paused}
            return row.data

    @app.delete("/plans/{plan_id}", status_code=204)
    def delete_plan(plan_id: str, user: Me) -> Response:
        with sessions.begin() as db:
            row = own_plan(db, user, plan_id)
            db.execute(delete(AlertRow).where(AlertRow.plan_id == plan_id))
            db.delete(row)
        return Response(status_code=204)

    @app.get("/alerts")
    def alerts(user: Me) -> list[dict[str, Any]]:
        with sessions() as db:
            q = select(AlertRow).where(AlertRow.user_id == user.id).order_by(AlertRow.created.desc()).limit(100)
            return [r.data for r in db.scalars(q)]

    @app.post("/calendar", dependencies=[Depends(limited)])
    def calendar(body: Calendar) -> list[dict[str, Any]]:
        if not body.consent:
            raise HTTPException(422, "Please confirm that we may read this calendar file.")
        try:
            return service.read_calendar(body.ics)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    return app
