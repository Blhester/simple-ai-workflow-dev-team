"""Codex Standard credit-equivalent estimates (not actual account debits)."""

from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import html
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request


SOURCE_URL = "https://learn.chatgpt.com/docs/pricing.md"
MAX_BYTES = 2 * 1024 * 1024
MODELS = {
    "gpt-6-luna": {"input": "2.5", "cached_input": "0.25", "output": "12.5"},
    "gpt-6.1-terra": {"input": "25", "cached_input": "1.25", "output": "125"},
    "gpt-6.1-sol": {"input": "50", "cached_input": "2.5", "output": "250"},
    "gpt-6.2-sol": {"input": "50", "cached_input": "2.5", "output": "250"},
    "gpt-6-sol": {"input": "50", "cached_input": "5", "output": "250"},
    "gpt-6.2-astra": {"input": "200", "cached_input": "10", "output": "1000"},
    "gpt-6-astra": {"input": "250", "cached_input": "25", "output": "1250"},
    "gpt-5.6-luna": {"input": "5", "cached_input": "0.5", "output": "30"},
}
BUNDLED_PATH = Path(__file__).resolve().parent.parent / "assets" / "model-credits.json"


def _timestamp(value):
    if isinstance(value, (int, float)):
        value = datetime.fromtimestamp(value, timezone.utc)
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("A timezone-aware timestamp is required")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _table(markdown):
    """Return only the credits table in the exact Token rates section."""
    sections = re.split(r"(?m)^##\s+", markdown)
    matches = [part for part in sections[1:] if part.splitlines()[0].strip() == "Token rates"]
    if len(matches) != 1:
        raise ValueError("Exactly one Token rates section is required")
    section = matches[0].split("\n## ", 1)[0]
    tables = re.findall(r"(?is)<table\b[^>]*>.*?</table>", section)
    if len(tables) != 1:
        raise ValueError("Exactly one Standard credit table is required")
    table = tables[0]
    rows = re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", table)
    if not rows:
        raise ValueError("Credit table has no rows")
    return table, rows


def _cells(row):
    cells = re.findall(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>", row)
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"(?is)<[^>]+>", " ", c))).strip() for c in cells]


def _credits(value):
    match = re.fullmatch(r"((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?) credits?", value)
    if not match:
        raise ValueError("Invalid Standard credit rate")
    return format(Decimal(match.group(1).replace(",", "")), "f")


def parse_standard(markdown, fetched_at):
    table, rows = _table(markdown)
    parsed = {}
    header = _cells(rows[0])
    if [x.lower() for x in header] != ["credits per 1m tokens", "input tokens", "cached input tokens", "output tokens"]:
        raise ValueError("Unsupported Standard credit table schema")
    aliases = {
        "GPT-6 Luna": "gpt-6-luna", "GPT-6.1 Terra": "gpt-6.1-terra",
        "GPT-6.1 Sol": "gpt-6.1-sol", "GPT-6.2 Sol": "gpt-6.2-sol",
        "GPT-6 Sol": "gpt-6-sol", "GPT-6.2 Astra": "gpt-6.2-astra",
        "GPT-6 Astra": "gpt-6-astra", "GPT-5.6 Luna": "gpt-5.6-luna",
    }
    for row in rows[1:]:
        cells = _cells(row)
        if not cells:
            raise ValueError("Empty Standard credit table row")
        name = cells[0]
        if name in aliases:
            if len(cells) != 4:
                raise ValueError("Malformed required Standard credit table row")
            model = aliases[name]
            if model in parsed:
                raise ValueError("Duplicate Standard model ID")
            parsed[model] = {"input": _credits(cells[1]), "cached_input": _credits(cells[2]),
                             "output": _credits(cells[3])}
    if parsed != MODELS:
        raise ValueError("Standard credit table is missing, changed, or has unexpected required model rates")
    catalog = {"schema_version": 1, "basis": "codex-standard-credit-equivalent", "unit": "credits",
               "unit_tokens": 1000000, "source_url": SOURCE_URL, "fetched_at": _timestamp(fetched_at),
               "source_sha256": hashlib.sha256(table.encode("utf-8")).hexdigest(), "models": parsed}
    _validate(catalog)
    return catalog


