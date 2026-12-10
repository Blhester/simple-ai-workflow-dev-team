# Task credits, USD estimates and token usage

Use `scripts/workplace.py` from the loaded dev-team skill, with Python 3.11+ and the actual application project. Replace `WORKPLACE_SCRIPT` below with that installed path; use `python3` on systems where that is the Python 3.11+ command. Use the same run and worker IDs as the [workplace procedure](workplace.md).

## What the numbers mean

The workplace makes the selected task's **estimated credits at Standard Codex rates** the primary consumption figure. This is a rate-card comparison, not an account debit, balance change or subscription charge. The complete contributor breakdown includes the coordinator and ledger-only identities; worker desk amounts repeat their row for convenience and are not extra amounts. The task total and rows reconcile at six decimal places, with any display-rounding adjustment shown. A separate **Standard API-equivalent USD estimate** remains secondary and is not a conversion of credits or an actual charge. Both totals preserve independent contributor coverage.

Tokens remain available as observed total, input, output and cached input, with per-worker contributions and coverage. Total tokens are input plus output. **Cached input is reused context already included in input tokens**, not extra input. Reasoning tokens, when reported, are already included in output. Missing subsets stay unknown even when primary input/output totals are available. Tokens are observed usage; credits and dollars are separate estimates derived from that usage and their pinned rate snapshots. Neither reported-active time nor elapsed time is a token or billing measurement.

## Bind only an actual task turn

`run-start` attempts to bind the executing coordinator's turn. An accepted worker `start` attempts to bind that executing worker's turn. Discovery uses the executing process's `CODEX_THREAD_ID`, a unique matching session file and bounded turn metadata. Failure leaves usage explicitly unavailable while work continues. Agents must never invent IDs or use inherited `session_meta` as proof of a child worker's identity.

A report's `--worker` identifies its subject; the caller's session identifies whose usage can be automatically bound. For a coordinator-relayed worker start, always add `--no-usage-bind`. Progress and idle never bind their caller. When a coordinator turn spans several tasks, create its run with `--no-usage-bind` too:

```sh
python WORKPLACE_SCRIPT --project . run-start --run RUN_ID --title "Add equipment validation" --no-usage-bind
python WORKPLACE_SCRIPT --project . start --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --role dev-team-implementer --message "Observed worker beginning validation changes" --no-usage-bind
```

The worker's own actual start normally omits that option. A deliberately skipped binding records an unknown contribution while preserving any already verified bindings. Leave a mixed coordinator turn unknown rather than guessing a fraction of its usage.

To retry safe discovery from the actual worker's process:

```sh
python WORKPLACE_SCRIPT --project . usage-bind --run RUN_ID --worker WORKER_ID
```

When the coordinator has independently verified the subject's real identities and source, it may bind those explicitly:

```sh
python WORKPLACE_SCRIPT --project . usage-bind --run RUN_ID --worker WORKER_ID --thread-id THREAD_ID --turn-id TURN_ID --session SESSION_FILE --adapter auto
```

Supply all three identity/source options for an explicit binding. Omitted fields invoke discovery; they are not a way to guess the remaining IDs. The default worker is `coordinator`, so supply `--worker` for an agent. `--adapter` accepts `auto`, `structured` or `legacy`. A whole thread/turn has one project/run/worker/source owner within the Codex home. Identical binding retries are idempotent; conflicting ownership or source is rejected. A new turn needs its own binding, even if the worker ID is reused.

## Supported records and limits

- **Structured:** `token_usage_record` must match both bound `payload.thread_id` and `payload.turn_id`. Its per-response `usage` is counted once by thread and response ID. Inherited, wrong-thread and other-turn records do not change accounting or switch adapters. Replays do not add tokens; conflicting owned replay metadata leaves explicit uncertainty. Actual model metadata may be enriched from a matching owned response without counting it again. A task is never priced using an arbitrary last model.
- **Legacy:** `event_msg/token_count` cumulative `info.total_token_usage` is sampled conservatively. Registration establishes a cursor; the first subsequent usable snapshot is a baseline, not consumption. Only subsequent nonnegative differences count. Repeated snapshots add no growth, rate-limit-only messages add none, and counter resets establish a new baseline with partial coverage. Earlier turn usage cannot be reconstructed. Source replacement, truncation or malformed records retain known evidence and expose coverage limitations.
- **Auto:** prefers owned structured responses. Cumulative capture is provisional and partial; later matching structured usage replaces provisional legacy accounting after bounded reconciliation rather than being added to it. Unrelated structured records cannot trigger that replacement. Explicit `legacy` does not combine structured usage with its cumulative family.

