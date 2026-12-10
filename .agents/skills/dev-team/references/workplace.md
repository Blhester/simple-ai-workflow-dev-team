# Live workplace

Use `scripts/workplace.py` relative to the loaded dev-team skill. It needs Python 3.11+ and its bundled assets. Keep all commands bound to the actual application project directory. The SQLite database is stored at `<project>/.dev-team/workplace.sqlite3`. Keep `.dev-team/` out of version control using the project's normal local-ignore mechanism.

## Start a task and viewer

The coordinator creates one run at task intake and records its returned `run_id` in the task record. For example, from the application project use the actual installed script path in place of `WORKPLACE_SCRIPT`.

```sh
python WORKPLACE_SCRIPT --project . run-start --title "Add equipment slot validation"
python WORKPLACE_SCRIPT --project . serve --run RUN_ID
```

`run-start` attempts to bind the executing coordinator's actual Codex turn for token tracking. Add `--no-usage-bind` if that turn spans tasks. A whole thread/turn has a single task owner; uncertain usage remains unknown. See [token usage and dollar estimates](token-usage.md) for registration and reconciliation.

Opening is automatic when the user invokes `$dev-team`, unless they explicitly opt out. In the Codex app, discover the available `open_in_codex` tool and call it with `target: {type: "browser", url: PRINTED_URL}` and `placement: "right"` after launching the server. Treat a queued result as success because the app opens it when the chat is shown. If panel opening fails or the tool is unavailable, rerun the same serve command with `--open` for the browser fallback. In a known terminal session, use `serve --run RUN_ID --open` directly.

Keep a newly started server command in a background command session managed by the client. It prints a run-specific loopback URL. A healthy existing viewer for the same project and loaded backend revision is reused and the launcher exits immediately. Launchers are serialized through the project store. Stale or incompatible registrations are replaced after a health check, and a new server is published only after readiness succeeds. Run-specific URLs ensure opening a new task shows that task, rather than a previously pinned run. Browser window/tab reuse follows the default browser's handling of the URL. An existing viewer also retains its run picker for switching tasks.

Show the printed URL as a fallback and record the server session when one is created. Python does not control app panels; the coordinator uses the app tool for that part. Development can continue if reporting, opening, or the viewer is unavailable; disclose the opening failure and use normal chat updates. A false return from the OS browser opener is reported on stderr.

## Report actual work

For each dispatch the coordinator supplies the script path, project, run ID, worker ID, and a new assignment ID. Use an agent handle as worker ID, or another stable identifier unique to that agent within the run. Give concurrent agents distinct worker IDs even when their role is the same. Reuse a worker ID for a later assignment only with a new assignment ID. Resume after waiting with a new assignment as well.

The role reports its own start when it actually begins, meaningful progress during its work, and idle before returning, waiting for customer input, or stopping after a failure.

An accepted actual worker `start` attempts to bind its executing session. When the coordinator relays a start for another worker, use `start --no-usage-bind`, then bind only independently verified subject identities with `usage-bind`. The report's `--worker` names the subject, not the caller's usage identity. Progress and idle never bind the caller. An opt-out preserves prior verified bindings and exposes the unverified contribution as unknown.

```sh
python WORKPLACE_SCRIPT --project . start --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --role dev-team-implementer --message "Implementing case-insensitive slot checks"
python WORKPLACE_SCRIPT --project . progress --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --message "Running the duplicate-name regression checks"
python WORKPLACE_SCRIPT --project . idle --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --reason finished
```

Use `--reason waiting` or `--reason failed` when appropriate. These metadata writes are permitted during otherwise read-only role assignments. Keep summaries short, truthful, and suitable for the user. Report current observable activity around once per minute during extended work, or at actual work boundaries. A renewed report can say that a specific command is still running when that was actually observed. Never run a synthetic keepalive merely to keep a worker animated. The coordinator can report idle after observing a role return, interruption, or failure, and can relay observed progress if the agent cannot run commands itself. Supply all the same identities. Polling or an agent being allocated is insufficient evidence to report work.

