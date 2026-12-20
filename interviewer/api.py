"""FastAPI boundary. A random per-browser cookie owns each practice history."""

import asyncio
import hashlib
import io
import logging
import os
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader
from sqlalchemy import JSON, Integer, String, create_engine, delete, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .catalog import LEVELS, ROLES, skills_in
from .cues import ANSWER_CUES
from .jobs import JobIndex
from .media import frame_feedback, transcribe
from .report import render
from .workflow import advance

WEB = Path(__file__).parent / "web"
COOKIE = "cadence_owner"
LOG = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class Practice(Base):
    __tablename__ = "practice"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    created: Mapped[str] = mapped_column(String(36))
    revision: Mapped[int] = mapped_column(Integer)
    state: Mapped[dict] = mapped_column(JSON)


class Setup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    role: Literal[*ROLES] = "Machine learning"
    category: Literal["Technical", "Behavioral", "Situational"] = "Technical"
    difficulty: Literal[*LEVELS] = "Medium"
    count: int = Field(default=5, ge=1, le=10)
    resume: str = Field(default="", max_length=24000)


class JobSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    role: Literal[*ROLES]
    skills: str = Field(default="", max_length=24000)
    location: str = Field(default="", max_length=100)
    internships: bool = False


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0, le=10)
    answer: str = Field(min_length=1, max_length=4000)


def upload(file: UploadFile, max_bytes: int):
    blob = file.file.read(max_bytes + 1)
    if len(blob) > max_bytes:
        raise HTTPException(413, "This file is too large.")
    return blob


def public(item):
    result = {"id": item.id, "created": item.created, "revision": item.revision, **item.state}
    # Derive the preview on read so existing sessions gain the same guidance.
    current = item.state.get("current")
    if current and item.state["category"] == "Technical":
        result["answer_cues"] = ANSWER_CUES.get(current["topic"], ())
    return result


def lookup(db, id_, owner):
    item = db.get(Practice, id_)
    if item is None or item.owner != owner:
        raise HTTPException(404, "Interview not found.")
    return public(item)


