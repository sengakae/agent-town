"""The town's web page, for this computer only. Run with: python server.py"""
import argparse
import asyncio
import contextlib
import json
import logging
import os
import re
import secrets
import socket
import sys
import threading
import time

import uvicorn
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from approvals import workspace_file
from processes import end_children, end_children_with_me, note_children
from store import Store, claim_town
from town import DATABASE, LOCK, ROOT, SPECIALISTS, WORKSPACE, ask, make_folders, start_new_chat
from usage import read_usage

HOST = "127.0.0.1"
PORT = 8765
MAX_MESSAGE_CHARS = 20_000
MAX_REQUESTS = 3  # messages answered at once
MAX_DELETE = 500
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_NAME_CHARS = 100
UPLOADS = "uploads"  # in the workspace, where the agents can open them
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")  # the links static/markdown.js draws
PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}  # no SVG: opened on its own, it could run a script here
STOP_SECONDS = 2
REPORT_SECONDS = 1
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
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)  # a picture keeps its stricter policy
    return response


async def read_json(request) -> dict:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected a JSON object.")
    return body


async def stop_tasks(tasks: list[asyncio.Task]) -> None:
    note_children()
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks, timeout=STOP_SECONDS)  # lets each one record that it was stopped
    end_children()  # cancelling ends the agents, but a command they started would carry on
    await asyncio.gather(*tasks, return_exceptions=True)


async def show_error(_request, error: HTTPException):
    return JSONResponse({"error": error.detail}, error.status_code)


