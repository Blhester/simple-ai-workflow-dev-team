"""Report real dev-team activity and serve its local 2D workplace (Python 3.11+)."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import sqlite3
import sys
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen
import uuid
import webbrowser


ROLES = {
    "dev-team-customer-rep": "Customer Rep",
    "dev-team-domain-specialist": "Domain Specialist",
    "dev-team-architect": "Architect",
    "dev-team-implementer": "Implementer",
    "dev-team-qa": "QA",
    "dev-team-documentation-specialist": "Documentation Specialist",
    "dev-team-process-reviewer": "Process Reviewer",
    "dev-team-evaluation-engineer": "Evaluation Engineer",
}
LEASE_SECONDS = 120
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "workplace"
# Identify the code loaded by this process, rather than rereading an updated
# file when an already-running server answers a later compatibility check.
BACKEND_REVISION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created REAL NOT NULL, closed REAL
);
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id), worker_id TEXT NOT NULL,
    assignment_id TEXT NOT NULL, role TEXT NOT NULL, status TEXT NOT NULL,
    activity TEXT, started REAL NOT NULL, updated REAL NOT NULL, expires REAL,
    UNIQUE(run_id, worker_id, assignment_id)
);
CREATE TABLE IF NOT EXISTS events (
    run_id TEXT NOT NULL REFERENCES runs(id), event_id TEXT NOT NULL,
    worker_id TEXT NOT NULL, assignment_id TEXT NOT NULL,
    kind TEXT NOT NULL, message TEXT NOT NULL, occurred REAL NOT NULL,
    PRIMARY KEY(run_id, event_id)
);
CREATE TABLE IF NOT EXISTS viewer (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    url TEXT NOT NULL, instance_id TEXT NOT NULL
);
"""


def checked_text(value, label, maximum=240):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{label} must contain 1 to {maximum} characters")
    return value.strip()


def project_path(value):
    project = Path(value).expanduser().resolve()
    if not project.is_dir():
        raise ValueError(f"Project directory does not exist: {project}")
    return project


def open_store(project):
    directory = project / ".dev-team"
    directory.mkdir(exist_ok=True)
    database = sqlite3.connect(directory / "workplace.sqlite3", timeout=10)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA busy_timeout=10000")
    database.execute("PRAGMA foreign_keys=ON")
    database.execute("PRAGMA journal_mode=WAL")
    database.executescript(SCHEMA)
    return database


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat() if timestamp is not None else None


def start_run(project, title, run_id=None):
    title = checked_text(title, "Title", 160)
    run_id = checked_text(run_id or uuid.uuid4().hex, "Run ID", 160)
    with closing(open_store(project)) as database, database:
        database.execute("BEGIN IMMEDIATE")
        existing = database.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if existing is not None:
            if existing["title"] != title or existing["closed"] is not None:
                raise ValueError("Run ID already belongs to a different or finished run")
        else:
            database.execute("INSERT INTO runs VALUES (?,?,?,NULL)", (run_id, title, time.time()))
    return {"run_id": run_id, "title": title}