An active report expires after 120 seconds without a fresh actual observation. Expiry means no current reported activity, not verified completion. Each accepted event has a timestamp; view requests never refresh it. The browser polls about once per second and independently expires cached leases. On connection loss it sleeps the workers and identifies the connection problem outside their bubbles.

Use `--event-id` with the same value and content when retrying a specific event. Identical retries do not renew leases. Conflicting event reuse is rejected. Repeating a start for an already-known assignment cannot restart it. Late progress or completion from an old assignment cannot change a newer assignment. Progress after idle requires a new assignment. Finished runs reject new work.

When the task finishes or stops, the coordinator closes the run so all remaining workers sleep.

```sh
python WORKPLACE_SCRIPT --project . run-end --run RUN_ID
```

For troubleshooting, print the exact selected run's state.

```sh
python WORKPLACE_SCRIPT --project . state --run RUN_ID
```

## Meaning of the display

Only a currently working worker with a valid activity lease has a lit computer, typing movement, and a speech bubble. Unused, finished, waiting, failed, expired, and disconnected workers have dark computers, no bubbles, and Zz. Their small status labels distinguish those reasons. Worker timestamps describe their reports, not page refreshes. Eight role stations remain visible, including the Documentation Specialist, and simultaneous workers sharing a role get separate desks. This is explicit reported activity, not inspection of internal reasoning or CPU usage. Role instructions and coordinator lifecycle cleanup provide the integration.

## Feature and individual agent timing

The selected run displays **Elapsed time** and **Combined agent time** above the office. Each worker's desk displays **Agent time**. Use the run picker, or open a run-specific URL, to review a completed feature. No additional reporting commands or timing options are required.

- **Elapsed time** starts at run creation and ends at its first `run-end`, including waiting and idle periods. It continues to the current server snapshot while the run is open. Repeating `run-end` does not change its finish time.
- **Agent time** accumulates accepted reported-active intervals across every assignment for that worker in the selected run. Each accepted start or progress report contributes until the earliest of the next accepted event for that worker, its 120-second lease expiry, run closure or snapshot time. A superseding assignment ends the prior interval; one worker is not counted twice. Waiting, finished/failed periods and gaps after expiry are excluded. A later progress report begins counting again from its own recorded time, without filling the expired gap. Resuming after idle requires a new assignment as described above.
- **Combined agent time** sums the individual worker totals. Parallel workers count separately, including workers sharing a role, so this total can exceed elapsed time. Unassigned role stations contribute zero; a run with no workers has zero combined agent time. Worker IDs identify the totals across assignments, so supply distinct IDs for distinct agents.

For example, a run lasting 10 minutes with worker A active for 3 minutes and worker B active for 4 minutes shows 10 minutes elapsed, 7 minutes combined, A at 3 minutes and B at 4 minutes. Overlapping work does not reduce the combined total. These counters measure reported activity, not internal reasoning, CPU usage or billing.

Timing is derived from accepted events retained in the project's SQLite store. Finished totals stop at closure and remain fixed across polling, page reloads, server restarts and switching runs, provided that store is retained. Duplicate reports and repeated starts for an existing assignment do not add intervals or renew leases; repeated closure does not extend the run. Reports rejected as superseded do not add time. Each run's history and totals remain separate.

The viewer displays authoritative server values polled around once per second. It does not extrapolate counters between responses. Durations use hours, minutes and seconds as needed, with fractional seconds floored only for display; individually displayed rounded values may therefore differ from the displayed combined sum. On disconnection, last-confirmed counters freeze with a disconnected note while monitors and bubbles become inactive. This changes presentation, not the server's report history: server accounting continues to follow accepted reports and leases. Selecting another run clears the previous totals while the new run loads.

Detectably incomplete or inconsistent reporting history, such as a missing start, required idle or latest report, yields `Unavailable` for that worker and the combined total. Other workers' known values and elapsed time remain available. An unused station's `0s` is distinct from missing evidence. Retained complete histories from before this feature can be used; missing historical work is not inferred from assignment rows alone.

