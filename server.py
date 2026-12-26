"""The town's web page, for this computer only. Run with: python server.py"""
import asyncio
import contextlib
import json
import logging
import sys
import time

import uvicorn
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from processes import end_children, end_children_with_me
from store import Store, claim_town
from town import DATABASE, LOCK, ROOT, SPECIALISTS, WORKSPACE, ask, start_new_chat
from usage import read_usage

HOST = "127.0.0.1"
PORT = 8765
MAX_MESSAGE_CHARS = 20_000
STOP_SECONDS = 2
USAGE_SECONDS = 120
SECURITY_HEADERS = {
    # frame-ancestors stops another site from hiding this page under a decoy and stealing an Approve click.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


async def guard(request, call_next):
    """Refuse changes sent by any page but this one: other sites can reach localhost too."""
    if request.method not in ("GET", "HEAD") and request.headers.get("origin") != f"http://{request.headers['host']}":
        return JSONResponse({"error": "This request did not come from the town's own page."}, 403)
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


async def read_json(request) -> dict:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected a JSON object.")
    return body


async def show_error(_request, error: HTTPException):
    return JSONResponse({"error": error.detail}, error.status_code)


def create_app(store: Store) -> Starlette:
    current: asyncio.Task | None = None  # the request being answered
    usage = {"limits": None, "problem": None}  # no limits yet means not checked yet
    usage_check: asyncio.Task | None = None
    usage_due = 0.0

    def busy() -> bool:
        return current is not None and not current.done()

    def refuse_if_busy() -> None:
        if busy():
            raise HTTPException(409, "The orchestrator is still working on your last message.")

    async def check_usage() -> None:
        nonlocal usage
        try:
            usage = {"limits": await read_usage(), "problem": None}
        except Exception:  # an old number would pass for the current one, so show none
            logging.exception("usage check failed")
            usage = {"limits": None, "problem": "Claude usage is unavailable right now."}

    def refresh_usage() -> None:
        """Start a check if one is due. Only the open page calls this, so nothing runs while nobody looks."""
        nonlocal usage_check, usage_due
        if time.monotonic() < usage_due or (usage_check and not usage_check.done()):
            return
        usage_due = time.monotonic() + USAGE_SECONDS
        usage_check = asyncio.create_task(check_usage())

    async def answer(text: str) -> None:
        nonlocal usage_due
        try:
            await ask(store, text)
        except Exception:  # ask() has already put the reason in the chat
            logging.exception("request failed")
        finally:
            usage_due = 0.0  # it has just used some

    async def get_state(_request):
        refresh_usage()
        tasks = [
            {key: task[key] for key in ("id", "title", "specialist", "status")} for task in reversed(store.tasks())
        ]
        return JSONResponse(
            {
                "busy": busy(),
                "usage": usage,
                "specialists": [{"name": name, "description": s.description} for name, s in SPECIALISTS.items()],
                "tasks": tasks,
                "approvals": [dict(row) for row in store.pending_approvals()],
                "chat": [dict(row) for row in store.chat()],
            }
        )

    async def get_task(request):
        task = store.task(request.path_params["task_id"])
        if task is None:
            raise HTTPException(404, "There is no such task.")
        return JSONResponse({"task": dict(task), "events": [dict(row) for row in store.events(task["id"])]})

    async def post_message(request):
        nonlocal current
        text = (await read_json(request)).get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_CHARS:
            raise HTTPException(400, f"Write a message of up to {MAX_MESSAGE_CHARS} characters.")
        refuse_if_busy()
        current = asyncio.create_task(answer(text.strip()))
        return JSONResponse({}, 202)

    async def post_new_chat(_request):
        refuse_if_busy()
        start_new_chat(store)
        return JSONResponse({})

    async def post_stop(_request):
        if not busy():
            raise HTTPException(409, "Nothing is running.")
        stopping = current
        stopping.cancel()
        await asyncio.wait([stopping], timeout=STOP_SECONDS)  # lets each task record that it was stopped
        end_children()  # cancelling ends the agents, but a command they started would carry on
        await asyncio.gather(stopping, return_exceptions=True)
        return JSONResponse({})

    async def post_approval(request):
        decision = (await read_json(request)).get("decision")
        if decision not in ("approved", "denied"):
            raise HTTPException(400, "The decision must be approved or denied.")
        if not store.settle_approval(request.path_params["approval_id"], decision):
            raise HTTPException(409, "That is no longer waiting for an answer.")
        return JSONResponse({})

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        yield
        running = [task for task in (current, usage_check) if task and not task.done()]
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)

    return Starlette(
        routes=[
            Route("/api/state", get_state),
            Route("/api/tasks/{task_id:int}", get_task),
            Route("/api/messages", post_message, methods=["POST"]),
            Route("/api/new-chat", post_new_chat, methods=["POST"]),
            Route("/api/stop", post_stop, methods=["POST"]),
            Route("/api/approvals/{approval_id:int}", post_approval, methods=["POST"]),
            Mount("/", StaticFiles(directory=ROOT / "static", html=True)),
        ],
        middleware=[
            Middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"]),
            Middleware(BaseHTTPMiddleware, dispatch=guard),
        ],
        exception_handlers={HTTPException: show_error},
        lifespan=lifespan,
    )


def main() -> None:
    WORKSPACE.mkdir(exist_ok=True)
    try:
        lock = claim_town(LOCK)
    except RuntimeError as error:
        sys.exit(str(error))
    end_children_with_me()
    store = Store(DATABASE)
    try:
        store.fail_interrupted()
        print(f"Agent town is at http://{HOST}:{PORT} (Ctrl+C stops it)", flush=True)
        uvicorn.run(create_app(store), host=HOST, port=PORT, log_level="warning")
    finally:
        store.close()
        lock.close()


if __name__ == "__main__":
    main()