Collection is incremental and bounded, normally 256 KiB per source per pass, shared by bindings reading that file. Large backlogs can require several passes. Partial trailing lines wait for completion; oversized or malformed lines are skipped with reasons. Unsupported clients, unreadable sources, missing identities and unavailable fields remain unknown. Supported records do not establish that unregistered activity was captured.

## Collect, read and reconcile

```sh
python WORKPLACE_SCRIPT --project . usage-sync --run RUN_ID
python WORKPLACE_SCRIPT --project . usage --run RUN_ID
python WORKPLACE_SCRIPT --project . state --run RUN_ID
```

`usage-sync` collects the project's registered sources, then returns the selected run's token summary when `--run` is supplied. It also pins a validated price quote for runs missing one. Omit `--run` to collect for the project without selecting a run summary. `usage` and `state` read persisted evidence; they do not collect source records. The managed viewer collects in a background thread approximately once per second, independently of HTTP reads and activity leases. A replaced registered viewer stops importing; its old HTTP process can remain open.

An idle worker or closed run does not prove its final Codex turn record has arrived. `run-end` attempts a collection pass, but delayed owned structured records can still settle afterward. Keep the current collector running or run `usage-sync` again before reporting final usage. A source can remain partial or unavailable after reconciliation.

| Coverage | Interpretation |
| --- | --- |
| `complete` | Supported, reconciled evidence is complete for the registered scope and available required breakdown. It does not cover unregistered work. |
| `pending` | More usage, source backlog or turn completion is expected; known counters may already be shown. |
| `partial` | A known observed subtotal exists with missing contributors, subsets or other coverage limitations. |
| `unavailable` | No defensible total is available for that scope. This is distinct from an observed zero. |

Read the attached reasons as well as status. Dollar coverage is independent of token coverage: complete token counts can still lack a model, cache-write split or published rate. The UI retains last-confirmed values and marks them stale on disconnection or invalid updates. It clears prior-run values during selection changes. Missing additive fields from older viewers display unavailable with an update notice.

## Estimate Standard Codex credits

