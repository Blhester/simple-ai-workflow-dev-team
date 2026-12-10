"""Incremental, local Codex usage accounting. No prompt or raw log text is retained.

Bindings own an entire thread/turn globally within CODEX_HOME. Reads do not collect;
the workplace collector calls collect independently of activity and run closure.
"""

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid


SCHEMA = """
CREATE TABLE IF NOT EXISTS bindings (
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, run_id TEXT NOT NULL,
 worker_id TEXT NOT NULL, thread_id TEXT NOT NULL, turn_id TEXT NOT NULL,
 session_path TEXT NOT NULL, requested_adapter TEXT NOT NULL, adapter TEXT NOT NULL,
 cursor INTEGER NOT NULL DEFAULT 0, registered_end INTEGER NOT NULL DEFAULT 0,
 discard INTEGER NOT NULL DEFAULT 0, completed INTEGER NOT NULL DEFAULT 0,
 observed INTEGER NOT NULL DEFAULT 0, totals TEXT NOT NULL DEFAULT '{}',
 baseline TEXT, reasons TEXT NOT NULL DEFAULT '[]', last_sync REAL,
 source_identity TEXT, models TEXT NOT NULL DEFAULT '[]',
 reasoning_efforts TEXT NOT NULL DEFAULT '[]', execution_contexts TEXT NOT NULL DEFAULT '[]',
 metadata_reasons TEXT NOT NULL DEFAULT '[]', pending_contexts TEXT NOT NULL DEFAULT '[]',
 UNIQUE(thread_id, turn_id)
);
CREATE TABLE IF NOT EXISTS unavailable (
 project TEXT NOT NULL, run_id TEXT NOT NULL, worker_id TEXT NOT NULL,
 reason TEXT NOT NULL, PRIMARY KEY(project, run_id, worker_id)
);
CREATE TABLE IF NOT EXISTS responses (
 thread_id TEXT NOT NULL, response_id TEXT NOT NULL, binding_id INTEGER NOT NULL,
 usage TEXT NOT NULL, pricing_metadata TEXT, PRIMARY KEY(thread_id, response_id)
);
CREATE TABLE IF NOT EXISTS checkpoints (
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, run_id TEXT NOT NULL,
 occurred REAL NOT NULL, outcome TEXT NOT NULL, evidence TEXT NOT NULL,
 handbacks INTEGER NOT NULL, snapshot TEXT NOT NULL, delta INTEGER,
 signal TEXT NOT NULL
);
"""
CORE = ("input_tokens", "output_tokens", "cached_input_tokens", "total_tokens")
BACKLOG = "Bounded collection has more source bytes to reconcile"
LEGACY_PROVISIONAL = "Automatic legacy adapter is provisional; watching for preferred structured usage"
UNKNOWN_CACHE = "Cached input token count is unavailable in observed usage"


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        raise ValueError(f"{label} must be nonempty text of at most 512 characters")
    return value.strip()


def _id(value, label):
    value = _text(value, label)
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return value


def _project(project):
    path = Path(project).expanduser().resolve()
    if not path.is_dir():
        raise ValueError(f"Project directory does not exist: {path}")
    return os.path.normcase(str(path))


def _home():
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser().resolve()


def _database(create=True):
    path = _home() / "dev-team" / "token-usage.sqlite3"
    if not create and not path.exists():
        return None
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path if create else path.as_uri() + "?mode=ro", uri=not create, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=10000")
    if create:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        binding_columns = {row["name"] for row in db.execute("PRAGMA table_info(bindings)")}
        if "models" not in binding_columns:
            db.execute("ALTER TABLE bindings ADD COLUMN models TEXT NOT NULL DEFAULT '[]'")
        replay_metadata = False
        for name in ("reasoning_efforts", "execution_contexts", "metadata_reasons", "pending_contexts"):
            if name not in binding_columns:
                db.execute(f"ALTER TABLE bindings ADD COLUMN {name} TEXT NOT NULL DEFAULT '[]'")
                replay_metadata = True
        if "pricing_metadata" not in {row["name"] for row in db.execute("PRAGMA table_info(responses)")}:
            db.execute("ALTER TABLE responses ADD COLUMN pricing_metadata TEXT")
            # One-time bounded dedup replay enriches historical responses. Clear
            # the cursor signature too; a stale guard would falsely imply damage.
            db.execute("UPDATE bindings SET cursor=0,discard=0,source_identity=NULL WHERE adapter='structured'")
        elif replay_metadata:
            # Replay structured sources once, within ordinary per-poll byte limits.
            # Response IDs deduplicate token totals while turn_context enriches metadata.
            db.execute("UPDATE bindings SET cursor=0,discard=0,source_identity=NULL WHERE adapter='structured'")
        db.commit()
    return db


