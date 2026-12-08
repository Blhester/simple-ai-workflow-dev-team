# Live dev-team workplace

## Brief and readiness

Build the approved simple 2D office into the portable team. Customer Rep returned READY and Domain Specialist returned CONSISTENT. Actual activity means explicit reports of work the agents are performing. The viewer must never substitute the mock's demonstration activity.

## Acceptance criteria

- WP-01. Show all seven named roles as office workers, including inactive roles. Distinct simultaneous workers sharing a role retain distinct desks.
- WP-02. Display the current actual reported activity in a working worker's speech bubble.
- WP-03. Every inactive worker has an off monitor, no visible bubble, no typing, and a Zz sleeping indicator.
- WP-04. Real starts, progress, and completion update automatically without refreshing the page.
- WP-05. Stopped or missing reports expire. Polling and animation never manufacture activity or refresh event timestamps.
- WP-06. Display actual reporting timestamps and distinguish expired/disconnected evidence from confirmed task completion.
- WP-07. Use gentle working animation and honor reduced-motion preferences.
- WP-08. Bundle the stdlib server, browser assets, reporting commands, workflow and role instructions in the portable installation.

These criteria trace to the user's approved office concept and explicit live/inactive requirements. Root owns runtime, integration, installer, documentation and tests. The Implementer owns only the three workplace browser assets. Architecture is documented by the Architect's reviewed API contract and the decisions below.

## Plan and decisions

Use per-project SQLite WAL with task runs, unique worker and assignment IDs, transactional events, idempotent retries, and terminal-state guards. Serve read-only allowlisted routes over loopback. Poll around once per second and expire reported work after 120 seconds without an actual observation. These timing values are technical choices. Supply remaining lease duration so the browser can expire evidence independently of clock skew or a stalled request.

## Status

Complete. Independent QA returned PASS, Customer Rep returned ALIGNED, and Process Reviewer returned VERIFIED with all recovery actions resolved. Live run ID is `live-workplace-implementation`. Initial source tree was clean at commit `753a3ef`. No customer questions or required verification actions remain.

## Accuracy handbacks and review

Handback 1 returned the browser asset stage for a clearly dark powered-off monitor and rejection of a missing selected-run response. Implementer corrected both in assignment frontend-2. Root browser verification confirmed sleeping workers have dark monitors, no bubbles, no typing, and Zz while QA's actual activity remained visible.

Handback 2 came from independent QA. A real worker ID equal to an unused role's placeholder ID produced duplicate IDs in the snapshot, causing client validation to disconnect. QA also found cached visible role labels when the same worker began an assignment under a different role. The existing 26 tests passed, so these needed targeted regressions. Process Reviewer returned ACTIONS REQUIRED and reopened implementation/integration with owners and observable recovery conditions.

Root preserved arbitrary real IDs and allocated placeholder IDs against every real and generated ID, including occupied prefixes. The new namespace regression and independent 15-worker stress case passed. Implementer assignment frontend-3 updated visible role text per snapshot while preserving the desk node. QA's previously failing role-change harness passed afterward. Root reproduced the original role-label failure in Firefox before correction and verified the fix through CLI, persisted state, HTTP, and browser polling afterward.

## Current verification evidence

Independent QA returned PASS for WP-01 through WP-08 on the current product files. The Python suite has 27 passing tests, plus four equipment pilot tests and 19 persistent Node UI contract tests. QA independently exercised 24 installed CLI cases and HTTP routes in a temporary home, including expected rejections, project isolation, unchanged timestamps, and read-only HTTP behavior. Process Reviewer independently ran the UI tests and backend tests, checked source and installed byte hashes, and verified the recovery actions.

- WP-01/02/04. Actual delegated Implementer and QA reports appeared in the main live viewer. A separate browser fixture used real CLI calls for two simultaneous Implementers, including a reserved-looking real ID, and rendered eight connected desks. Progress updated the bubble without refresh. A new assignment changed the same worker's visible role to Architect correctly. HTML-like activity remained literal text.
- WP-03. Firefox computed styles verified inactive bubbles are hidden and empty, monitors are dark, hands have no animation, and Zz is visible. Real CLI idle and waiting transitions returned workers to this appearance. Corrected screenshot is the local ignored artifact `.dev-team/workplace-verified-desktop.png`.
- WP-05/06. Backend tests cover the exact 120-second boundary and unchanged timestamps during polling. A separate browser fixture shortened a test lease to four seconds and stalled the next response: local expiry slept the worker, cleared its bubble, and preserved the original report timestamp. Production lease remains 120 seconds. Browser offline forced all desks asleep and identified disconnection; reconnect recovered automatically.
- WP-07. Actual Firefox emulation showed `office-type` normally and no hand animation with reduced motion. Widths 320 and 1000 had no horizontal overflow.
- WP-08. Source validation, isolated installation, installed CLI/assets serving, and cache exclusion passed. The personal installation was updated with the portable installer, and immediate reinstallation changed zero files.

These browser fixtures are verification evidence, distinct from actual agent reports in the main run. Runtime records and screenshots stay local and ignored. Windows execution is verified. Other operating systems use the portable stdlib implementation but were not executed in this environment.

## Final alignment, process and measurements

Customer Rep compared the exact user request against all eight criteria, inspected the current assets and corrected screenshot, and returned ALIGNED. Process Reviewer verified collision-free placeholders, refreshed visible roles, correct inactive appearance, current installed bytes, and the recorded QA evidence, returning VERIFIED. No reusable instruction rewrite was indicated by the incidents; independent QA had found the missing boundaries as required.

Evaluation Engineer measured task first-attempt acceptance at 0/1 because the first evaluated feature candidate failed QA. Final acceptance is complete after two grouped accuracy handbacks. Zero user-discovered defects have been observed after the current QA PASS across this one task, with no meaningful exposure period or historical comparison. No baseline/candidate role-instruction benchmark ran, so no role-performance improvement claim is supported. Lesson L1 in `docs/decisions.md` records the API/UI integration boundaries that needed extra coverage.