def report(project, run_id, worker_id, assignment_id, kind, message="", role=None,
           event_id=None, idle_reason="finished", now=None):
    run_id = checked_text(run_id, "Run ID", 160)
    worker_id = checked_text(worker_id, "Worker ID", 160)
    assignment_id = checked_text(assignment_id, "Assignment ID", 160)
    event_id = checked_text(event_id or uuid.uuid4().hex, "Event ID", 160)
    if kind not in {"start", "progress", "idle"}:
        raise ValueError("Unknown activity event")
    if kind != "idle":
        message = checked_text(message, "Activity")
    elif message:
        message = checked_text(message, "Completion note")
    if idle_reason not in {"finished", "waiting", "failed"}:
        raise ValueError("Unknown idle reason")
    if kind == "start" and role not in ROLES:
        raise ValueError("Start requires a known dev-team role")
    # Include role and terminal reason in the idempotency comparison as well.
    payload = json.dumps({"message": message, "role": role if kind == "start" else None,
                          "reason": idle_reason if kind == "idle" else None}, sort_keys=True)
    now = time.time() if now is None else now
    with closing(open_store(project)) as database, database:
        database.execute("BEGIN IMMEDIATE")
        run = database.execute("SELECT closed FROM runs WHERE id=?", (run_id,)).fetchone()
        if run is None:
            raise ValueError("Unknown run ID")
        previous = database.execute("SELECT * FROM events WHERE run_id=? AND event_id=?", (run_id, event_id)).fetchone()
        if previous is not None:
            expected = (worker_id, assignment_id, kind, payload)
            actual = tuple(previous[key] for key in ("worker_id", "assignment_id", "kind", "message"))
            if expected != actual:
                raise ValueError("Event ID was reused with different content")
            return {"applied": False, "reason": "duplicate", "event_id": event_id}
        if run["closed"] is not None:
            raise ValueError("Run is finished")
        assignment = database.execute(
            "SELECT * FROM assignments WHERE run_id=? AND worker_id=? AND assignment_id=?",
            (run_id, worker_id, assignment_id),
        ).fetchone()
        if kind == "start":
            if assignment is not None:
                if assignment["role"] != role:
                    raise ValueError("Assignment role differs from its original start")
                return {"applied": False, "reason": "already_started", "event_id": event_id}
            database.execute(
                "INSERT INTO assignments (run_id,worker_id,assignment_id,role,status,activity,started,updated,expires) VALUES (?,?,?,?,?,?,?,?,?)",
                (run_id, worker_id, assignment_id, role, "working", message, now, now, now + LEASE_SECONDS),
            )
        else:
            if assignment is None:
                raise ValueError("Worker assignment has not started")
            latest = database.execute(
                "SELECT MAX(id) FROM assignments WHERE run_id=? AND worker_id=?", (run_id, worker_id),
            ).fetchone()[0]
            if assignment["id"] != latest:
                return {"applied": False, "reason": "superseded", "event_id": event_id}
            if assignment["status"] != "working":
                if kind == "idle":
                    return {"applied": False, "reason": "already_idle", "event_id": event_id}
                raise ValueError("Assignment is idle; start a new assignment to resume")
            status = "working" if kind == "progress" else idle_reason
            activity = message if kind == "progress" else None
            expires = now + LEASE_SECONDS if kind == "progress" else None
            database.execute("UPDATE assignments SET status=?,activity=?,updated=?,expires=? WHERE id=?",
                             (status, activity, now, expires, assignment["id"]))
        database.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                         (run_id, event_id, worker_id, assignment_id, kind, payload, now))
    return {"applied": True, "event_id": event_id}


def finish_run(project, run_id):
    with closing(open_store(project)) as database, database:
        database.execute("BEGIN IMMEDIATE")
        run = database.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if run is None:
            raise ValueError("Unknown run ID")
        if run["closed"] is None:
            now = time.time()
            database.execute("UPDATE runs SET closed=? WHERE id=?", (now, run_id))
            database.execute("UPDATE assignments SET status='run_closed',activity=NULL,expires=NULL,updated=? WHERE run_id=? AND status='working'", (now, run_id))
    return {"run_id": run_id, "status": "finished"}


def work_totals(assignments, events, created, until):
    """Replay accepted reports, excluding expired gaps and superseded work."""
    histories = {row["worker_id"]: [] for row in assignments}
    for event in events:
        histories.setdefault(event["worker_id"], []).append(event)
    totals = {}
    for worker_id, history in histories.items():
        owned = {row["assignment_id"]: row for row in assignments if row["worker_id"] == worker_id}
        starts = set()
        idles = set()
        latest = {}
        current = None
        live = False
        previous_time = -math.inf
        valid = bool(owned)
        total = 0
        for index, event in enumerate(history):
            identity, kind, occurred = event["assignment_id"], event["kind"], event["occurred"]
            if identity not in owned or not math.isfinite(occurred) or occurred < previous_time:
                valid = False
                break
            previous_time = occurred
            latest[identity] = occurred
            if kind == "start":
                if identity in starts or occurred != owned[identity]["started"]:
                    valid = False
                    break
                starts.add(identity)
                current, live = identity, True
            elif kind in {"progress", "idle"}:
                if identity != current or not live:
                    valid = False
                    break
                if kind == "idle":
                    idles.add(identity)
                    live = False
            else:
                valid = False
                break
            if kind in {"start", "progress"}:
                next_time = history[index + 1]["occurred"] if index + 1 < len(history) else until
                end = min(until, occurred + LEASE_SECONDS, next_time)
                total += max(0, end - max(created, occurred))
        # Historical assignment rows alone do not establish when work occurred.
        # A missing final idle or last report also makes that worker incomplete.
        for identity, row in owned.items():
            if identity not in starts or (row["status"] in {"finished", "waiting", "failed"} and identity not in idles):
                valid = False
            if row["status"] != "run_closed" and latest.get(identity) != row["updated"]:
                valid = False
        totals[worker_id] = total if valid else None
    return totals


