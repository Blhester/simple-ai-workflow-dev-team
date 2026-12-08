# Feature and worker timing

## Later compatibility report

After QA, the customer reported missing timing fields on Linux. One grouped report is investigated in `../006-linux-timing-upgrade/task.md`; old-backend reuse is locally reproducible. This task's original upgrade instructions required manual server restart, so automatic compatible replacement is an upgrade improvement rather than a retrospectively confirmed acceptance defect. Exact Linux steps and literal `undefined` rendering remain unresolved. Historical first-delivery acceptance remains 1/1; report count is one, without an established additional accuracy handback or performance trend.

## Brief and acceptance

Customer request on December 8, 2026: show total feature work time on the worker dashboard after completion. Customer selected both elapsed time and combined agent time, then requested each individual agent's work time. Customer Rep returned READY with no material questions.

- TIME-01: Clearly labeled Elapsed time and Combined agent time with readable durations, retained on completed runs.
- TIME-02: Elapsed time is creation through first completion, including waiting and idle periods; it stops at completion.
- TIME-03: Combined agent time sums individual workers' reported active intervals; parallel contributions can exceed elapsed time.
- TIME-04: Each individual worker displays accumulated active time across assignments in this run, separately from other workers sharing its role.
- TIME-05: Respect 120-second activity leases. Exclude waiting, finished/failed periods, expired gaps and time after run closure. Superseding assignments do not overlap for one worker; later reports resume from their recorded times.
- TIME-06: Completed totals remain fixed across polling, refresh and viewer restart. Duplicate events/completion cannot increase totals. Runs stay separate.
- TIME-07: Preserve truthful active/idle display. Unassigned stations do not fabricate work. Explain reported activity is distinct from internal reasoning, CPU use or billing. Identify insufficient historical timing evidence.

Normal example: 10 minutes elapsed, A active 3 minutes, B active 4 minutes with 2 minutes overlapping => combined 7 minutes, A 3 minutes, B 4 minutes. Boundaries: two concurrent 5-minute workers => 10 combined within 5 elapsed; an unrefreshed report caps at 120 seconds; a later report excludes the expired gap; waiting pauses worker time while feature elapsed continues; a completed run with no workers has zero agent time.

## Checkpoint

Intake READY and domain review CONSISTENT. Reconstruct work from accepted events across all assignments; each start/progress interval ends at the earliest next event for that worker, lease expiry, run closure or snapshot. Current assignment `updated` alone is insufficient because closure overwrites it. Viewer disconnection freezes displayed last-confirmed totals; it does not invent a server idle event. Missing historical start/event evidence is unavailable, not inferred work.

The preceding documentation-role feature completed DOCUMENTED/PASS/ALIGNED/VERIFIED and was committed separately as `e8163a0`. Architecture complete. Backend Implementer owns only workplace Python and its tests. Frontend Implementer owns only viewer HTML/CSS/JS and Node tests. Documentation Specialist will own README, changelog and workplace reference after implementation QA. Coordinator owns this task and durable decisions.

API contract: selected run gains `created_at`, `finished_at`, `elapsed_seconds`, `agent_work_seconds`; workers gain `work_seconds`. Nonnegative seconds retain precision until display. Detectably incomplete work history produces null rather than fake zero. `runs[]` remains stable picker metadata. Read all history in one consistent transaction. UI uses authoritative polled counters, clears stale run selection, freezes last-confirmed counters offline and remains compatible with schema-1 servers missing timing fields.

Run `workplace-timing`, viewer session 83055 at `http://127.0.0.1:53134/?run=workplace-timing`; native opening returned queued. The server will need a restart for updated timing code.

## Verification checkpoint

Both implementation assignments completed. Backend: 33 workplace and 16 installer tests passing, including ten deterministic timing regressions. Frontend: 40 Node UI/pilot tests passing. Both report clean diff whitespace.

Independent implementation QA passed all TIME-01 through TIME-07 implementation checks, independently running 49 Python and 40 Node tests. Its separate ignored harness `.dev-team/timing-qa.py` exercised a hand-calculated multi-assignment/overlap/expiry/wait/failed timeline through actual HTTP: 760 seconds elapsed, 860 combined, A=460/B=280/C=120. Repeated completion and a fresh CLI preserved totals. Deleting required history made only affected worker/combined totals null while retaining known totals. Fractional 2.75 worker seconds / 10.5 elapsed seconds and run isolation passed. No implementation defects were found.

Verified backend SHA256 `82711dee9f8d3a02d6248d00fcf236972bd091de83e6e96454769118bcb3c7f8`; viewer JS `14b191ea93986bd909fe52ae0e31ea4cade1b376c80910db5c3b8329c3ba2d0f`.

Documentation Specialist returned DOCUMENTED after updating only README, changelog and workplace reference. It inspected actual source/tests/current decisions, checked links/whitespace, preserved all prior changelog content, checked state help and live API field/precision/picker semantics. It attributed supplied QA/browser evidence and did not claim to execute those checks itself.

Personal installation completed: eight roles, six updated files, backup `C:/Users/benja/.codex/dev-team/backups/20261208T164320Z-8b619844`. Immediate reinstall changed zero files. All 16 managed source files match installed bytes. The current source viewer runs the same verified backend/assets; temporary simulated viewer processes have been stopped.

Final combined QA returned PASS for TIME-01 through TIME-07. It independently checked all 16 installed files, source hashes, documentation accuracy/links/preserved changelog content, and inspected the actual browser screenshot. The earlier 49 Python and 40 Node tests remain current against unchanged implementation; no unnecessary repeat was claimed.

Customer Rep returned ALIGNED on all seven criteria; Process Reviewer returned VERIFIED after independently inspecting calculation/display code, documentation, screenshot, installed bytes and hashes. Completed gates: DOCUMENTED, final QA PASS, ALIGNED, VERIFIED. No corrective role rewrite was needed. Observed metrics: 1/1 first-delivery acceptance, zero accuracy handbacks and zero observed post-QA customer defects; no performance trend is established.

Closed the real run after the delivery gates passed. Actual API confirmed finished status, 835.1559898853302 elapsed seconds and 674.5937206745148 combined reported agent seconds, exactly equal to the worker sum. Firefox displayed 13m 55s elapsed and 11m 14s combined; all desks were idle and all bubbles hidden and empty. Individual worker totals remain available at their desks in the completed run. The source-control publication follows these completed delivery checks.

Restarted the verified owned root viewer processes to load frozen timing code. Current real viewer is session 85422 at `http://127.0.0.1:65172/?run=workplace-timing`; native opening returned queued.

Coordinator browser check used a separate explicitly simulated project `.dev-team/timing-browser-fixture`, with persisted timeline: run 1000–1600, worker A active 1000–1180 and B active 1060–1300 with renewals. Actual API and Firefox showed 600 elapsed seconds, 420 combined, A 180 and B 240; two same-role workers had separate desks. UI formatted 10m 0s / 7m 0s / 3m 0s / 4m 0s. Unused desks showed zero and all inactive bubbles were hidden and empty. Refresh retained totals. Killing the owned fixture server froze the last-confirmed values and showed the disconnected note. A new server process on a different port restored the same completed values from SQLite.

Firefox layout checks at 320px and 1000px had matching viewport/document scroll widths with readable counters. Screenshot inspected and retained locally at `.dev-team/workplace-timing-verified.png`. Synthetic events exist only in the labeled isolated fixture; the real task contains actual role reports.
