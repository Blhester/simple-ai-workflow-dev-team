"""Report real dev-team activity and serve its local 2D workplace (Python 3.11+)."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time
import tomllib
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
TOKEN_SCRIPT = Path(__file__).with_name("token_usage.py")
PRICING_SCRIPT = Path(__file__).with_name("model_pricing.py")
PRICING_DATA = ASSETS.parent / "model-pricing.json"
CREDIT_SCRIPT = Path(__file__).with_name("model_credits.py")
CREDIT_DATA = ASSETS.parent / "model-credits.json"
BACKEND_REVISION = hashlib.sha256(b"\0".join(path.read_bytes() for path in
    (Path(__file__), TOKEN_SCRIPT, PRICING_SCRIPT, PRICING_DATA, CREDIT_SCRIPT, CREDIT_DATA)
    if path.exists())).hexdigest()
_TOKEN_MODULE = None
_PRICING_MODULE = None
_CREDIT_MODULE = None
_TOKEN_LOCK = threading.Lock()


def token_module():
    global _TOKEN_MODULE
    with _TOKEN_LOCK:
        if _TOKEN_MODULE is None:
            spec = importlib.util.spec_from_file_location("_dev_team_tokens_" + BACKEND_REVISION, TOKEN_SCRIPT)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            _TOKEN_MODULE = module
    return _TOKEN_MODULE


def expected_token_workers(project, run_id):
    with closing(open_store(project)) as database:
        return ["coordinator"] + [row[0] for row in database.execute(
            "SELECT DISTINCT worker_id FROM assignments WHERE run_id=?", (run_id,))]


def pricing_module():
    global _PRICING_MODULE
    with _TOKEN_LOCK:
        if _PRICING_MODULE is None:
            spec = importlib.util.spec_from_file_location("_dev_team_prices_" + BACKEND_REVISION, PRICING_SCRIPT)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            _PRICING_MODULE = module
    return _PRICING_MODULE


def current_price_quote():
    prices = pricing_module()
    directory = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser().resolve() / "dev-team/pricing"
    now = datetime.now(timezone.utc).isoformat()
    if os.environ.get("DEV_TEAM_PRICING_OFFLINE") == "1":
        catalog = prices._read_catalog(directory / "model-pricing.json") or prices._read_catalog(PRICING_DATA)
        return {"catalog": catalog, "source_url": prices.SOURCE_URL,
                "fetched_at": catalog["fetched_at"] if catalog else None,
                "source_sha256": catalog["source_sha256"] if catalog else None,
                "stale": True, "refresh_error": "Offline pricing mode; rates were not refreshed"}
    return prices.refresh_catalog(directory, now)


def read_cost_quote(project, run_id):
    with closing(open_store(project)) as database:
        row = database.execute("SELECT quote FROM cost_quotes WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return None
    quote = json.loads(row["quote"])
    fetched = quote.get("fetched_at")
    if fetched:
        day = datetime.fromisoformat(fetched.replace("Z", "+00:00")).date()
        quote["stale"] = bool(quote.get("stale") or day != datetime.now(timezone.utc).date())
    return quote


def pin_cost_quotes(project, run_id=None):
    with closing(open_store(project)) as database:
        query = "SELECT id FROM runs WHERE id NOT IN (SELECT run_id FROM cost_quotes)"
        missing = [row["id"] for row in database.execute(query) if run_id is None or row["id"] == run_id]
    if not missing:
        return
    quote = current_price_quote()  # Network is bounded and outside the project transaction.
    if not quote.get("catalog"):
        return
    quote["pinned_at"] = datetime.now(timezone.utc).isoformat()
    with closing(open_store(project)) as database, database:
        for identity in missing:
            database.execute("INSERT OR IGNORE INTO cost_quotes VALUES (?,?)", (identity, json.dumps(quote)))


def cost_rate_evidence(rows, usage, quote):
    groups = {}
    unresolved_sources = 0
    statuses = {(c.get("worker_id"), c.get("thread_id"), c.get("turn_id")): c.get("status")
                for c in usage.get("contributors", [])}
    for row in rows:
        if not row.get("response_id"):
            unresolved_sources += 1
            continue
        estimate = pricing_module().estimate_response(row, quote["catalog"])
        categories = estimate["categories"]
        rates = {name: value["rate_per_million"] for name, value in categories.items()}
        key = json.dumps([row.get("worker_id"), estimate["model"], estimate["context"], rates], sort_keys=True)
        if key not in groups:
            groups[key] = {"worker_id": row.get("worker_id"), "model": estimate["model"],
                           "context": estimate["context"], "rates_per_million": rates,
                           "response_count": 0, "partial_responses": 0, "unpriced_responses": 0,
                           "pending_responses": 0, "reasons": [], "categories": {name: {
                               "known_tokens": 0, "known_token_responses": 0, "unknown_token_responses": 0,
                               "priced_responses": 0, "_amounts": []} for name in categories}}
        group = groups[key]
        group["response_count"] += 1
        group["partial_responses"] += estimate["status"] == "partial"
        group["unpriced_responses"] += estimate["status"] == "unavailable"
        group["pending_responses"] += statuses.get((row.get("worker_id"), row.get("thread_id"), row.get("turn_id"))) == "pending"
        group["reasons"] = list(dict.fromkeys(group["reasons"] + estimate["reasons"]))
        for name, value in categories.items():
            target = group["categories"][name]
            if value["tokens"] is None:
                target["unknown_token_responses"] += 1
            else:
                target["known_tokens"] += value["tokens"]
                target["known_token_responses"] += 1
            if value["usd"] is not None:
                target["_amounts"].append(Decimal(value["usd"]))
                target["priced_responses"] += 1
    for group in groups.values():
        amounts = []
        for category in group["categories"].values():
            values = category.pop("_amounts")
            category["priced_subtotal_usd"] = format(pricing_module()._sum(values), "f") if values else None
            if not category["known_token_responses"]:
                category["known_tokens"] = None
            amounts += values
        group["priced_subtotal_usd"] = format(pricing_module()._sum(amounts), "f") if amounts else None
    return {"currency": "USD", "unit_tokens": 1000000, "basis": "standard-api-equivalent",
            "groups": list(groups.values()), "unresolved_sources": unresolved_sources}


def cost_summary(project, run_id, usage, include_evidence=False):
    try:
        quote = read_cost_quote(project, run_id)
        if quote is None:
            return {"currency": "USD", "basis": "standard-api-equivalent", "status": "unavailable",
                    "priced_subtotal_usd": None, "reasons": ["A validated rate snapshot has not been pinned yet"],
                    "coverage": {"observed_responses": 0, "priced_responses": 0, "priced_categories": 0, "total_categories": 0},
                    "workers": [], "quote": None}
        rows = token_module().response_rows(project, run_id)
        result = pricing_module().estimate_run(rows, usage, quote)
        for item in [result, *result["workers"]]:
            if item["priced_subtotal_usd"] is not None:
                item["priced_subtotal_usd"] = format(Decimal(item["priced_subtotal_usd"]), "f")
        if include_evidence:
            result["rate_evidence"] = cost_rate_evidence(rows, usage, quote)
        return result
    except (OSError, ValueError, RuntimeError, AttributeError, sqlite3.Error) as error:
        return {"currency": "USD", "basis": "standard-api-equivalent", "status": "unavailable",
                "priced_subtotal_usd": None, "reasons": ["Cost evidence is unavailable: " + type(error).__name__],
                "coverage": {"observed_responses": 0, "priced_responses": 0, "priced_categories": 0, "total_categories": 0},
                "workers": [], "quote": None}


def credit_module():
    global _CREDIT_MODULE
    with _TOKEN_LOCK:
        if _CREDIT_MODULE is None:
            spec = importlib.util.spec_from_file_location("_dev_team_credits_" + BACKEND_REVISION, CREDIT_SCRIPT)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            _CREDIT_MODULE = module
    return _CREDIT_MODULE


def current_credit_quote():
    credits = credit_module()
    directory = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser().resolve() / "dev-team/pricing"
    if os.environ.get("DEV_TEAM_PRICING_OFFLINE") == "1":
        catalog = credits._read_catalog(directory / "model-credits.json") or credits._read_catalog(CREDIT_DATA)
        return {"catalog": catalog, "source_url": credits.SOURCE_URL,
                "fetched_at": catalog["fetched_at"] if catalog else None,
                "source_sha256": catalog["source_sha256"] if catalog else None,
                "stale": True, "refresh_error": "Offline pricing mode; rates were not refreshed"}
    return credits.refresh_catalog(directory, datetime.now(timezone.utc).isoformat())


def read_credit_quote(project, run_id):
    with closing(open_store(project)) as database:
        row = database.execute("SELECT quote FROM credit_quotes WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return None
    quote = json.loads(row["quote"])
    if quote.get("fetched_at"):
        day = datetime.fromisoformat(quote["fetched_at"].replace("Z", "+00:00")).date()
        quote["stale"] = bool(quote.get("stale") or day != datetime.now(timezone.utc).date())
    return quote


def pin_credit_quotes(project, run_id=None):
    with closing(open_store(project)) as database:
        missing = [row[0] for row in database.execute(
            "SELECT id FROM runs WHERE id NOT IN (SELECT run_id FROM credit_quotes)")
            if run_id is None or row[0] == run_id]
    if not missing:
        return
    quote = current_credit_quote()
    if not quote.get("catalog"):
        return
    quote["pinned_at"] = datetime.now(timezone.utc).isoformat()
    with closing(open_store(project)) as database, database:
        for identity in missing:
            database.execute("INSERT OR IGNORE INTO credit_quotes VALUES (?,?)", (identity, json.dumps(quote)))


def credit_summary(project, run_id, usage, include_evidence=False):
    try:
        quote = read_credit_quote(project, run_id)
        if quote is None:
            raise ValueError("A validated credit rate snapshot has not been pinned yet")
        rows = token_module().response_rows(project, run_id)
        result = credit_module().estimate_run(rows, usage, quote)
        if include_evidence:
            result["rate_evidence"] = credit_rate_evidence(rows, quote)
        return result
    except (OSError, ValueError, RuntimeError, AttributeError, sqlite3.Error) as error:
        return {"unit": "credits", "basis": "codex-standard-credit-equivalent", "status": "unavailable",
                "priced_subtotal_credits": None, "workers": [], "quote": None, "coverage": {},
                "reasons": ["Credit evidence is unavailable: " + str(error)]}


def credit_rate_evidence(rows, quote):
    groups = {}
    unresolved = 0
    for row in rows:
        if not row.get("response_id"):
            unresolved += 1
            continue
        estimate = credit_module().estimate_response(row, quote["catalog"])
        rates = {name: value["rate_per_million"] for name, value in estimate["categories"].items()}
        key = json.dumps([row.get("worker_id"), estimate.get("model"), rates], sort_keys=True)
        if key not in groups:
            groups[key] = {"worker_id": row.get("worker_id"), "model": estimate.get("model"),
                "rates_per_million": rates, "response_count": 0, "reasons": [],
                "categories": {name: {"known_tokens": 0, "known_token_responses": 0,
                    "unknown_token_responses": 0, "priced_responses": 0, "_amounts": []} for name in rates}}
        group = groups[key]
        group["response_count"] += 1
        group["reasons"] = list(dict.fromkeys(group["reasons"] + estimate["reasons"]))
        for name, value in estimate["categories"].items():
            category = group["categories"][name]
            if value["tokens"] is None:
                category["unknown_token_responses"] += 1
            else:
                category["known_tokens"] += value["tokens"]
                category["known_token_responses"] += 1
            if value["credits"] is not None:
                category["_amounts"].append(Decimal(value["credits"]))
                category["priced_responses"] += 1
    for group in groups.values():
        amounts = []
        for category in group["categories"].values():
            values = category.pop("_amounts")
            category["priced_subtotal_credits"] = format(credit_module()._sum(values), "f") if values else None
            if not category["known_token_responses"]:
                category["known_tokens"] = None
            amounts.extend(values)
        group["priced_subtotal_credits"] = format(credit_module()._sum(amounts), "f") if amounts else None
    return {"unit_tokens": 1000000, "basis": "codex-standard-credit-equivalent",
            "groups": list(groups.values()), "unresolved_sources": unresolved}


def worker_execution(project, role, contributors):
    models = sorted({model for item in contributors for model in item.get("models", []) if isinstance(model, str)})
    models = sorted(set(models) | {entry["model"] for item in contributors for entry in item.get("execution_contexts", [])
                                  if isinstance(entry.get("model"), str)})
    efforts = sorted({effort for item in contributors for effort in item.get("reasoning_efforts", []) if isinstance(effort, str)})
    configured = {}
    if role in ROLES:
        codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
        try:
            installation = json.loads((Path(__file__).resolve().parents[1] / "installation.json").read_text(encoding="utf-8"))
            if "CODEX_HOME" not in os.environ and isinstance(installation.get("codex_home"), str):
                codex_home = Path(installation["codex_home"]).expanduser()
        except (OSError, ValueError, TypeError):
            pass
        candidates = [project / ".codex/agents" / (role + ".toml"), codex_home / "agents" / (role + ".toml")]
        for path in candidates:
            try:
                configured = tomllib.loads(path.read_text(encoding="utf-8"))
                break
            except (OSError, ValueError):
                continue
    configured_model = configured.get("model")
    configured_effort = configured.get("model_reasoning_effort")
    reasons = list(dict.fromkeys(reason for item in contributors for reason in item.get("metadata_reasons", [])))
    if any(not item.get("reasoning_efforts") for item in contributors):
        reasons.append("Selected reasoning level is unknown for some recorded work")
    if any(not item.get("models") for item in contributors):
        reasons.append("Observed model is unknown for some recorded work")
    return {"models": models or ([configured_model] if configured_model else []),
            "reasoning_efforts": efforts or ([configured_effort] if configured_effort else []),
            "model_source": "observed" if models else "configured" if configured_model else "unavailable",
            "reasoning_source": "observed" if efforts else "configured" if configured_effort else "unavailable",
            "configured_model": configured_model, "configured_reasoning_effort": configured_effort,
            "reasons": reasons}


def display_amount(value):
    if value is None:
        return None
    amount = Decimal(value)
    with localcontext() as context:
        context.prec = max(50, len(amount.as_tuple().digits) + abs(amount.adjusted()) + 12)
        quantum = Decimal("0.000001") if abs(amount) >= Decimal("0.000001") or not amount else Decimal(1).scaleb(amount.adjusted() - 2)
        result = format(amount.quantize(quantum), "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def reconcile_consumption(project, usage, costs, credits, workers):
    contributors = {}
    for item in (usage or {}).get("contributors", []):
        contributors.setdefault(item["worker_id"], []).append(item)
    desks = {worker["worker_id"]: worker for worker in workers}
    for worker in workers:
        worker["execution"] = worker_execution(project, worker["role"], contributors.get(worker["worker_id"], []))
    credit_workers = {item["worker_id"]: item for item in credits.get("workers", [])}
    cost_workers = {item["worker_id"]: item for item in costs.get("workers", [])}
    identities = sorted(set(contributors) | set(credit_workers) | set(cost_workers))
    rows = []
    for identity in identities:
        desk = desks.get(identity)
        entries = contributors.get(identity, [])
        known_tokens = [item["totals"]["total_tokens"] for item in entries
                        if item.get("totals") and item["totals"].get("total_tokens") is not None]
        credit, cost = credit_workers.get(identity, {}), cost_workers.get(identity, {})
        rows.append({"worker_id": identity, "label": desk["display_name"] if desk else "Coordinator" if identity == "coordinator" else identity,
            "kind": "agent" if desk else "coordinator" if identity == "coordinator" else "other",
            "credit_status": credit.get("status", "unavailable"), "usd_status": cost.get("status", "unavailable"),
            "priced_subtotal_credits": credit.get("priced_subtotal_credits"), "priced_subtotal_usd": cost.get("priced_subtotal_usd"),
            "displayed_credits": display_amount(credit.get("priced_subtotal_credits")),
            "displayed_usd": display_amount(cost.get("priced_subtotal_usd")),
            "total_tokens": sum(known_tokens) if known_tokens else None,
            "execution": desk["execution"] if desk else worker_execution(project, None, entries)})
    reconciliation = {"precision": 6, "precision_usd": 6, "rows": rows,
        "unknown_credit_contributors": sum(row["credit_status"] != "complete" for row in rows),
        "unknown_usd_contributors": sum(row["usd_status"] != "complete" for row in rows)}
    for unit, source in (("credits", credits), ("usd", costs)):
        total = display_amount(source.get("priced_subtotal_" + unit))
        reconciliation["displayed_total_" + unit] = total
        with localcontext() as context:
            context.prec = 100
            known = sum((Decimal(row["displayed_" + unit]) for row in rows if row["displayed_" + unit] is not None), Decimal(0))
            reconciliation["displayed_rounding_" + unit] = format(Decimal(total) - known, "f") if total is not None else "0"
    credits["reconciliation"] = reconciliation


def usage_summary(project, run_id, workers):
    try:
        return token_module().summary(project, run_id, expected_worker_ids=workers)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        return {"status": "unavailable", "totals": None, "last_sync_at": None,
                "reasons": ["Usage data is unavailable: " + type(error).__name__], "contributors": [],
                "review": {"signal": "insufficient-evidence", "tokens_since_checkpoint": None, "checkpoint": None}}


def register_usage(project, run_id, worker_id, reason=None):
    try:
        return token_module().register(project, run_id, worker_id, reason=reason)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        # Reporting work must continue even when a shared turn cannot be claimed.
        print(f"Token tracking unavailable for {worker_id}: {error}", file=sys.stderr)
        return {"bound": False, "reason": str(error)}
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
CREATE TABLE IF NOT EXISTS cost_quotes (
    run_id TEXT PRIMARY KEY REFERENCES runs(id), quote TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS credit_quotes (
    run_id TEXT PRIMARY KEY REFERENCES runs(id), quote TEXT NOT NULL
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
    tokens = usage_summary(project, selected["id"], ["coordinator"] + [row["worker_id"] for row in assignments]) if selected else None
    costs = cost_summary(project, selected["id"], tokens) if selected else None
    credits = credit_summary(project, selected["id"], tokens) if selected else None
    if selected:
        reconcile_consumption(project, tokens, costs, credits, workers)
    return {"schema_version": 1, "project_id": hashlib.sha256(str(project).encode()).hexdigest()[:16],
            "project_name": project.name, "server_time": iso(now), "lease_seconds": LEASE_SECONDS,
            "run": selected, "runs": runs, "workers": workers,
            "token_usage": tokens, "cost_usage": costs, "credit_usage": credits}


class WorkplaceServer(ThreadingHTTPServer):
    # Windows permits multiple listeners when SO_REUSEADDR is enabled.
    allow_reuse_address = False

    def serve_forever(self, poll_interval=0.5):
        if not hasattr(self, "project"):
            return super().serve_forever(poll_interval)
        stopped = threading.Event()

        def collect_usage():
            previous_error = None
            while not stopped.is_set():
                if not self.usage_ready.wait(0.1):
                    continue
                try:
                    with closing(open_store(self.project)) as database:
                        owner = database.execute("SELECT instance_id FROM viewer WHERE singleton=1").fetchone()
                    if owner is None or owner["instance_id"] != self.instance_id:
                        return  # A replacement owns collection; the old HTTP viewer may remain open.
                    token_module().collect(self.project)
                    pin_cost_quotes(self.project)
                    pin_credit_quotes(self.project)
                    previous_error = None
                except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
                    message = f"Token collection unavailable: {type(error).__name__}"
                    if message != previous_error:
                        print(message, file=sys.stderr)
                    previous_error = message
                stopped.wait(1)

        collector = threading.Thread(target=collect_usage, name="dev-team-usage-" + self.instance_id, daemon=True)
        self.usage_thread = collector
        collector.start()
        try:
            super().serve_forever(poll_interval)
        finally:
            stopped.set()
            collector.join(timeout=6)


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
    server.project = project
    server.usage_ready = threading.Event()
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
            server.usage_ready.set()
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
    begin.add_argument("--no-usage-bind", action="store_true", help="Leave caller usage unbound when this turn spans tasks")
    end = commands.add_parser("run-end", help="Finish a task run and sleep all its workers")
    end.add_argument("--run", required=True)
    state = commands.add_parser("state", help="Print the current office JSON")
    state.add_argument("--run")
    bind = commands.add_parser("usage-bind", help="Bind a worker's actual Codex turn to this task")
    bind.add_argument("--run", required=True)
    bind.add_argument("--worker", default="coordinator")
    bind.add_argument("--thread-id")
    bind.add_argument("--turn-id")
    bind.add_argument("--session")
    bind.add_argument("--adapter", choices=("auto", "structured", "legacy"), default="auto")
    sync = commands.add_parser("usage-sync", help="Collect registered usage records")
    sync.add_argument("--run")
    usage = commands.add_parser("usage", help="Read task token usage and coverage")
    usage.add_argument("--run", required=True)
    usage.add_argument("--review-packet", action="store_true")
    checkpoint = commands.add_parser("usage-checkpoint", help="Record verified progress evidence for token review")
    checkpoint.add_argument("--run", required=True)
    checkpoint.add_argument("--outcome", choices=("progress", "no-progress", "blocked"), required=True)
    checkpoint.add_argument("--evidence", required=True)
    checkpoint.add_argument("--handbacks", type=int, default=0)
    for kind in ("start", "progress", "idle"):
        command = commands.add_parser(kind)
        command.add_argument("--run", required=True)
        command.add_argument("--worker", required=True)
        command.add_argument("--assignment", required=True)
        command.add_argument("--event-id")
        command.add_argument("--message", required=kind != "idle", default="")
        if kind == "start":
            command.add_argument("--role", choices=ROLES, required=True)
            command.add_argument("--no-usage-bind", action="store_true", help="Do not attribute a coordinator-relayed start to the caller")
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
            register_usage(project, result["run_id"], "coordinator",
                           "Caller usage binding deliberately skipped for a mixed-task turn" if args.no_usage_bind else None)
            try:
                pin_cost_quotes(project, result["run_id"])
                pin_credit_quotes(project, result["run_id"])
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
                print(f"Cost estimate remains unavailable: {type(error).__name__}", file=sys.stderr)
        elif args.command == "run-end":
            result = finish_run(project, args.run)
            try:
                token_module().collect(project)
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
                print(f"Final usage remains pending: {type(error).__name__}", file=sys.stderr)
        elif args.command == "state":
            result = snapshot(project, args.run)
        elif args.command.startswith("usage"):
            if args.run:
                snapshot(project, args.run)  # Reject unknown task IDs before recording usage.
            tokens = token_module()
            if args.command == "usage-bind":
                result = tokens.register(project, args.run, args.worker, args.thread_id, args.turn_id, args.session, args.adapter)
            elif args.command == "usage-sync":
                result = tokens.collect(project)
                pin_cost_quotes(project, args.run)
                pin_credit_quotes(project, args.run)
                if args.run:
                    result = usage_summary(project, args.run, expected_token_workers(project, args.run))
            elif args.command == "usage-checkpoint":
                tokens.collect(project)
                result = tokens.checkpoint(project, args.run, args.outcome, args.evidence, args.handbacks,
                                           expected_worker_ids=expected_token_workers(project, args.run))
            elif args.review_packet:
                result = tokens.review_packet(project, args.run, expected_worker_ids=expected_token_workers(project, args.run))
                result["cost_usage"] = cost_summary(project, args.run, result["usage"], include_evidence=True)
                result["credit_usage"] = credit_summary(project, args.run, result["usage"], include_evidence=True)
                reconcile_consumption(project, result["usage"], result["cost_usage"], result["credit_usage"], snapshot(project, args.run)["workers"])
            else:
                result = usage_summary(project, args.run, expected_token_workers(project, args.run))
        else:
            result = report(project, args.run, args.worker, args.assignment, args.command,
                            args.message, getattr(args, "role", None), args.event_id,
                            getattr(args, "reason", "finished"))
            if result.get("applied") and args.command == "start":
                register_usage(project, args.run, args.worker,
                               "Relayed start has no verified subject usage identity" if args.no_usage_bind else None)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as error:
        print(f"Workplace error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