def _iso(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp is not None else None


def _payload(record):
    if not isinstance(record, dict):
        return None, {}
    payload = record.get("payload", {})
    if not isinstance(payload, dict):
        return None, {}
    kind = record.get("type")
    return (payload.get("type") if kind == "event_msg" else kind), payload


def _usage(value):
    """Normalize actual usage. Cached/reasoning counts remain subsets."""
    if not isinstance(value, dict):
        raise ValueError("usage is missing or malformed")
    result = {}
    for key in (*CORE, "reasoning_output_tokens"):
        if key not in {"input_tokens", "output_tokens", "total_tokens"} and value.get(key) is None:
            continue
        if key in value and (not isinstance(value[key], (int, float)) or isinstance(value[key], bool)):
            raise ValueError("usage has malformed known counters")
    for key, number in value.items():
        if number is None:
            result[key] = None
        if isinstance(number, (int, float)) and not isinstance(number, bool):
            if number < 0 or not float(number).is_integer():
                raise ValueError("usage has invalid numeric counters")
            result[key] = int(number)
    for key in ("input_tokens", "output_tokens"):
        if key not in result or result[key] is None:
            raise ValueError("usage lacks input/output counters")
    cached = value.get("input_tokens_details", {})
    if "cached_input_tokens" not in result and isinstance(cached, dict):
        result["cached_input_tokens"] = cached.get("cached_tokens")
    result.setdefault("cached_input_tokens", None)
    reasoning = value.get("output_tokens_details", {})
    if "reasoning_output_tokens" not in result and isinstance(reasoning, dict) and "reasoning_tokens" in reasoning:
        result["reasoning_output_tokens"] = reasoning["reasoning_tokens"]
    for number in result.values():
        if number is None:
            continue
        if not isinstance(number, int) or isinstance(number, bool) or number < 0:
            raise ValueError("usage has invalid subset counters")
    if result["cached_input_tokens"] is not None and result["cached_input_tokens"] > result["input_tokens"]:
        raise ValueError("cached input exceeds input tokens")
    if result.get("reasoning_output_tokens") is not None and result["reasoning_output_tokens"] > result["output_tokens"]:
        raise ValueError("reasoning output exceeds output tokens")
    computed = result["input_tokens"] + result["output_tokens"]
    if "total_tokens" in result and result["total_tokens"] != computed:
        raise ValueError("total tokens disagrees with input plus output")
    result["total_tokens"] = computed
    return result


def _add(left, right):
    if not left:
        return dict(right)
    return {key: left[key] + right[key]
            if left.get(key) is not None and right.get(key) is not None else None
            for key in left.keys() | right.keys()}


def _pricing_breakdown_conflicts(result):
    writes = result.get("cache_write_tokens")
    w30, w12 = result.get("ttl_30m_tokens"), result.get("ttl_12h_tokens")
    conflicts = []
    if writes is not None and ((w30 is not None and w12 is not None and w30 + w12 != writes)
                               or sum(value or 0 for value in (w30, w12)) > writes):
        conflicts.append(("Cache-write total disagrees with TTL token counts",
                          ("cache_write_tokens", "ttl_30m_tokens", "ttl_12h_tokens")))
    known_writes = writes if writes is not None else sum(value or 0 for value in (w30, w12))
    if result.get("input_tokens") is not None and (result.get("cached_input_tokens") or 0) + known_writes > result["input_tokens"]:
        conflicts.append(("Cached reads and writes overlap or exceed response input",
                          ("cached_input_tokens", "cache_write_tokens", "ttl_30m_tokens", "ttl_12h_tokens")))
    return conflicts


def _pricing_metadata(payload, normalized):
    """Retain only response-owned price inputs, never source text or prompts."""
    raw = payload["usage"]
    conflicts = []
    conflict_fields = []

    def conflict(message, *fields):
        conflicts.append(message)
        conflict_fields.extend(fields)

    def count(name, *values):
        known = []
        for value in values:
            if value is None:
                continue
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                conflict(f"Invalid {name}", name)
            else:
                known.append(value)
        if len(set(known)) > 1:
            conflict(f"Conflicting {name} aliases", name)
        return known[0] if known else None

    details = raw.get("input_tokens_details")
    if details is not None and not isinstance(details, dict):
        conflict("Invalid input token details", "cached_input_tokens", "cache_write_tokens", "ttl_30m_tokens", "ttl_12h_tokens")
    details = details if isinstance(details, dict) else {}
    ttl = details.get("cache_write_tokens_details")
    if ttl is not None and not isinstance(ttl, dict):
        conflict("Invalid cache-write token details", "ttl_30m_tokens", "ttl_12h_tokens")
    ttl = ttl if isinstance(ttl, dict) else {}
    model = payload.get("model")
    if model is not None and (not isinstance(model, str) or not model.strip() or len(model) > 512):
        conflict("Invalid response model", "model")
        model = None
    result = {"model": model,
              "input_tokens": count("input_tokens", raw.get("input_tokens")),
              "cached_input_tokens": count("cached_input_tokens", normalized.get("cached_input_tokens"),
                                           raw.get("cached_input_tokens"), details.get("cached_tokens")),
              "cache_write_tokens": count("cache_write_tokens", details.get("cache_write_tokens"),
                                          raw.get("cache_write_input_tokens"), raw.get("cache_write_tokens")),
              "ttl_30m_tokens": count("ttl_30m_tokens", ttl.get("ttl_30m_tokens")),
              "ttl_12h_tokens": count("ttl_12h_tokens", ttl.get("ttl_12h_tokens"))}
    writes = result["cache_write_tokens"]
    w30, w12 = result["ttl_30m_tokens"], result["ttl_12h_tokens"]
    if writes == 0:
        result["ttl_30m_tokens"] = 0 if w30 is None else w30
        result["ttl_12h_tokens"] = 0 if w12 is None else w12
    for message, fields in _pricing_breakdown_conflicts(result):
        conflict(message, *fields)
    result["conflicts"] = list(dict.fromkeys(conflicts))
    result["conflict_fields"] = sorted(set(conflict_fields))
    return result


def _merge_pricing_metadata(prior, current, usage_conflict_fields=None):
    """Fill unknown fields on identical owned replay; preserve explicit conflicts."""
    result = {key: None for key in ("model", "input_tokens", "cached_input_tokens", "cache_write_tokens",
                                    "ttl_30m_tokens", "ttl_12h_tokens")}
    result.update(prior or {})
    conflicts = list(result.get("conflicts") or [])
    fields = list(result.get("conflict_fields") or [])
    conflicts.extend(current["conflicts"])
    fields.extend(current["conflict_fields"])
    if usage_conflict_fields:
        conflicts.append("Response identity was replayed with conflicting counters")
        fields.extend(usage_conflict_fields)
    for key, value in current.items():
        if key in {"conflicts", "conflict_fields"}:
            continue
        if result.get(key) is None:
            if not usage_conflict_fields:
                result[key] = value
        elif value is not None and result[key] != value:
            conflicts.append(f"Conflicting response {key}")
            fields.append(key)
    for message, affected in _pricing_breakdown_conflicts(result):
        conflicts.append(message)
        fields.extend(affected)
    result["conflicts"] = list(dict.fromkeys(conflicts))
    result["conflict_fields"] = sorted(set(fields))
    return result


def _breakdown_reasons(state):
    if state["totals"].get("cached_input_tokens") is None:
        _reason(state, UNKNOWN_CACHE)
    optional = [key for key, number in state["totals"].items() if number is None and key != "cached_input_tokens"]
    if optional:
        _reason(state, "Some usage breakdown fields are unavailable: " + ", ".join(sorted(optional)))


def discover(thread_id=None):
    """Find this process's own source/turn using bounded metadata inspection."""
    thread = thread_id or os.environ.get("CODEX_THREAD_ID")
    if not thread:
        return {"available": False, "reason": "CODEX_THREAD_ID is unavailable"}
    thread = _id(thread, "Thread ID")
    paths = list((_home() / "sessions").rglob(f"*{thread}*.jsonl"))
    if len(paths) != 1:
        return {"available": False, "thread_id": thread,
                "reason": "No unique session file matches the current thread"}
    path = paths[0].resolve()
    try:
        with path.open("rb") as stream:
            size = path.stat().st_size
            start = max(0, size - 262144)
            stream.seek(start)
            chunk = stream.read(262144)
        lines = chunk.splitlines()
        if start and lines:
            lines = lines[1:]
        turn = None
        for line in lines:
            try:
                kind, payload = _payload(json.loads(line))
            except (ValueError, UnicodeError):
                continue
            if kind == "token_usage_record" and payload.get("thread_id") == thread:
                turn = payload.get("turn_id") or turn
            elif kind == "turn_context":
                turn = payload.get("turn_id") or payload.get("id") or turn
            elif kind == "task_started":
                turn = payload.get("turn_id") or turn
        # Filename establishes the child thread; session_meta may be inherited.
        if turn:
            return {"available": True, "thread_id": thread, "turn_id": _id(turn, "Turn ID"),
                    "session_path": str(path), "adapter": "auto"}
        return {"available": False, "thread_id": thread, "session_path": str(path),
                "reason": "Current turn identity is unavailable in bounded session metadata"}
    except OSError as error:
        return {"available": False, "thread_id": thread,
                "reason": f"Session source is unreadable: {type(error).__name__}"}


def bind(project, run_id, worker_id, thread_id, turn_id, session_path, adapter="auto"):
    project, run_id, worker_id = _project(project), _id(run_id, "Run ID"), _id(worker_id, "Worker ID")
    thread_id, turn_id = _id(thread_id, "Thread ID"), _id(turn_id, "Turn ID")
    if adapter not in {"auto", "structured", "legacy"}:
        raise ValueError("Adapter must be auto, structured or legacy")
    path = Path(session_path).expanduser().resolve()
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    with closing(_database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT * FROM bindings WHERE thread_id=? AND turn_id=?", (thread_id, turn_id)).fetchone()
        if prior:
            if (prior["project"], prior["run_id"], prior["worker_id"], prior["session_path"], prior["requested_adapter"]) != (project, run_id, worker_id, str(path), adapter):
                raise ValueError("Thread/turn already belongs to a different task, worker or source")
            return {"bound": True, "binding_id": prior["id"], "existing": True}
        # Legacy starts at registration EOF. Its first later snapshot is a baseline.
        cursor = size if adapter == "legacy" else 0
        db.execute("INSERT INTO bindings(project,run_id,worker_id,thread_id,turn_id,session_path,requested_adapter,adapter,cursor,registered_end) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (project, run_id, worker_id, thread_id, turn_id, str(path), adapter, adapter, cursor, size))
        identity = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        db.execute("DELETE FROM unavailable WHERE project=? AND run_id=? AND worker_id=?", (project, run_id, worker_id))
    return {"bound": True, "binding_id": identity, "existing": False}


def register(project, run_id, worker_id, thread_id=None, turn_id=None, session_path=None, adapter="auto", reason=None):
    if reason is None and not all((thread_id, turn_id, session_path)):
        found = discover(thread_id)
        if found["available"]:
            thread_id, turn_id, session_path = found["thread_id"], found["turn_id"], found["session_path"]
        else:
            reason = found["reason"]
    if reason is None:
        return bind(project, run_id, worker_id, thread_id, turn_id, session_path, adapter)
    project, run_id, worker_id = _project(project), _id(run_id, "Run ID"), _id(worker_id, "Worker ID")
    with closing(_database()) as db, db:
        db.execute("INSERT INTO unavailable VALUES (?,?,?,?) ON CONFLICT(project,run_id,worker_id) DO UPDATE SET reason=excluded.reason",
                   (project, run_id, worker_id, _text(reason, "Unavailable reason")))
    return {"bound": False, "reason": reason}


def _reason(state, message):
    if message not in state["reasons"]:
        state["reasons"].append(message)


def _metadata_reason(state, message):
    if message not in state["metadata_reasons"] and len(state["metadata_reasons"]) < 16:
        state["metadata_reasons"].append(message)


def _own_execution_context(state, payload):
    model, effort = payload.get("model"), payload.get("effort")
    if model is not None and (not isinstance(model, str) or not model.strip() or len(model) > 512):
        _metadata_reason(state, "Invalid model in owned turn context")
        model = None
    if effort is not None and (not isinstance(effort, str) or not effort.strip() or len(effort) > 128):
        _metadata_reason(state, "Invalid reasoning effort in owned turn context")
        effort = None
    unavailable = "Observed reasoning effort is unavailable in owned turn context"
    if effort is not None:
        state["metadata_reasons"] = [reason for reason in state["metadata_reasons"] if reason != unavailable]
        if effort.strip() not in state["reasoning_efforts"] and len(state["reasoning_efforts"]) < 16:
            state["reasoning_efforts"].append(effort.strip())
    if model is None or effort is None:
        _metadata_reason(state, "Owned turn context has incomplete execution metadata")
    if model is not None and effort is not None:
        context = {"model": model.strip(), "reasoning_effort": effort.strip(), "source": "turn_context"}
        if context not in state["execution_contexts"] and len(state["execution_contexts"]) < 16:
            state["execution_contexts"].append(context)
        elif context not in state["execution_contexts"]:
            _metadata_reason(state, "Observed execution metadata exceeded the retained context limit")
        if len(state["execution_contexts"]) > 1:
            _metadata_reason(state, "Multiple observed turn contexts; execution metadata is mixed")


def _record(db, state, record, position):
    kind, payload = _payload(record)
    if kind == "token_usage_record" and (
            payload.get("thread_id") != state["thread_id"] or payload.get("turn_id") != state["turn_id"]):
        return  # Establish ownership before changing any adapter/accounting state.
    if kind == "task_complete" and state["turn_id"] in {payload.get("turn_id"), payload.get("root_turn_id")}:
        state["completed"] = 1
    if kind == "turn_context":
        turn = payload.get("turn_id") or payload.get("id")
        if (turn == state["turn_id"] and state.get("_verified_source", False)
                and state["adapter"] in {"auto", "legacy", "structured"}):
            if state.get("_structured_seen", False):
                _own_execution_context(state, payload)
            else:
                candidate = {}
                for key, limit in (("model", 512), ("effort", 128)):
                    value = payload.get(key)
                    if value is not None and (not isinstance(value, str) or not value.strip() or len(value) > limit):
                        _metadata_reason(state, f"Invalid {key} in owned turn context")
                        value = None
                    candidate[key] = value
                if candidate not in state["pending_contexts"]:
                    if len(state["pending_contexts"]) < 16:
                        state["pending_contexts"].append(candidate)
                    else:
                        _metadata_reason(state, "Pending execution metadata exceeded the retained context limit")
    if state["adapter"] == "legacy" and position > state["registered_end"] and kind in {"turn_context", "task_started"}:
        turn = payload.get("turn_id") or payload.get("id")
        if turn and turn != state["turn_id"]:
            state["completed"] = 1
    if kind == "token_usage_record":
        if state["adapter"] == "legacy":
            if state["requested_adapter"] != "auto":
                _reason(state, "Structured usage appeared in a legacy source; source families were not combined")
                return
            # Provisional cumulative amounts cannot be combined with responses.
            # Rewind on the next bounded collection to reconcile this family.
            state["totals"], state["observed"], state["completed"] = {}, 0, 0
            state["reasons"] = [reason for reason in state["reasons"]
                                if not reason.startswith(("Legacy cumulative", "Cumulative counters", "Cumulative differences", "Malformed cumulative", "Some usage breakdown"))
                                and reason not in {LEGACY_PROVISIONAL, UNKNOWN_CACHE}]
            state["_rewind"] = True
        state["adapter"] = "structured"
        state["baseline"] = None
        try:
            response = _id(payload.get("response_id"), "Response ID")
            usage = _usage(payload.get("usage"))
        except (ValueError, TypeError) as error:
            _reason(state, f"Malformed owned response usage: {error}")
            return
        state["_structured_seen"] = True
        for context in state["pending_contexts"]:
            _own_execution_context(state, context)
        state["pending_contexts"] = []
        prior = db.execute("SELECT * FROM responses WHERE thread_id=? AND response_id=?", (state["thread_id"], response)).fetchone()
        encoded = json.dumps(usage, sort_keys=True)
        metadata = _pricing_metadata(payload, usage)
        if prior:
            if prior["binding_id"] != state["id"] or prior["usage"] != encoded:
                _reason(state, "Response identity was replayed with conflicting ownership or counters")
            if prior["binding_id"] == state["id"]:
                old_metadata = json.loads(prior["pricing_metadata"]) if prior["pricing_metadata"] else None
                old_usage = json.loads(prior["usage"])
                changed = ["cache_write_tokens" if key == "cache_write_input_tokens" else key
                           for key in old_usage.keys() | usage.keys()
                           if key != "total_tokens" and old_usage.get(key) != usage.get(key)]
                metadata = _merge_pricing_metadata(old_metadata, metadata, changed)
                db.execute("UPDATE responses SET pricing_metadata=? WHERE thread_id=? AND response_id=?",
                           (json.dumps(metadata, sort_keys=True), state["thread_id"], response))
                model = metadata["model"]
                if (prior["usage"] == encoded and model is not None
                        and "model" not in metadata["conflict_fields"] and model not in state["models"]):
                    state["models"].append(model)
            return
        model = metadata["model"]
        if model is not None and model not in state["models"]:
            state["models"].append(model)
        db.execute("INSERT INTO responses(thread_id,response_id,binding_id,usage,pricing_metadata) VALUES (?,?,?,?,?)",
                   (state["thread_id"], response, state["id"], encoded, json.dumps(metadata, sort_keys=True)))
        state["totals"] = _add(state["totals"], usage)
        state["observed"] = 1
        _breakdown_reasons(state)
    elif kind == "token_count" and state["adapter"] != "structured":
        if state["completed"]:
            return
        info = payload.get("info")
        if not isinstance(info, dict) or not isinstance(info.get("total_token_usage"), dict):
            return  # Rate limit-only updates contain no counters.
        try:
            usage = _usage(info["total_token_usage"])
        except (ValueError, TypeError) as error:
            _reason(state, f"Malformed cumulative usage: {error}")
            return
        if state["adapter"] == "auto" and position <= state["registered_end"]:
            # Remember only a counter, never add inherited registration history.
            state["baseline"] = usage
            return
        if state["adapter"] == "auto":
            state["adapter"] = "legacy"
            state["baseline"] = None  # The registration prefix may be inherited.
        if state["requested_adapter"] == "auto":
            _reason(state, LEGACY_PROVISIONAL)
        _reason(state, "Legacy cumulative coverage starts at a registration baseline; earlier turn usage is unknown")
        baseline = state["baseline"]
        state["baseline"] = usage
        if baseline is None:
            return
        if any(usage.get(key) is not None and baseline.get(key) is not None and usage[key] < baseline[key]
               for key in set(usage) | set(baseline)):
            _reason(state, "Cumulative counters reset; a new baseline was established")
            return
        delta = {key: usage[key] - baseline[key]
                 if usage.get(key) is not None and baseline.get(key) is not None else None
                 for key in usage.keys() | baseline.keys()}
        try:
            delta = _usage(delta)
        except ValueError:
            _reason(state, "Cumulative differences were inconsistent; a new baseline was established")
            return
        state["totals"] = _add(state["totals"], delta)
        state["observed"] = 1
        _breakdown_reasons(state)


def _collect_source(db, row, maximum):
    state = dict(row)
    for key in ("totals", "reasons", "baseline", "models", "reasoning_efforts", "execution_contexts", "metadata_reasons", "pending_contexts"):
        state[key] = json.loads(state[key]) if state[key] is not None else None
    for key in ("reasoning_efforts", "execution_contexts", "metadata_reasons", "pending_contexts"):
        state[key] = state[key] or []
    path = Path(state["session_path"])
    try:
        path.relative_to((_home() / "sessions").resolve())
        under_sessions = True
    except ValueError:
        under_sessions = False
    state["_verified_source"] = under_sessions and state["thread_id"] in path.name and path.suffix == ".jsonl"
    bytes_read = 0
    try:
        stat = path.stat()
        identity = f"{stat.st_dev}:{stat.st_ino}"
        try:
            previous_identity = json.loads(state["source_identity"]) if state["source_identity"] else {}
        except ValueError:
            previous_identity = {"file": state["source_identity"]}
        if state["completed"] and stat.st_size == state["cursor"] and previous_identity.get("file") == identity:
            return 0  # Settled unchanged sources do not consume another source's budget.
        if stat.st_size < state["cursor"] or (previous_identity.get("file") and previous_identity["file"] != identity):
            state["cursor"], state["discard"], state["baseline"] = 0, 0, None
            _reason(state, "Source was truncated or replaced; retained known usage and reset the cursor/baseline")
        with path.open("rb") as stream:
            # A digest around the cursor detects truncate-and-regrow between polls.
            # Guard bytes share the same strict I/O budget, and are never retained.
            guard_size = min(16, state["cursor"])
            guard = b""
            budget = maximum
            if guard_size and maximum > guard_size:
                stream.seek(state["cursor"] - guard_size)
                guard = stream.read(guard_size)
                bytes_read += len(guard)
                budget -= len(guard)
                if previous_identity.get("guard_size") == guard_size and previous_identity.get("guard") != hashlib.sha256(guard).hexdigest():
                    state["cursor"], state["discard"], state["baseline"] = 0, 0, None
                    guard = b""
                    _reason(state, "Source was rewritten at the cursor; retained known usage and reset the cursor/baseline")
            stream.seek(state["cursor"])
            chunk = stream.read(budget)
            bytes_read += len(chunk)
        start = state["cursor"]
        offset = 0
        rewound = False
        while offset < len(chunk):
            newline = chunk.find(b"\n", offset)
            if newline < 0:
                if state["discard"] or (offset == 0 and len(chunk) == budget):
                    state["discard"] = 1
                    state["cursor"] = start + len(chunk)
                    _reason(state, "Oversized source line skipped within bounded collection")
                break  # A short trailing line is retried after the writer finishes it.
            end = newline + 1
            state["cursor"] = start + end
            if state["discard"]:
                state["discard"] = 0
            else:
                try:
                    record = json.loads(chunk[offset:newline])
                except (ValueError, UnicodeError):
                    _reason(state, "Malformed JSON source line skipped")
                else:
                    _record(db, state, record, state["cursor"])
                    if state.pop("_rewind", False):
                        state["cursor"], state["discard"], state["completed"] = 0, 0, 0
                        rewound = True
                        break
                    if state["completed"] and state["requested_adapter"] == "legacy":
                        break  # Completion owns the boundary; the next turn is unbound.
            offset = end
        if state["adapter"] == "auto" and state["cursor"] >= state["registered_end"] and state["baseline"] is not None:
            state["adapter"] = "legacy"
            state["baseline"] = None
            _reason(state, "Legacy cumulative coverage starts at a registration baseline; earlier turn usage is unknown")
            _reason(state, LEGACY_PROVISIONAL)
        if state["completed"] and state["adapter"] == "structured" and not state["reasoning_efforts"]:
            _metadata_reason(state, "Observed reasoning effort is unavailable in owned turn context")
        consumed = state["cursor"] - start
        tail = (guard + chunk[:consumed])[-16:]
        marker = {"file": identity}
        if not rewound and tail and len(tail) == min(16, state["cursor"]):
            marker.update(guard_size=len(tail), guard=hashlib.sha256(tail).hexdigest())
        state["source_identity"] = json.dumps(marker)
        state["reasons"] = [reason for reason in state["reasons"] if reason != BACKLOG]
        if state["cursor"] < stat.st_size and not (state["completed"] and state["requested_adapter"] == "legacy"):
            _reason(state, BACKLOG)
        # Transient absence can recover; damage/coverage reasons remain durable.
        state["reasons"] = [reason for reason in state["reasons"] if not reason.startswith("Session source is unreadable:")]
        state["last_sync"] = time.time()
    except OSError as error:
        _reason(state, f"Session source is unreadable: {type(error).__name__}")
    db.execute("UPDATE bindings SET adapter=?,cursor=?,discard=?,completed=?,observed=?,totals=?,baseline=?,reasons=?,last_sync=?,source_identity=?,models=?,reasoning_efforts=?,execution_contexts=?,metadata_reasons=?,pending_contexts=? WHERE id=?",
               (state["adapter"], state["cursor"], state["discard"], state["completed"], state["observed"],
                json.dumps(state["totals"]), json.dumps(state["baseline"]) if state["baseline"] is not None else None,
                json.dumps(state["reasons"]), state["last_sync"], state["source_identity"], json.dumps(sorted(state["models"])),
                json.dumps(sorted(state["reasoning_efforts"])), json.dumps(state["execution_contexts"], sort_keys=True),
                json.dumps(state["metadata_reasons"]), json.dumps(state["pending_contexts"]), state["id"]))
    return bytes_read


def collect(project, max_bytes_per_source=262144):
    project = _project(project)
    if not isinstance(max_bytes_per_source, int) or isinstance(max_bytes_per_source, bool) or max_bytes_per_source < 1:
        raise ValueError("Collection byte limit must be a positive integer")
    with closing(_database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT * FROM bindings WHERE project=? AND (completed=0 OR requested_adapter!='legacy') ORDER BY id", (project,)).fetchall()
        remaining = {}
        for row in rows:
            path = row["session_path"]
            budget = remaining.get(path, max_bytes_per_source)
            if budget:
                remaining[path] = budget - _collect_source(db, row, budget)
    return {"sources": len(rows)}


def _contributor(row):
    reasons = json.loads(row["reasons"])
    coverage_reasons = [reason for reason in reasons if reason != BACKLOG]
    settled = row["completed"] and BACKLOG not in reasons and LEGACY_PROVISIONAL not in reasons
    totals = json.loads(row["totals"]) if row["observed"] else None
    if totals is not None:
        status = "partial" if coverage_reasons else "complete" if settled else "pending"
    elif settled or any(reason.startswith("Session source is unreadable:") for reason in reasons):
        status = "unavailable"
        if settled:
            reasons = reasons + ["Turn completed without supported observed usage"]
    else:
        status = "pending"
        reasons = reasons + ["Waiting for supported usage records"]
    return {"worker_id": row["worker_id"], "thread_id": row["thread_id"], "turn_id": row["turn_id"],
            "status": status, "adapter": row["adapter"], "totals": totals,
            "last_sync_at": _iso(row["last_sync"]), "reasons": reasons,
            "models": json.loads(row["models"]) if "models" in row.keys() else [],
            "reasoning_efforts": json.loads(row["reasoning_efforts"]) if "reasoning_efforts" in row.keys() else [],
            "execution_contexts": json.loads(row["execution_contexts"]) if "execution_contexts" in row.keys() else [],
            "metadata_reasons": json.loads(row["metadata_reasons"]) if "metadata_reasons" in row.keys() else []}


def response_rows(project, run_id):
    """Read attributed price inputs without migration, collection or model guessing.

    Null response IDs are source placeholders: legacy or missing records cannot
    become a complete estimate just because another source has priceable usage.
    """
    project, run_id = _project(project), _id(run_id, "Run ID")
    result = []
    db = _database(create=False)
    if db is None:
        return result
    with closing(db):
        columns = {row["name"] for row in db.execute("PRAGMA table_info(responses)")}
        metadata_column = "r.pricing_metadata" if "pricing_metadata" in columns else "NULL"
        bindings = db.execute("SELECT * FROM bindings WHERE project=? AND run_id=? ORDER BY worker_id,thread_id,turn_id",
                              (project, run_id)).fetchall()
        for binding in bindings:
            rows = db.execute(f"SELECT r.response_id,r.usage,{metadata_column} AS pricing_metadata FROM responses r WHERE r.binding_id=? ORDER BY r.response_id",
                              (binding["id"],)).fetchall()
            identity = {key: binding[key] for key in ("worker_id", "thread_id", "turn_id")}
            for row in rows:
                result.append(dict(identity, response_id=row["response_id"], usage=json.loads(row["usage"]),
                                   pricing_metadata=json.loads(row["pricing_metadata"]) if row["pricing_metadata"] else None))
            if not rows or binding["adapter"] != "structured":
                result.append(dict(identity, response_id=None,
                                   usage=json.loads(binding["totals"]) if binding["observed"] and not rows else None,
                                   pricing_metadata=None))
        for row in db.execute("SELECT worker_id FROM unavailable WHERE project=? AND run_id=? ORDER BY worker_id", (project, run_id)):
            result.append({"worker_id": row["worker_id"], "thread_id": None, "turn_id": None,
                           "response_id": None, "usage": None, "pricing_metadata": None})
    return result


def _checkpoint_record(row):
    snapshot = json.loads(row["snapshot"])
    return {"id": row["id"], "timestamp": _iso(row["occurred"]), "outcome": row["outcome"],
            "evidence": row["evidence"], "handbacks": row["handbacks"], "totals": snapshot["totals"],
            "coverage": snapshot["status"], "contributors": snapshot["contributors"],
            "tokens_since_previous": row["delta"], "signal": row["signal"]}


def _known_growth(contributors, previous):
    """Only matched sources with known counters establish observed growth."""
    prior_sources = {(entry["worker_id"], entry["thread_id"], entry["turn_id"]): entry
                     for entry in previous}
    changes = []
    for entry in contributors:
        prior = prior_sources.get((entry["worker_id"], entry["thread_id"], entry["turn_id"]))
        if prior and prior["totals"] is not None and entry["totals"] is not None and prior["adapter"] == entry["adapter"]:
            changes.append(max(0, entry["totals"]["total_tokens"] - prior["totals"]["total_tokens"]))
    return sum(changes) if changes else None


def summary(project, run_id, expected_worker_ids=None):
    project, run_id = _project(project), _id(run_id, "Run ID")
    contributors, checkpoints = [], []
    db = _database(create=False)
    if db is not None:
        with closing(db):
            contributors = [_contributor(row) for row in db.execute("SELECT * FROM bindings WHERE project=? AND run_id=? ORDER BY worker_id,thread_id,turn_id", (project, run_id))]
            for row in db.execute("SELECT * FROM unavailable WHERE project=? AND run_id=? ORDER BY worker_id", (project, run_id)):
                contributors.append({"worker_id": row["worker_id"], "thread_id": None, "turn_id": None,
                                     "status": "unavailable", "adapter": None, "totals": None,
                                     "last_sync_at": None, "reasons": [row["reason"]], "models": []})
            checkpoints = db.execute("SELECT * FROM checkpoints WHERE project=? AND run_id=? ORDER BY id", (project, run_id)).fetchall()
    present = {entry["worker_id"] for entry in contributors}
    for worker in expected_worker_ids or []:
        worker = _id(worker, "Worker ID")
        if worker not in present:
            contributors.append({"worker_id": worker, "thread_id": None, "turn_id": None,
                                 "status": "unavailable", "adapter": None, "totals": None,
                                 "last_sync_at": None, "reasons": ["Worker has no task/session binding"], "models": []})
            present.add(worker)
    totals = None
    reasons = []
    for entry in contributors:
        if entry["totals"] is not None:
            totals = _add(totals or {}, entry["totals"])
        reasons.extend(f"{entry['worker_id']}: {reason}" for reason in entry["reasons"])
    statuses = {entry["status"] for entry in contributors}
    unknown_breakdown = sorted(key for key, number in (totals or {}).items() if number is None)
    if unknown_breakdown:
        reasons.append("Aggregate usage breakdown unavailable: " + ", ".join(unknown_breakdown))
    if totals is None:
        status = "pending" if statuses == {"pending"} else "unavailable"
    elif unknown_breakdown:
        status = "partial"
    elif statuses == {"complete"}:
        status = "complete"
    elif "partial" in statuses or "unavailable" in statuses:
        status = "partial"
    else:
        status = "pending"
    if not contributors:
        reasons.append("No task/session bindings are registered")
    checkpoint_value = _checkpoint_record(checkpoints[-1]) if checkpoints else None
    delta = None
    if totals is not None and checkpoint_value and checkpoint_value["totals"] is not None:
        delta = _known_growth(contributors, checkpoint_value["contributors"])
    synced = [entry["last_sync_at"] for entry in contributors if entry["last_sync_at"]]
    return {"status": status, "totals": totals, "last_sync_at": max(synced) if synced else None,
            "reasons": reasons, "contributors": contributors,
            "review": {"signal": checkpoint_value["signal"] if checkpoint_value else "none",
                       "tokens_since_checkpoint": delta, "checkpoint": checkpoint_value,
                       "observed_tokens_triggering_review": checkpoint_value["tokens_since_previous"]
                       if checkpoint_value and checkpoint_value["signal"] == "review-needed" else None}}


def checkpoint(project, run_id, outcome, evidence, handbacks, expected_worker_ids=None):
    project, run_id = _project(project), _id(run_id, "Run ID")
    if outcome not in {"progress", "no-progress", "blocked"}:
        raise ValueError("Checkpoint outcome must be progress, no-progress or blocked")
    evidence = _text(evidence, "Checkpoint evidence")
    if not isinstance(handbacks, int) or isinstance(handbacks, bool) or handbacks < 0:
        raise ValueError("Handbacks must be a nonnegative integer")
    snapshot = summary(project, run_id, expected_worker_ids)
    previous = snapshot["review"]["checkpoint"]
    current = snapshot["totals"]
    delta = None
    if current is not None and previous is None:
        delta = current["total_tokens"]  # Known observed usage since binding baseline.
    elif current is not None and previous["totals"] is not None:
        delta = _known_growth(snapshot["contributors"], previous["contributors"])
    signal = "none"
    if outcome == "no-progress":
        signal = "review-needed" if delta is not None and delta > 0 else "insufficient-evidence"
    with closing(_database()) as db, db:
        db.execute("INSERT INTO checkpoints(project,run_id,occurred,outcome,evidence,handbacks,snapshot,delta,signal) VALUES (?,?,?,?,?,?,?,?,?)",
                   (project, run_id, time.time(), outcome, evidence, handbacks, json.dumps(snapshot), delta, signal))
        row = db.execute("SELECT * FROM checkpoints WHERE id=last_insert_rowid()").fetchone()
    return _checkpoint_record(row)


def review_packet(project, run_id, expected_worker_ids=None):
    result = summary(project, run_id, expected_worker_ids)
    project, run_id = _project(project), _id(run_id, "Run ID")
    rows = []
    db = _database(create=False)
    if db is not None:
        with closing(db):
            rows = db.execute("SELECT * FROM checkpoints WHERE project=? AND run_id=? ORDER BY id", (project, run_id)).fetchall()
    return {"project": project, "run_id": run_id, "usage": result,
            "checkpoints": [_checkpoint_record(row) for row in rows],
            "interpretation": "Observed usage and supplied outcome evidence support human review; no waste verdict or automatic action is inferred."}