After updating the installed skill, launch its updated helper and open the printed URL to load timing support. It automatically replaces an incompatible registered backend; see the upgrade procedure below. The frontend still accepts a schema-1 server that omits timing fields: activity continues, but missing counters display `Unavailable` with a restart notice. Updating or replacing a server cannot recover missing reporting history.

## Task consumption

The selected task shows **estimated credits at Standard Codex rates** as its primary consumption measure. This is a rate-card comparison, not a confirmed account debit, balance change or subscription charge. A contributor breakdown lists every usage-ledger identity, including the coordinator and identities without an activity desk. Desk estimates repeat their contributor row for convenience and are not additional amounts. The displayed task total and displayed contributor rows reconcile at six decimal places; any final display-rounding adjustment is shown explicitly. Credit and secondary USD totals reconcile independently. Unknown contributors remain unresolved and make the coverage partial or unavailable rather than contributing zero.

Credits use each response's exact observed model and the official [Codex Standard credit rate card](https://learn.chatgpt.com/docs/pricing.md). The recorded input count `I` includes cached input `C`; for output `O`, the estimate is `((I-C)*Ri + C*Rc + O*Ro) / 1,000,000`, using that response model's Standard uncached-input, cached-input and output rates. Reasoning tokens are included in output. There is no separate cache-write charge or long-context uplift for this credit calculation. Missing model, rates or category evidence remains unpriced. Each run pins its validated full credit quote with source URL, fetch time, SHA256 and pin time; later refreshes do not reprice the run. Stale validated fallback rates are identified.

The workplace retains **Standard API-equivalent USD estimates** as a separate secondary comparison. They use the existing API pricing categories and rate snapshot, are not converted from credits and do not represent account charges. USD has its own contributor coverage and rounding reconciliation.

Token details remain available, including observed total, input, output and cached input. Cached input is already included in input; reasoning is included in output. Final records can arrive after worker idle or `run-end`, so `usage-sync --run RUN_ID` may be needed again. API reads do not collect usage. Last-confirmed estimates remain labeled stale on disconnect or invalid updates.

Each activity desk's execution line identifies observed response models and selected reasoning effort when owned turn metadata is available. Values read from a role definition are labeled configured and are only a fallback for display; they do not establish what historical work used and do not price a response. Multiple observed values are shown as mixed, and missing or incomplete evidence remains unknown. Coordinator and ledger-only contributors are included in financial rows even though they do not correspond to an activity desk.

The [token usage procedure](token-usage.md) covers record collection, attribution, both pricing formulas and provenance, pinned quotes, `usage-checkpoint` and `usage --review-packet`. Send the packet together with verified results, blockers and grouped handbacks to the Evaluation Engineer and Process Reviewer. Positive attributable growth with documented no-progress evidence signals review; the runtime does not contact reviewers, stop work or revise roles automatically.

### State output

The existing `state --run RUN_ID` command and `/api/state?run=RUN_ID` response include these additive fields for the selected run:

| Location | Fields | Meaning |
| --- | --- | --- |
| `run` | `created_at`, `finished_at` | ISO timestamps; `finished_at` is null while the run is open. |
| `run` | `elapsed_seconds`, `agent_work_seconds` | Elapsed and combined agent time in nonnegative seconds. Combined time is null when any worker's history is detectably incomplete. |
| Each `workers[]` entry | `work_seconds` | This worker's accumulated seconds in the run; zero for unused role stations, null for detectably incomplete history. |

Numeric counters retain fractional precision in state output. `runs[]` remains picker metadata containing IDs, titles and statuses; timing belongs to the selected `run` and its `workers`. With no run, `run` is null and feature totals are hidden. Consumers should distinguish null or absent timing from a known zero.