def snapshot(project, run_id=None, now=None):
    now = time.time() if now is None else now
    with closing(open_store(project)) as database, database:
        database.execute("BEGIN")
        rows = database.execute("SELECT * FROM runs ORDER BY created DESC,id DESC").fetchall()
        runs = [{"id": row["id"], "title": row["title"], "status": "finished" if row["closed"] is not None else "working"} for row in rows]
        selected_row = next((row for row in rows if row["id"] == run_id), None) if run_id else next(iter(rows), None)
        if run_id and selected_row is None:
            raise ValueError("Unknown run ID")
        assignments = []
        history = []
        events = []
        if selected_row:
            history = database.execute("SELECT * FROM assignments WHERE run_id=? ORDER BY id", (selected_row["id"],)).fetchall()
            latest = {row["worker_id"]: row for row in history}
            assignments = sorted(latest.values(), key=lambda row: row["id"])
            events = database.execute(
                "SELECT * FROM events WHERE run_id=? ORDER BY rowid", (selected_row["id"],),
            ).fetchall()
    selected = None
    totals = {}
    if selected_row:
        end = selected_row["closed"] if selected_row["closed"] is not None else now
        totals = work_totals(history, events, selected_row["created"], end)
        selected = {"id": selected_row["id"], "title": selected_row["title"],
                    "status": "finished" if selected_row["closed"] is not None else "working",
                    "created_at": iso(selected_row["created"]), "finished_at": iso(selected_row["closed"]),
                    "elapsed_seconds": max(0, end - selected_row["created"]),
                    "agent_work_seconds": None if any(value is None for value in totals.values()) else sum(totals.values())}
    workers = []
    occupied_ids = {row["worker_id"] for row in assignments}
    for role, label in ROLES.items():
        instances = [row for row in assignments if row["role"] == role]
        if not instances:
            placeholder_id = "unassigned:" + role
            while placeholder_id in occupied_ids:
                placeholder_id = "unassigned:" + placeholder_id
            occupied_ids.add(placeholder_id)
            workers.append({"worker_id": placeholder_id, "role": role, "display_name": label,
                            "state": "idle", "idle_reason": "never_started", "activity": None,
                            "started_at": None, "updated_at": None, "lease_remaining_ms": 0, "work_seconds": 0})
        for number, row in enumerate(instances, 1):
            remaining = max(0, (row["expires"] or 0) - now)
            working = row["status"] == "working" and remaining > 0 and selected["status"] == "working"
            workers.append({"worker_id": row["worker_id"], "role": role,
                            "display_name": label + (f" {number}" if len(instances) > 1 else ""),
                            "state": "working" if working else "idle",
                            "idle_reason": None if working else ("expired" if row["status"] == "working" else row["status"]),
                            "activity": row["activity"] if working else None,
                            "started_at": iso(row["started"]), "updated_at": iso(row["updated"]),
                            "lease_remaining_ms": int(remaining * 1000) if working else 0,
                            "work_seconds": totals[row["worker_id"]]})
    return {"schema_version": 1, "project_id": hashlib.sha256(str(project).encode()).hexdigest()[:16],
            "project_name": project.name, "server_time": iso(now), "lease_seconds": LEASE_SECONDS,
            "run": selected, "runs": runs, "workers": workers}


class WorkplaceServer(ThreadingHTTPServer):
    # Windows permits multiple listeners when SO_REUSEADDR is enabled.
    allow_reuse_address = False


def make_server(project, port=0):
    instance_id = uuid.uuid4().hex
    backend_revision = BACKEND_REVISION
    routes = {"/": ("index.html", "text/html; charset=utf-8"),
              "/workplace.css": ("workplace.css", "text/css; charset=utf-8"),
              "/workplace.js": ("workplace.js", "text/javascript; charset=utf-8")}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            try:
                if url.path == "/api/health":
                    content = json.dumps({"service": "dev-team-workplace", "instance_id": instance_id,
                                          "backend_revision": backend_revision,
                                          "project_id": hashlib.sha256(str(project).encode()).hexdigest()[:16]}).encode("utf-8")
                    content_type = "application/json; charset=utf-8"
                elif url.path == "/api/state":
                    run_id = parse_qs(url.query).get("run", [None])[0]
                    content = json.dumps(snapshot(project, run_id)).encode("utf-8")
                    content_type = "application/json; charset=utf-8"
                elif url.path in routes:
                    filename, content_type = routes[url.path]
                    content = (ASSETS / filename).read_bytes()
                else:
                    self.send_error(404)
                    return
            except ValueError as error:
                self.send_error(404, str(error))
                return
            except (OSError, sqlite3.Error):
                self.send_error(503, "Workplace data is temporarily unavailable")
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_args):
            pass

    server = WorkplaceServer(("127.0.0.1", port), Handler)
    server.instance_id = instance_id
    return server