def _validate(catalog):
    if (not isinstance(catalog, dict) or catalog.get("schema_version") != 1
            or catalog.get("basis") != "codex-standard-credit-equivalent"
            or catalog.get("unit") != "credits" or catalog.get("unit_tokens") != 1000000
            or catalog.get("source_url") != SOURCE_URL
            or not re.fullmatch(r"[a-f0-9]{64}", catalog.get("source_sha256", ""))):
        raise ValueError("Invalid Codex credit catalog schema/provenance")
    _timestamp(catalog["fetched_at"])
    models = catalog.get("models")
    if not isinstance(models, dict) or set(models) != set(MODELS):
        raise ValueError("Credit catalog does not contain the supported model set")
    for model, categories in models.items():
        if set(categories) != {"input", "cached_input", "output"}:
            raise ValueError("Invalid credit categories")
        for rate in categories.values():
            if not isinstance(rate, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", rate):
                raise ValueError("Invalid credit rate")
    return catalog


def _read_catalog(path):
    try:
        return _validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def read_catalog(path=BUNDLED_PATH):
    """Read and validate a pinned/bundled catalog without making a network request."""
    catalog = _read_catalog(path)
    if catalog is None:
        raise ValueError(f"No valid Codex credit catalog at {path}")
    return catalog


def _atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            json.dump(value, target, indent=2, sort_keys=True)
            target.write("\n")
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class _OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if newurl != SOURCE_URL:
            raise ValueError("Pricing redirect left the official source URL")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download():
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "dev-team-model-credits/1"})
    with urllib.request.build_opener(_OfficialRedirect()).open(request, timeout=5) as response:
        if response.geturl() != SOURCE_URL:
            raise ValueError("Unexpected credit source URL")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Credit document exceeds 2 MiB")
    return raw.decode("utf-8")


def refresh_catalog(cache_dir, nowISO):
    now = _timestamp(nowISO)
    directory = Path(cache_dir)
    catalog = _read_catalog(directory / "model-credits.json") or _read_catalog(BUNDLED_PATH)
    error = None
    try:
        directory.mkdir(parents=True, exist_ok=True)
        marker = directory / ("credits-attempt-" + now[:10] + ".json")
        try:
            with marker.open("x", encoding="utf-8") as handle:
                json.dump({"attempted_at": now}, handle)
            attempt = True
        except FileExistsError:
            attempt = False
        if attempt:
            try:
                fresh = parse_standard(_download(), now)
                _atomic_json(directory / "model-credits.json", fresh)
                catalog = fresh
                _atomic_json(marker, {"attempted_at": now})
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                _atomic_json(marker, {"attempted_at": now, "refresh_error": error})
        else:
            try:
                marker_data = json.loads(marker.read_text(encoding="utf-8"))
                error = marker_data.get("refresh_error")
                if not error and (not catalog or catalog["fetched_at"][:10] != now[:10]):
                    error = "Daily refresh attempt has not produced a validated snapshot"
            except (OSError, ValueError, AttributeError):
                error = "Daily refresh attempt metadata is unavailable"
    except OSError as exc:
        error = f"{type(exc).__name__}: {exc}"
    quote = {"catalog": catalog, "source_url": SOURCE_URL,
             "fetched_at": catalog["fetched_at"] if catalog else None,
             "source_sha256": catalog["source_sha256"] if catalog else None,
             "stale": bool(error or not catalog or catalog["fetched_at"][:10] != now[:10])}
    if error:
        quote["refresh_error"] = error
    return quote


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _sum(values):
    values = list(values)
    with localcontext() as ctx:
        ctx.prec = max([len(str(x)) for x in values] + [28]) + len(str(len(values))) + 20
        return sum(values, Decimal(0))


def _amount(tokens, rate):
    with localcontext() as ctx:
        ctx.prec = len(str(tokens)) + len(rate) + 20
        return Decimal(tokens) * Decimal(rate) / Decimal(1000000)