def create_app(store: Store) -> Starlette:
    requests: set[asyncio.Task] = set()  # the messages being answered
    main: list[asyncio.Task] = []  # the one that continues the kept chat; any others run on the side
    missed: list[tuple[str, str]] = []  # side exchanges the kept chat has not heard yet
    usage = {"limits": None, "problem": None}  # no limits yet means not checked yet
    usage_check: asyncio.Task | None = None
    usage_due = 0.0

    def busy() -> bool:
        return any(not request.done() for request in requests)

    def refuse_if_busy() -> None:
        if busy():
            raise HTTPException(409, "The orchestrator is still working on your last message.")

    def refuse_if_full() -> None:
        if sum(not request.done() for request in requests) >= MAX_REQUESTS:
            raise HTTPException(409, f"The orchestrator is already answering {MAX_REQUESTS} messages. Wait for one.")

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

    async def answer(text: str, side: bool) -> None:
        nonlocal usage_due
        heard = [] if side else missed[:]
        try:
            reply = await ask(store, text, side=side, missed=heard)
            if side:
                missed.append((text, reply))
            else:
                del missed[: len(heard)]
        except Exception:  # ask() has already put the reason in the chat
            logging.exception("request failed")
        finally:
            usage_due = 0.0  # it has just used some

    async def get_state(_request):
        refresh_usage()
        tasks = [
            {key: task[key] for key in ("id", "title", "specialist", "status", "talk", "asker", "project")}
            for task in reversed(store.tasks())
        ]
        return JSONResponse(
            {
                "busy": busy(),
                "full": sum(not request.done() for request in requests) >= MAX_REQUESTS,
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

    async def post_delete_task(request):
        if not store.delete_task(request.path_params["task_id"]):
            raise HTTPException(409, "That task is still being worked on, or is already gone.")
        return JSONResponse({})

    async def post_delete_tasks(request):
        ids = (await read_json(request)).get("ids")
        if not isinstance(ids, list) or not ids or len(ids) > MAX_DELETE or not all(type(i) is int for i in ids):
            raise HTTPException(400, f"Choose between 1 and {MAX_DELETE} tasks.")
        return JSONResponse({"deleted": store.delete_tasks(ids)})

    async def get_picture(request):
        """A picture the chat or a task's result shows, such as one the carpenter made."""
        target = workspace_file(WORKSPACE, request.path_params["path"])
        if target is None or target.suffix.lower() not in PICTURES or not target.is_file() or not linked(target):
            raise HTTPException(404, "No message shows that picture.")
        return FileResponse(target, headers={"Content-Security-Policy": "sandbox"})

    def linked(target) -> bool:
        """Whether a message or task result links to this file, read as the page reads it."""
        return any(
            workspace_file(WORKSPACE, re.sub(r"^\.?/", "", link)) == target
            for text in store.linked_texts()
            for link in LINK.findall(text)
            if ".." not in link and ":" not in link  # the page shows these as text, not links
        )

    async def get_file(request):
        """A file in the workspace that the chat links to, such as one the carpenter made or the user attached."""
        target = workspace_file(WORKSPACE, request.path_params["path"])
        if target is None or not target.is_file() or not linked(target):
            raise HTTPException(404, "No message links to that file.")
        # A download, never shown here: a page in the workspace must not run as this one.
        return FileResponse(target, filename=target.name, content_disposition_type="attachment",
                            headers={"Content-Security-Policy": "sandbox"})

    async def post_upload(request):
        """One file from the user, saved under uploads/ for the chat to link to. The body is the file itself."""
        name = re.split(r"[\\/]", request.query_params.get("name", ""))[-1]
        name = re.sub(r"[^\w.-]", "_", name).strip(".")[:MAX_NAME_CHARS]  # no spaces: the path goes in a Markdown link
        if not name:
            raise HTTPException(400, "The file needs a name.")
        too_big = HTTPException(413, f"Files can be up to {MAX_UPLOAD_BYTES // 1024 // 1024} MB.")
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_UPLOAD_BYTES:
            raise too_big
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_UPLOAD_BYTES:
                raise too_big
        if not data:
            raise HTTPException(400, "That file is empty.")
        folder = WORKSPACE / UPLOADS
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{secrets.token_hex(4)}-{name}"  # two files of the same name never overwrite each other
        target.write_bytes(data)
        return JSONResponse({"path": f"{UPLOADS}/{target.name}"}, 201)

    async def post_message(request):
        text = (await read_json(request)).get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_CHARS:
            raise HTTPException(400, f"Write a message of up to {MAX_MESSAGE_CHARS} characters.")
        refuse_if_full()
        side = bool(main) and not main[0].done()
        request_task = asyncio.create_task(answer(text.strip(), side))
        if not side:
            main[:] = [request_task]
        requests.add(request_task)
        request_task.add_done_callback(requests.discard)
        return JSONResponse({}, 202)

    async def post_new_chat(_request):
        refuse_if_busy()
        start_new_chat(store)
        return JSONResponse({})

    async def post_stop(_request):
        if not busy():
            raise HTTPException(409, "Nothing is running.")
        await stop_tasks([request for request in requests if not request.done()])
        return JSONResponse({})

    async def post_approval(request):
        decision = (await read_json(request)).get("decision")
        if decision not in ("approved", "denied", "approved_all"):
            raise HTTPException(400, "The decision must be approved, approved_all or denied.")
        approval = store.approval(request.path_params["approval_id"])
        if approval is None or approval["status"] != "pending":
            raise HTTPException(409, "That is no longer waiting for an answer.")
        if decision == "approved_all":  # this task only: its next tasks, and every other one, still ask
            store.trust_task(approval["task_id"])
        elif not store.settle_approval(approval["id"], decision):
            raise HTTPException(409, "That is no longer waiting for an answer.")
        return JSONResponse({})

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        yield
        await stop_tasks([task for task in (*requests, usage_check) if task and not task.done()])

    app = Starlette(
        routes=[
            Route("/api/state", get_state),
            Route("/api/tasks/{task_id:int}", get_task),
            Route("/api/tasks/{task_id:int}/delete", post_delete_task, methods=["POST"]),
            Route("/api/tasks/delete", post_delete_tasks, methods=["POST"]),
            Route("/pictures/{path:path}", get_picture),
            Route("/api/uploads", post_upload, methods=["POST"]),
            Route("/files/{path:path}", get_file),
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
    app.state.busy = busy
    return app


class TownServer(uvicorn.Server):
    """Serves the page. Given the desktop app's end of a pipe, it also reports to the app and stops with it.

    The app reads "ready <address>" once. Then, whenever one changes, "working <0 or 1>" while a request is being
    answered, and "waiting <count>" for approvals.
    """

    def __init__(self, store: Store, app_pipe: int | None = None):
        app = create_app(store)
        super().__init__(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=STOP_SECONDS))
        self.busy = app.state.busy
        self.store = store
        self.app_pipe = app_pipe

    async def startup(self, sockets=None) -> None:
        await super().startup(sockets)
        address = f"http://{HOST}:{sockets[0].getsockname()[1]}"
        if self.app_pipe is None:
            print(f"MomenTown is at {address} (Ctrl+C stops it)", flush=True)
            return
        print(f"ready {address}", flush=True)
        threading.Thread(target=self._stop_with_app, daemon=True).start()
        self.reporting = asyncio.create_task(self._report())

    def _stop_with_app(self) -> None:
        with contextlib.suppress(OSError):  # a broken pipe also means the app is gone
            while os.read(self.app_pipe, 1024):  # empty once the app quits or crashes
                pass
        self.should_exit = True

    async def _report(self) -> None:
        reported = {"working": 0, "waiting": 0}
        while not self.should_exit:
            now = {"working": int(self.busy()), "waiting": len(self.store.pending_approvals())}
            for name, value in now.items():
                if value != reported[name]:
                    print(f"{name} {value}", flush=True)
            reported = now
            await asyncio.sleep(REPORT_SECONDS)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", action="store_true", help="started by the desktop app: stop when its pipe closes")
    app_pipe = sys.stdin.fileno() if parser.parse_args().app else None
    make_folders()
    try:
        lock = claim_town(LOCK)
    except RuntimeError as error:
        sys.exit(str(error))
    door = socket.socket()
    if sys.platform != "win32":  # or a restart is refused for a minute; on Windows it would let two towns share the port
        door.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        door.bind((HOST, PORT))
    except OSError as error:
        sys.exit(f"Port {PORT} is not available. Another copy of MomenTown may be open. ({error.strerror})")
    end_children_with_me()
    store = Store(DATABASE)
    try:
        store.fail_interrupted()
        with contextlib.suppress(KeyboardInterrupt):
            TownServer(store, app_pipe).run(sockets=[door])
    finally:
        store.close()
        lock.close()


if __name__ == "__main__":
    main()
