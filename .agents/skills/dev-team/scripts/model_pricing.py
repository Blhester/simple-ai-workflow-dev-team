"""Standard API-equivalent estimates; never subscription charges or budgets.

Only response-owned metadata selects a model and context. Unknown quantities and
rates stay unknown. Public amounts are unrounded decimal strings.
"""

from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request


SOURCE_URL = "https://developers.openai.com/api/docs/pricing.md"
MAX_BYTES = 2 * 1024 * 1024
CATEGORIES = ("input", "cached_input", "write_30m", "write_12h", "output")
RATE_ORDER = ("input", "output", "cached_input", "write_30m", "write_12h")
WIDE_HEADER = ["Model"] + [f"{context} context {name}" for context in ("Short", "Long")
                           for name in ("input", "output", "cached input", "30m write", "12h write")]
SIMPLE_HEADER = ["Model", "Input", "Output", "Cached input"]
BUNDLED_PATH = Path(__file__).resolve().parent.parent / "assets" / "model-pricing.json"


def _timestamp(value):
    if isinstance(value, (int, float)):
        value = datetime.fromtimestamp(value, timezone.utc)
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("A timezone-aware timestamp is required")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _rate(text):
    if text == "-":
        return None
    if not re.fullmatch(r"\$[0-9]+(?:\.[0-9]+)?", text):
        raise ValueError("Invalid Standard price")
    return format(Decimal(text[1:]), "f")


def parse_standard(markdown, fetched_at):
    """Parse only the exact Standard h3, stopping at the next h1/h2/h3."""
    lines = markdown.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == "### Standard pricing data"]
    if len(starts) != 1:
        raise ValueError("Exactly one Standard pricing data section is required")
    models, header = {}, None
    for line in lines[starts[0] + 1:]:
        line = line.strip()
        if re.match(r"#{1,3}\s", line):
            break
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if cells[0] == "Model":
            if cells not in (WIDE_HEADER, SIMPLE_HEADER):
                raise ValueError("Unsupported Standard table schema")
            header = cells
            continue
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        if header is None or len(cells) != len(header):
            raise ValueError("Malformed Standard table row")
        # This is the published context annotation, not a model alias rule.
        model = cells[0].removesuffix(" (<272K context length)")
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", model) or model in models:
            raise ValueError("Invalid or duplicate Standard model ID")
        rates = [_rate(cell) for cell in cells[1:]]
        if header == WIDE_HEADER:
            models[model] = {"short": dict(zip(RATE_ORDER, rates[:5])),
                             "long": dict(zip(RATE_ORDER, rates[5:]))}
        else:
            models[model] = {"all": dict(zip(RATE_ORDER, rates + [None, None]))}
    if not models:
        raise ValueError("Standard pricing table is empty")
    catalog = {"schema_version": 1, "currency": "USD", "basis": "standard-api-equivalent",
               "unit_tokens": 1000000, "context_input_threshold": 272000,
               "source_url": SOURCE_URL, "fetched_at": _timestamp(fetched_at),
               "source_sha256": hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
               "models": models}
    _validate(catalog)
    return catalog


def _validate(catalog):
    if (catalog.get("schema_version") != 1 or catalog.get("currency") != "USD"
            or catalog.get("basis") != "standard-api-equivalent"
            or catalog.get("unit_tokens") != 1000000
            or catalog.get("context_input_threshold") != 272000
            or catalog.get("source_url") != SOURCE_URL
            or not re.fullmatch(r"[a-f0-9]{64}", catalog.get("source_sha256", ""))):
        raise ValueError("Invalid pricing catalog provenance/schema")
    _timestamp(catalog["fetched_at"])
    if not isinstance(catalog.get("models"), dict) or not catalog["models"]:
        raise ValueError("Missing pricing models")
    for model, tiers in catalog["models"].items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", model):
            raise ValueError("Invalid model ID")
        if set(tiers) not in ({"all"}, {"short", "long"}):
            raise ValueError("Invalid context tiers")
        for rates in tiers.values():
            if set(rates) != set(CATEGORIES):
                raise ValueError("Invalid rate categories")
            for rate in rates.values():
                if rate is not None and (not isinstance(rate, str)
                        or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", rate)):
                    raise ValueError("Invalid rate value")
        if not any(t.get("input") is not None and t.get("output") is not None for t in tiers.values()):
            raise ValueError("Model has no usable input/output rates")
    return catalog


def _read_catalog(path):
    try:
        return _validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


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
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "dev-team-pricing/1"})
    with urllib.request.build_opener(_OfficialRedirect()).open(request, timeout=5) as response:
        if response.geturl() != SOURCE_URL:
            raise ValueError("Unexpected pricing source URL")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Pricing document exceeds 2 MiB")
    return raw.decode("utf-8")