def create_app(url=None):
    engine = create_engine(url or os.getenv("DATABASE_URL", "sqlite:///cadence.sqlite3"))

    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        index = app.state.jobs = JobIndex.configured()
        worker = asyncio.create_task(index.run())
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker
            engine.dispose()

    app = FastAPI(title="Cadence", version="1.0.0", lifespan=lifespan)
    hosts = [
        host.strip()
        for host in os.getenv("INTERVIEW_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    ]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # The default exception body includes the original input, which can be
        # a private résumé or an interview answer.
        return JSONResponse({"detail": "Check your input and try again."}, status_code=422)

    @app.middleware("http")
    async def privacy(request, call_next):
        if (
            request.url.path.startswith("/api/")
            and request.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "Open the app locally."}, status_code=403)
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or int(size) > 4_100_000:
                return JSONResponse(
                    {"detail": "Request too large or missing size."}, status_code=413
                )
        token = request.cookies.get(COOKIE)
        fresh = not token
        token = token or secrets.token_urlsafe(32)
        request.state.owner = hashlib.sha256(token.encode()).hexdigest()
        response = await call_next(request)
        if fresh and (request.url.path == "/" or request.url.path.startswith("/api/")):
            response.set_cookie(
                COOKIE,
                token,
                httponly=True,
                samesite="strict",
                max_age=60 * 60 * 24 * 90,
                secure=request.url.scheme == "https",
            )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "microphone=(self), camera=(self)"
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
        return response

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html")

    @app.get("/health")
    def health():
        with Session(engine) as db:
            db.execute(select(1))
        return {"status": "ok"}

    @app.post("/api/jobs")
    async def jobs(query: JobSearch):
        index = app.state.jobs
        if not index.boards:
            return {"disabled": True, "jobs": [], "sources": [], "total": 0}
        index.requested.set()
        if not index.ready.is_set():
            return JSONResponse({"refreshing": True, "jobs": [], "total": 0}, status_code=202)
        try:
            result = await asyncio.to_thread(
                index.recommend,
                query.role,
                skills_in(query.skills),
                query.location,
                query.internships,
            )
        except Exception as exc:
            LOG.exception("Job index read failed")
            raise HTTPException(503, "Job search is unavailable. Try again later.") from exc
        return {**result, "refreshing": index.busy}

    @app.post("/api/resume")
    def resume(file: UploadFile):
        data = upload(file, 2_000_000)
        try:
            if data.startswith(b"%PDF-"):
                reader = PdfReader(io.BytesIO(data))
                if reader.is_encrypted or len(reader.pages) > 10:
                    raise HTTPException(422, "Choose an unlocked PDF with up to ten pages.")
                text = " ".join(p.extract_text() or "" for p in reader.pages)
            else:
                text = data.decode("utf-8-sig")
                if "\x00" in text:
                    raise ValueError("Not plain text.")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(422, "Please use a readable PDF or UTF-8 text file.") from exc
        if not text.strip():
            raise HTTPException(422, "No text found. Paste your skills instead.")
        return {"skills": skills_in(text[:50000])}

    @app.post("/api/sessions", status_code=201)
    def create(setup: Setup, request: Request):
        state = advance(setup.model_dump())
        obj = Practice(
            id=uuid4().hex,
            owner=request.state.owner,
            created=datetime.now(UTC).isoformat(),
            revision=0,
            state=state,
        )
        with Session(engine, expire_on_commit=False) as db:
            db.add(obj)
            db.commit()
            return public(obj)

    @app.get("/api/sessions")
    def history(request: Request):
        with Session(engine) as db:
            query = (
                select(Practice)
                .where(Practice.owner == request.state.owner)
                .order_by(Practice.created.desc())
            )
            return [
                {
                    "id": r.id,
                    "created": r.created,
                    "revision": r.revision,
                    "role": r.state["role"],
                    "category": r.state["category"],
                    "count": r.state["count"],
                    "summary": r.state.get("summary"),
                }
                for r in db.scalars(query)
            ]

    @app.get("/api/sessions/{id_}")
    def view(id_: str, request: Request):
        with Session(engine) as db:
            return lookup(db, id_, request.state.owner)

    @app.post("/api/sessions/{id_}/answer")
    def answer(id_: str, body: Submission, request: Request):
        owner = request.state.owner
        with Session(engine) as db:
            state = lookup(db, id_, owner)
        if body.revision != state["revision"] or not state.get("current"):
            raise HTTPException(409, "This question was already answered. Reopen from history.")
        # Run inference outside the transaction and use a compare-and-swap on commit.
        result = advance({**state, "pending": body.answer})
        with Session(engine) as db:
            write = (
                update(Practice)
                .where(
                    Practice.id == id_,
                    Practice.owner == owner,
                    Practice.revision == body.revision,
                )
                .values(state=result, revision=body.revision + 1)
            )
            if db.execute(write).rowcount != 1:
                raise HTTPException(409, "Another tab updated this interview. Reopen from history.")
            db.commit()
            return lookup(db, id_, owner)

    @app.delete("/api/sessions/{id_}", status_code=204)
    def remove(id_: str, request: Request):
        with Session(engine) as db:
            deleted = db.execute(
                delete(Practice).where(Practice.id == id_, Practice.owner == request.state.owner)
            )
            if deleted.rowcount != 1:
                raise HTTPException(404, "Interview not found.")
            db.commit()

    @app.get("/api/sessions/{id_}/report.pdf")
    def pdf(id_: str, request: Request):
        state = view(id_, request)
        if not state.get("summary"):
            raise HTTPException(409, "Finish all questions to download your report.")
        return Response(
            render(state),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="cadence-report.pdf"'},
        )

    @app.post("/api/transcribe")
    def voice(file: UploadFile):
        data = upload(file, 4_000_000)
        try:
            return transcribe(data)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            LOG.warning("Speech recognition failed (%s)", type(exc).__name__)
            raise HTTPException(
                503, "Whisper unavailable. Check model setup or type your answer."
            ) from exc

    @app.post("/api/frame")
    def camera(file: UploadFile):
        data = upload(file, 1_000_000)
        try:
            return frame_feedback(data)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            LOG.warning("Camera analysis failed (%s)", type(exc).__name__)
            raise HTTPException(
                503, "Detector unavailable. Check model setup or switch off video."
            ) from exc

    app.mount("/static", StaticFiles(directory=WEB), name="static")
    return app


app = create_app()