def estimate_response(row, catalog):
    metadata, usage = row.get("pricing_metadata") or {}, row.get("usage") or {}
    model = metadata.get("model")
    conflicts = set(metadata.get("conflict_fields") or [])
    reasons = list(metadata.get("conflicts") or [])
    if conflicts:
        reasons.append("Pricing metadata conflict fields: " + ", ".join(sorted(conflicts)))
    rates = None
    if "model" not in conflicts and catalog:
        rates = catalog.get("models", {}).get(model)
    if rates is None:
        reasons.append("Actual response model has no exact Standard credit rate")
    total_value = metadata.get("input_tokens", usage.get("input_tokens"))
    cached_value = metadata.get("cached_input_tokens", usage.get("cached_input_tokens"))
    output_value = usage.get("output_tokens")
    total, cached, output = map(_count, (total_value, cached_value, output_value))
    if "input_tokens" in conflicts:
        total = None
    if "cached_input_tokens" in conflicts:
        cached = None
    if "output_tokens" in conflicts:
        output = None
    if cached is not None and total is not None and cached > total:
        reasons.append("Cached input exceeds total input")
        total = cached = None
    input_tokens = total - cached if total is not None and cached is not None else None
    if "input_tokens" in conflicts:
        input_tokens = None
    category_tokens = {"input": input_tokens, "cached_input": cached, "output": output}
    categories, amounts = {}, []
    for category, tokens in category_tokens.items():
        rate = rates.get(category) if rates else None
        value = _amount(tokens, rate) if tokens is not None and rate is not None else None
        categories[category] = {"tokens": tokens, "rate_per_million": rate,
                                "credits": format(value, "f") if value is not None else None}
        if value is not None:
            amounts.append(value)
        else:
            reasons.append(f"Unresolved {category} tokens or Standard credit rate")
    subtotal = _sum(amounts) if amounts else None
    status = "complete" if len(amounts) == 3 else "partial" if amounts else "unavailable"
    return {"worker_id": row.get("worker_id"), "response_id": row.get("response_id"), "model": model,
            "status": status, "priced_subtotal_credits": format(subtotal, "f") if subtotal is not None else None,
            "reasons": list(dict.fromkeys(reasons)), "categories": categories,
            "coverage": {"priced_categories": len(amounts), "total_categories": 3}}


def estimate_run(rows, usage, quote):
    """Estimate with a run-pinned quote; this function never fetches rates."""
    groups, contributors = {}, {}
    for item in (usage or {}).get("contributors", []):
        if isinstance(item, dict) and item.get("worker_id") is not None:
            contributors.setdefault(item["worker_id"], []).append(item)
            groups.setdefault(item["worker_id"], [])
    for row in rows:
        groups.setdefault(row.get("worker_id"), []).append(estimate_response(row, (quote or {}).get("catalog")))

    def aggregate(estimates, coverage_status):
        amounts = [Decimal(e["priced_subtotal_credits"]) for e in estimates if e["priced_subtotal_credits"] is not None]
        reasons = list(dict.fromkeys(r for e in estimates for r in e["reasons"]))
        complete = bool(estimates) and all(e["status"] == "complete" for e in estimates)
        status = "complete" if complete and coverage_status == "complete" else "partial" if amounts else "unavailable"
        if coverage_status == "pending":
            status = "pending"
            reasons.append("Actual usage is still pending")
        elif coverage_status != "complete":
            reasons.append("Actual usage coverage is incomplete")
        return {"status": status, "priced_subtotal_credits": format(_sum(amounts), "f") if amounts else None,
                "reasons": list(dict.fromkeys(reasons)), "coverage": {
                    "responses": len(estimates), "priced_responses": sum(bool(e["priced_subtotal_credits"]) for e in estimates),
                    "priced_categories": sum(e["coverage"]["priced_categories"] for e in estimates),
                    "total_categories": sum(e["coverage"]["total_categories"] for e in estimates)}}

    workers = []
    for worker_id, estimates in groups.items():
        statuses = {x.get("status", "unavailable") for x in contributors.get(worker_id, [])}
        worker_status = ("complete" if statuses == {"complete"} else "pending" if "pending" in statuses
                         else "unavailable" if statuses == {"unavailable"} else "partial") if statuses else (usage or {}).get("status", "unavailable")
        workers.append({"worker_id": worker_id, **aggregate(estimates, worker_status)})
    result = aggregate([e for group in groups.values() for e in group], (usage or {}).get("status", "unavailable"))
    result.update(basis="codex-standard-credit-equivalent", unit="credits", workers=workers,
                  quote={k: v for k, v in (quote or {}).items() if k != "catalog"})
    return result