def refresh_catalog(cache_dir, now):
    """Attempt at most once per UTC day, retaining a validated offline fallback.

    The attempt marker is exclusive, so simultaneous processes do not duplicate
    a refresh. Failed requests consume the day's attempt too.
    """
    timestamp = _timestamp(now)
    directory = Path(cache_dir)
    cached_path = directory / "model-pricing.json"
    catalog = _read_catalog(cached_path) or _read_catalog(BUNDLED_PATH)
    error = None
    try:
        directory.mkdir(parents=True, exist_ok=True)
        marker = directory / ("pricing-attempt-" + timestamp[:10] + ".json")
        try:
            with marker.open("x", encoding="utf-8") as target:
                json.dump({"attempted_at": timestamp}, target)
            attempt = True
        except FileExistsError:
            attempt = False
        if attempt:
            try:
                fresh = parse_standard(_download(), timestamp)
                _atomic_json(cached_path, fresh)
                catalog = fresh
                _atomic_json(marker, {"attempted_at": timestamp})
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                _atomic_json(marker, {"attempted_at": timestamp, "refresh_error": error})
        else:
            try:
                prior = json.loads(marker.read_text(encoding="utf-8"))
                error = prior.get("refresh_error")
                if not error and (not catalog or catalog["fetched_at"][:10] != timestamp[:10]):
                    error = "Daily refresh attempt has not produced a validated snapshot"
            except (OSError, ValueError, AttributeError):
                error = "Daily refresh attempt metadata is unavailable"
    except OSError as exc:
        error = f"{type(exc).__name__}: {exc}"
    quote = {"catalog": catalog, "source_url": SOURCE_URL,
             "fetched_at": catalog["fetched_at"] if catalog else None,
             "source_sha256": catalog["source_sha256"] if catalog else None,
             "stale": bool(error or not catalog or catalog["fetched_at"][:10] != timestamp[:10])}
    if error:
        quote["refresh_error"] = error
    return quote


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _sum(values):
    values = list(values)
    with localcontext() as ctx:
        ctx.prec = max([len(str(value)) for value in values] + [28]) + len(str(len(values))) + 20
        return sum(values, Decimal(0))


def _amount(tokens, rate):
    with localcontext() as ctx:
        ctx.prec = len(str(tokens)) + len(rate) + 20
        return Decimal(tokens) * Decimal(rate) / Decimal(1000000)


def estimate_response(row, catalog):
    """Price defensible categories independently; invalid input cannot price output away."""
    usage = row.get("usage") or {}
    metadata = row.get("pricing_metadata") or {}
    response_id = row.get("response_id")
    if not isinstance(response_id, str) or not response_id.strip():
        return {"worker_id": row.get("worker_id"), "response_id": response_id,
                "model": metadata.get("model"), "context": None, "status": "unavailable",
                "priced_subtotal_usd": None,
                "reasons": ["Source has no attributable response identity; pricing remains unresolved"],
                "categories": {}, "coverage": {"observed_responses": 0, "priced_responses": 0,
                    "priced_categories": 0, "total_categories": 0, "unresolved_sources": 1}}
    reasons = list(metadata.get("conflicts") or [])
    conflict_fields = set(metadata.get("conflict_fields") or [])
    classified_fields = {"model", "input_tokens", "output_tokens", "cached_input_tokens", "cache_write_tokens",
                         "ttl_30m_tokens", "ttl_12h_tokens"}
    unclassified_conflict = bool((reasons and not conflict_fields) or conflict_fields - classified_fields)
    if conflict_fields:
        reasons.append("Pricing metadata conflict fields: " + ", ".join(sorted(conflict_fields)))
    model = metadata.get("model")
    model_rates = ((catalog or {}).get("models", {}).get(model)
                   if "model" not in conflict_fields and not unclassified_conflict else None)
    if not model_rates:
        reasons.append("Actual response model has no exact Standard price")
    def observed(name, fallback):
        return _count(metadata[name] if name in metadata else usage.get(fallback))
    total = observed("input_tokens", "input_tokens")
    if "input_tokens" in conflict_fields or unclassified_conflict:
        total = None
    cached = observed("cached_input_tokens", "cached_input_tokens")
    writes = observed("cache_write_tokens", "cache_write_input_tokens")
    w30, w12 = _count(metadata.get("ttl_30m_tokens")), _count(metadata.get("ttl_12h_tokens"))
    invalid = False
    if writes == 0:
        if w30 not in (None, 0) or w12 not in (None, 0):
            invalid = True
            reasons.append("Cache-write total disagrees with TTL token counts")
        else:
            w30 = w12 = 0
    if writes is not None and w30 is not None and w12 is not None and writes != w30 + w12:
        invalid = True
        reasons.append("Cache-write total disagrees with TTL token counts")
    if writes is not None and sum(value or 0 for value in (w30, w12)) > writes:
        invalid = True
        reasons.append("Known TTL token counts exceed the cache-write total")
    known_writes = writes if writes is not None else (w30 + w12 if w30 is not None and w12 is not None else None)
    if total is not None and (sum(value or 0 for value in (cached, w30, w12)) > total
                              or (cached or 0) + (known_writes or 0) > total):
        invalid = True
        reasons.append("Cached reads and writes overlap or exceed response input")
    if unclassified_conflict or conflict_fields - {"output_tokens"}:
        invalid = True
    ordinary = total - cached - known_writes if None not in (total, cached, known_writes) and not invalid else None
    counts = dict(zip(CATEGORIES, (ordinary, cached, w30, w12, _count(usage.get("output_tokens")))))
    if "output_tokens" in conflict_fields:
        counts["output"] = None
    if invalid:
        for name in CATEGORIES[:-1]:
            counts[name] = None
    if model_rates and "all" in model_rates:
        rates = model_rates["all"]
        context = "all"
    elif model_rates and total is not None:
        context = "short" if total <= 272000 else "long"
        rates = model_rates[context]
    elif model_rates:
        # A missing context can still leave identical category rates defensible.
        context = None
        rates = {key: model_rates["short"][key] if model_rates["short"][key] == model_rates["long"][key]
                 else None for key in CATEGORIES}
        reasons.append("Response input context is unavailable")
    else:
        context, rates = None, {}
    categories, amounts = {}, []
    for category in CATEGORIES:
        count, rate = counts[category], rates.get(category)
        value = None
        if count is not None and model_rates and (rate is not None or count == 0):
            value = _amount(count, rate) if rate is not None else Decimal(0)
            amounts.append(value)
        else:
            reasons.append(f"Unresolved {category} tokens or Standard rate")
        categories[category] = {"tokens": count, "rate_per_million": rate,
                                "usd": format(value, "f") if value is not None else None}
    status = "complete" if len(amounts) == len(CATEGORIES) else "partial" if amounts else "unavailable"
    return {"worker_id": row.get("worker_id"), "response_id": row.get("response_id"),
            "model": model, "context": context, "status": status,
            "priced_subtotal_usd": format(_sum(amounts), "f") if amounts else None,
            "reasons": list(dict.fromkeys(reasons)), "categories": categories,
            "coverage": {"observed_responses": 1, "priced_responses": int(bool(amounts)),
                         "priced_categories": len(amounts), "total_categories": len(CATEGORIES),
                         "unresolved_sources": 0}}