Credit rates come from the official [ChatGPT Business, Enterprise and Edu credit rate card](https://learn.chatgpt.com/docs/pricing.md), in credits per million tokens. The exact observed model ID selects its Standard uncached-input, cached-input and output rates; another model's rates are never substituted. This is the stated Standard-rate comparison, not a confirmed account debit or balance. Codex credit pricing has no separate API cache-write charge or long-context uplift. Unknown model IDs or unavailable rates stay unresolved.

For response input `I`, cached input `C` (included within `I`), output `O`, and the exact model's published rates `Ri`, `Rc` and `Ro`:

```text
credits = ((I - C) * Ri + C * Rc + O * Ro) / 1,000,000
```

Reasoning is already included in `O`. For example, inclusive input `I=100000`, cached input `C=40000`, output `O=20000` estimates 0.41 credits for `gpt-6-luna` and 4.05 credits for `gpt-6.1-terra`. A separate `gpt-6.1-terra` example with `I=50000`, `C=20000`, and `O=10000` estimates 2.025 credits. Each result uses that model's own rate-card values. Unknown token categories or rates remain unpriced; known subtotals stay visible with coverage. The full validated catalog is pinned once per run with source URL, fetch time, source SHA256 and pin time. Later refreshes do not reprice the run. Failed refreshes can use a validated cached or bundled snapshot with explicit stale status and reason.

## Estimate secondary API-equivalent USD

The separate dollar estimate uses the exact Standard tables in [OpenAI's official API pricing document](https://developers.openai.com/api/docs/pricing.md), in USD per million tokens. Model IDs must match exactly. For models with separate context rates, response input of at most 272,000 tokens uses short-context rates; greater input uses long-context rates. Models with a single published tier use that tier. Unknown models, conflicting metadata and unavailable context-dependent rates stay unresolved. Batch, Flex and faster service tables are not substituted for Standard.

For response input `I`, cached reads `C`, 30-minute cache writes `W30`, 12-hour writes `W12`, output `O`, and corresponding published rates:

```text
USD = ((I - C - W30 - W12) * input_rate
       + C * cached_input_rate
       + W30 * write_30m_rate
       + W12 * write_12h_rate
       + O * output_rate) / 1,000,000
```

Cache writes replace ordinary-input pricing for those tokens. Reasoning is already in `O`. Write lifetime metadata comes from `input_tokens_details.cache_write_tokens_details.ttl_30m_tokens` and `ttl_12h_tokens`. A reported write total of zero establishes both lifetime counts as zero; missing write data does not. If a write total is known but its lifetime split is missing, ordinary input can still be derived while the writes remain unresolved. Independently defensible categories form a **priced subtotal**, with the unknown remainder preserved. Conflicting or overlapping input categories are not silently repaired. A missing rate is not a zero rate; known zero tokens can contribute zero without needing a nonzero rate. API amounts are unrounded decimal strings; display rounding does not change persisted evidence.

When obtaining a quote, the helper attempts an HTTPS refresh at most once per UTC day per Codex home, with a five-second request timeout and 2 MiB response bound. It validates the exact Standard table schema and source provenance. A failed refresh uses a validated cached or bundled snapshot when possible, with stale status and the failure reason. Rates from a previous UTC day are also labeled stale. An invalid catalog with no valid fallback leaves pricing unavailable.

Each API-dollar run pins its full validated catalog once, with source URL, fetched time, source SHA256 and pin time. Later refreshes do not automatically reprice that run, including completed work. A pinned quote can become stale without changing its amounts. `DEV_TEAM_PRICING_OFFLINE=1` is an explicit offline/test mode for API pricing: it suppresses refresh and marks its cached/bundled quote stale. Leave it unset for normal fresh-price acquisition. Credit pricing has its own separately validated source and pinned catalog.

## Checkpoints and reviewer handoff

At verified progress, a failed acceptance check, a handback, recovery review and completion, sync and record the actual outcome:

```sh
python WORKPLACE_SCRIPT --project . usage-sync --run RUN_ID
python WORKPLACE_SCRIPT --project . usage-checkpoint --run RUN_ID --outcome no-progress --evidence "The duplicate-name acceptance check still fails after correction; see task evidence" --handbacks 2
python WORKPLACE_SCRIPT --project . usage --run RUN_ID --review-packet
```

Use `progress`, `no-progress` or `blocked` according to reviewed evidence, and the actual nonnegative grouped accuracy-handback count. The example outcome is appropriate only when the cited check really remains failing. `usage-checkpoint` also collects before recording its snapshot. Later deltas compare previously known matching contributor counters within the same adapter; newly recovered historical sources are not automatically treated as recent growth. The first checkpoint uses known observed usage since binding baseline.

Positive attributable growth plus a documented `no-progress` checkpoint yields `review-needed`; insufficient comparable evidence yields `insufficient-evidence`. Useful planning before a passing test is not automatically no progress. Growing tokens or dollars alone proves neither waste nor an accuracy defect. There is no budget, automatic stop, automatic role rewrite or runtime contact with people.

The coordinator gives the Evaluation Engineer and Process Reviewer the packet together with the original criteria, actual outputs, verification results, blockers and handback history, then dispatches review when needed. The packet includes project/run identity, token contributions and coverage, source adapter, model evidence, checkpoints and deltas, and both `credit_usage` and `cost_usage` with task/contributor estimates, execution evidence and pinned quote provenance. Their `rate_evidence` groups model/applied rates with category token counts, priced subtotals and unknown portions so reviewers can recompute known credits and USD independently. Credit reconciliation includes all contributor identities and displayed-rounding adjustments. Ordinary dashboard state omits the larger evidence groups. Compare only comparable task scopes, models, coverage and rate bases; expose missing denominators. Keep consumption separate from acceptance defects and ask for a bounded revised approach with owners and verification conditions.

## Storage, privacy and upgrades

Project activity, timing and immutable per-run API and credit price catalogs live in `<project>/.dev-team/workplace.sqlite3`. The cross-project ownership and usage ledger is `<CODEX_HOME>/dev-team/token-usage.sqlite3`, using `~/.codex` when `CODEX_HOME` is unset. It retains project/run/worker/thread/turn and response IDs, session paths, counters, models, pricing metadata, cursors/baselines, coverage reasons and checkpoints. The refresh cache lives under the same Codex home's `dev-team/pricing/`. Raw prompts and raw session log text are not retained in these stores. Caller-supplied checkpoint evidence and activity summaries are retained, so keep them concise and relevant.

Retain both the project store and Codex-home ledger to retain their respective histories. Copying only the project database to another device does not supply that device's token ledger or session sources. Each device installs and collects from its own configured Codex home; this is not cloud billing aggregation.

Update the checkout, rerun `python3 install.py` on Linux/macOS or `python install.py` on Windows, and start a fresh Codex chat for updated role instructions. Launch the updated installed helper from the actual project and open its newly printed URL. Backend compatibility fingerprints the workplace helper, token module, API pricing module and catalog, credit pricing module and bundled credit catalog. See [viewer upgrade diagnosis](workplace.md#updating-and-diagnosing-an-older-viewer). A supported older structured ledger is enriched from matching owned records on bounded replay without recounting its responses; unavailable historical metadata stays unresolved.