def viewer_is_healthy(record, project):
    try:
        url = urlsplit(record["url"])
        if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
                or url.path != "/" or url.query or url.fragment or url.username):
            return False
        with urlopen(record["url"] + "api/health", timeout=1) as response:
            health = json.load(response)
        return (isinstance(health, dict) and health.get("service") == "dev-team-workplace"
                and health.get("instance_id") == record["instance_id"]
                and health.get("backend_revision") == BACKEND_REVISION
                and health.get("project_id") == hashlib.sha256(str(project).encode()).hexdigest()[:16])
    except (OSError, ValueError):
        return False


def acquire_viewer(project, port=0):
    """Serialize launchers and reuse only a verified viewer for this project."""
    with closing(open_store(project)) as database, database:
        database.execute("BEGIN IMMEDIATE")
        existing = database.execute("SELECT * FROM viewer WHERE singleton=1").fetchone()
        if existing is not None and viewer_is_healthy(existing, project):
            return existing["url"], None
        server = make_server(project, port)
        address = f"http://127.0.0.1:{server.server_port}/"
        server.serve_thread = threading.Thread(target=server.serve_forever, daemon=True)
        try:
            server.serve_thread.start()
            record = {"url": address, "instance_id": server.instance_id}
            if not viewer_is_healthy(record, project):
                raise RuntimeError("The new workplace viewer did not become ready")
            # Publish only after health is responding, while holding the launch
            # transaction so another launcher cannot mistake startup for death.
            database.execute("INSERT OR REPLACE INTO viewer VALUES (1,?,?)", (address, server.instance_id))
            database.commit()
        except BaseException:
            if server.serve_thread.is_alive():
                server.shutdown()
                server.serve_thread.join()
            server.server_close()
            raise
    return address, server


def release_viewer(project, instance_id):
    with closing(open_store(project)) as database, database:
        database.execute("DELETE FROM viewer WHERE singleton=1 AND instance_id=?", (instance_id,))


def open_browser(address):
    try:
        if webbrowser.open(address, new=0):
            return True
    except (OSError, webbrowser.Error):
        pass
    print(f"Automatic browser opening was unavailable. Open {address}", file=sys.stderr)
    return False


def serve_workplace(project, port=0, open_requested=False, run_id=None):
    if run_id is not None:
        snapshot(project, run_id)
    base_address, server = acquire_viewer(project, port)
    address = base_address + ("?" + urlencode({"run": run_id}) if run_id is not None else "")
    if server is None:
        print(address, flush=True)
        if open_requested:
            open_browser(address)
        return 0
    thread = server.serve_thread
    try:
        with server:
            print(address, flush=True)
            if open_requested:
                open_browser(address)
            try:
                thread.join()
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                thread.join()
    finally:
        release_viewer(project, server.instance_id)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=project_path, default=Path.cwd(), help="Application project directory")
    commands = parser.add_subparsers(dest="command", required=True)
    begin = commands.add_parser("run-start", help="Create a task run")
    begin.add_argument("--title", required=True)
    begin.add_argument("--run")
    end = commands.add_parser("run-end", help="Finish a task run and sleep all its workers")
    end.add_argument("--run", required=True)
    state = commands.add_parser("state", help="Print the current office JSON")
    state.add_argument("--run")
    for kind in ("start", "progress", "idle"):
        command = commands.add_parser(kind)
        command.add_argument("--run", required=True)
        command.add_argument("--worker", required=True)
        command.add_argument("--assignment", required=True)
        command.add_argument("--event-id")
        command.add_argument("--message", required=kind != "idle", default="")
        if kind == "start":
            command.add_argument("--role", choices=ROLES, required=True)
        if kind == "idle":
            command.add_argument("--reason", choices=("finished", "waiting", "failed"), default="finished")
    serve = commands.add_parser("serve", help="Launch a local read-only workplace viewer")
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--open", action="store_true", help="Open the local URL in the default browser")
    serve.add_argument("--run", help="Open the specified task run")
    args = parser.parse_args()
    try:
        project = project_path(args.project)
        if args.command == "serve":
            return serve_workplace(project, args.port, args.open, args.run)
        if args.command == "run-start":
            result = start_run(project, args.title, args.run)
        elif args.command == "run-end":
            result = finish_run(project, args.run)
        elif args.command == "state":
            result = snapshot(project, args.run)
        else:
            result = report(project, args.run, args.worker, args.assignment, args.command,
                            args.message, getattr(args, "role", None), args.event_id,
                            getattr(args, "reason", "finished"))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as error:
        print(f"Workplace error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