def _coverage_status(coverage):
    return coverage.get("status", "unavailable") if isinstance(coverage, dict) else "unavailable"


def _aggregate(estimates, usage_status):
    values = [Decimal(item["priced_subtotal_usd"]) for item in estimates if item["priced_subtotal_usd"] is not None]
    reasons = list(dict.fromkeys(reason for item in estimates for reason in item["reasons"]))
    complete = bool(estimates) and all(item["status"] == "complete" for item in estimates)
    if usage_status == "pending":
        status = "pending"
        reasons.append("Actual usage is still pending")
    elif usage_status == "complete" and complete:
        status = "complete"
    else:
        status = "partial" if values else "unavailable"
        if usage_status != "complete":
            reasons.append("Actual usage coverage is incomplete")
    if not estimates:
        reasons.append("No attributable response pricing metadata is available")
    return {"status": status, "priced_subtotal_usd": format(_sum(values), "f") if values else None,
            "reasons": list(dict.fromkeys(reasons)),
            "coverage": {key: sum(item["coverage"][key] for item in estimates)
                         for key in ("observed_responses", "priced_responses", "priced_categories", "total_categories",
                                     "unresolved_sources")}}


def estimate_run(rows, usage_coverage, quote):
    """Join rows by stable worker identity, including expected workers without rows."""
    usage_coverage = usage_coverage or {}
    quote = quote or {}
    catalog = quote.get("catalog")
    groups, contributors = {}, {}
    for contributor in usage_coverage.get("contributors", []):
        if isinstance(contributor, dict) and contributor.get("worker_id") is not None:
            contributors.setdefault(contributor["worker_id"], []).append(contributor)
            groups.setdefault(contributor["worker_id"], [])
    for row in rows:
        groups.setdefault(row.get("worker_id"), []).append(estimate_response(row, catalog))
    workers = []
    for worker_id, estimates in groups.items():
        if worker_id in contributors:
            statuses = {_coverage_status(item) for item in contributors[worker_id]}
            worker_status = ("complete" if statuses == {"complete"} else "pending" if "pending" in statuses
                             else "unavailable" if statuses == {"unavailable"} else "partial")
        else:
            worker_status = _coverage_status(usage_coverage)
        workers.append(dict(worker_id=worker_id, **_aggregate(estimates, worker_status)))
    result = _aggregate([item for group in groups.values() for item in group], _coverage_status(usage_coverage))
    if any(worker["status"] != "complete" for worker in workers) and result["status"] == "complete":
        result["status"] = "partial"
        result["reasons"].append("Some contributing workers have incomplete pricing coverage")
    result.update(currency="USD", basis="standard-api-equivalent", workers=workers,
                  quote={key: value for key, value in quote.items() if key != "catalog"})
    return result