The same selected-run response adds top-level `token_usage`, `cost_usage` and `credit_usage` (null when there is no selected run), while retaining state schema version 1. `token_usage` contains status, nullable totals, contributors, source/model evidence, last sync, reasons and review/checkpoint evidence. `cost_usage` contains the separate `currency: "USD"`, `basis: "standard-api-equivalent"` estimate. `credit_usage` contains `unit: "credits"`, `basis: "codex-standard-credit-equivalent"`, status, nullable `priced_subtotal_credits` decimal text, coverage, individual contributor estimates, source-dated quote provenance and reconciliation rows for both units. Reconciliation shows displayed row values, the displayed total, unknown contributor counts and any rounding difference. These fields read persisted data. `usage --run RUN_ID` reads tokens; `usage --run RUN_ID --review-packet` also includes both estimate bases and compact `cost_usage.rate_evidence` and `credit_usage.rate_evidence` groups sufficient to recompute known category subtotals. Dashboard state omits those larger groups.

## Updating and diagnosing an older viewer

On Linux or macOS, pull the updated dev-team checkout and run `python3 install.py` there. For a downloaded checkout, replace it with the updated copy including hidden directories before installing. Then, from the actual application project, launch the newly installed helper. With the default personal home, the command is:

```sh
python3 "$HOME/.agents/skills/dev-team/scripts/workplace.py" --project . serve --run RUN_ID --open
```

Replace `RUN_ID` with the existing task run's ID. Omit `--run RUN_ID` when unknown and select the run in the viewer. Use the actual installed script path for a custom home. Updating the source checkout without reinstalling leaves the old helper in place, so it cannot perform the new compatibility check. On Windows, use the PowerShell helper command in the root README with the same `--run RUN_ID` option when known.

The updated launcher reuses a viewer only when `/api/health` matches its expected service, project, registered instance and loaded backend revision. `backend_revision` is the SHA256 fingerprint of the workplace helper, token module, API pricing module and catalog, credit pricing module and bundled credit catalog captured when the workplace module loads and retained by each server's health handler. Replacing files on disk does not change an already-running server's identity. The state schema version remains 1; schema version alone does not establish backend compatibility.

A registered server with a missing or different revision is replaced automatically on a new default port without terminating the old process or changing the project's activity database. Compatible same-code servers continue to be reused. No manual stop/restart is needed for automatic replacement: use the newly printed URL, or the URL opened by `--open`. Existing tabs keep their old address and are not automatically redirected. Keep a newly started server command running; you may stop the obsolete process separately. Registration ownership prevents a late exit of the old server from removing the new registration. If an explicitly requested `--port` is occupied, startup fails and preserves the prior registration; omit `--port` to let the operating system choose an available port.

A managed collector checks registration ownership and stops importing after replacement; the obsolete HTTP viewer may still answer reads. Retain `<project>/.dev-team/workplace.sqlite3` for activity, timing and pinned API and credit catalogs, and `<CODEX_HOME>/dev-team/token-usage.sqlite3` for usage history. They are separate stores. An update does not reconstruct unsupported historical usage. Start a fresh Codex chat to load revised role instructions after reinstalling.

To diagnose the URL actually open in your browser:

1. Open its `/api/health`. A missing `backend_revision` identifies a server that predates this compatibility check. Compare a present revision with a fresh updated launcher's composite backend fingerprint, rather than assuming an on-disk update changed an existing process or hashing only the helper.
2. Open `/api/state?run=RUN_ID` for an existing run. Verify `run.elapsed_seconds`, `run.agent_work_seconds` and each worker's `work_seconds` are present. Present zero values are valid; present null work values mean detectably incomplete history. Absent fields indicate that this response does not provide timing.
3. If still viewing the old address, run the updated installed helper and open its printed URL. Retain the project database to preserve activity and completed totals.

4. For consumption support, also check top-level `token_usage`, `cost_usage` and `credit_usage`. Absent fields indicate an older response. Present partial, pending or unavailable status describes evidence coverage; it is not fixed by assuming zero or by reinstalling alone. Inspect the reasons and the token procedure's source/binding checks, then run `usage-sync` using the same configured Codex home.

Local reproduction confirmed that a healthy pre-timing backend could be reused after an update and omit all three timing fields. Replacement with the updated backend was independently verified with persisted completed timings. The exact reported Linux installation and literal `undefined` rendering have not been verified; those symptoms alone do not establish the machine's cause.
