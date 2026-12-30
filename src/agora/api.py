"""Local, same-origin chat API. Session IDs are bearer secrets."""

from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agora.chat import ChatStore
from agora.chat_answer import recover_sources, respond
from agora.chat_retrieval import retrieve_snapshot
from agora.dense import Encoder
from agora.gateway import Gateway
from agora.personality import load_profiles

PEOPLE = {
    "aurelius": ("Marcus Aurelius", "Philosophy"),
    "socrates": ("Socrates", "Philosophy"),
    "karpathy": ("Andrej Karpathy", "Artificial intelligence"),
    "graham": ("Paul Graham", "Startups"),
    "tyson": ("Neil deGrasse Tyson", "Astrophysics"),
}


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Start(Body):
    person: str


class Session(Body):
    session: str = Field(pattern=r"^[0-9a-f]{32}$")


class Question(Session):
    message: str = Field(min_length=1, max_length=2000)
    previous: str = Field(default="", max_length=2000)


class Citation(Session):
    number: int = Field(gt=0, le=2**63 - 1)


def create_app(data_dir=Path(".data"), *, live=False, encoder=None, mode="standard"):
    if mode not in ("standard", "reasoning", "voice"):
        raise ValueError("Unknown conversation mode")
    if not live and mode != "standard":
        raise ValueError("Personality modes require live chat")
    profiles = None if mode == "standard" else load_profiles()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    store = ChatStore(data_dir)
    busy = Lock()

    @app.middleware("http")
    async def protect(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Invalid origin"}, 403)
        if request.method == "POST":
            if request.headers.get("content-type") != "application/json":
                return JSONResponse({"detail": "JSON required"}, 415)
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or len(size) > 5 or int(size) > 32768:
                return JSONResponse({"detail": "Request too large"}, 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/people")
    def people():
        return {
            "live": live,
            "mode": mode,
            "people": [dict(id=k, name=v[0], domain=v[1]) for k, v in PEOPLE.items()],
        }

    @app.post("/api/start")
    def start(body: Start):
        if body.person not in PEOPLE:
            raise HTTPException(404, "Unknown person")
        return {"session": store.create(body.person)}

    def history_for(body, limit=None):
        try:
            return store.history(body.session, limit=limit)
        except ValueError:
            raise HTTPException(404, "Unknown conversation") from None

    @app.post("/api/history")
    def history(body: Session):
        return history_for(body)

    @app.post("/api/sources")
    def sources(body: Citation):
        try:
            return recover_sources(store, body.session, body.number)
        except ValueError:
            raise HTTPException(409, "Original sources unavailable") from None

    @app.post("/api/ask")
    def ask(body: Question):
        nonlocal encoder
        snapshot = history_for(body, 1)
        if not busy.acquire(blocking=False):
            raise HTTPException(429, "Another question is being processed")
        try:
            if encoder is None:
                encoder = Encoder(data_dir, key="e5")
            if not encoder.fits_query(body.message):
                raise HTTPException(422, "Please shorten your question")
            if not live:
                if body.previous:
                    snapshot["turns"] = [dict(number=0, user_message=body.previous)]
                preview = retrieve_snapshot(store, snapshot, body.message, encoder)
                return dict(status="preview", sources=list(preview["request"]["evidence"].values()))
            result = respond(
                store,
                body.session,
                body.message,
                encoder,
                draft=Gateway(luna=True, contract="draft"),
                reviewer=Gateway(luna=True, contract="review"),
                resolve_with=Gateway(luna=True),
                profiles=profiles,
                voice=mode == "voice",
            )
            if result["status"] == "clarify":
                return result
            return store.history(body.session, limit=1)["turns"][0]
        except (ValueError, OSError):
            raise HTTPException(503, "Could not complete turn. Check index and billing.") from None
        finally:
            busy.release()

    return app


def local_app():
    import os

    import torch
    from fastapi.staticfiles import StaticFiles

    torch.set_num_threads(min(2, torch.get_num_threads()))
    encoder = Encoder(Path(".data"), key="e5")
    app = create_app(
        live=os.getenv("AGORA_LIVE") == "1",
        encoder=encoder,
        mode=os.getenv("AGORA_CHAT_MODE", "standard"),
    )
    app.mount("/", StaticFiles(directory=Path(__file__).with_name("web"), html=True))
    return app
