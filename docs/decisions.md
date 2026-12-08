# Current project decisions

## L2 — Verify updates with already-running services

Current process lesson from `tasks/006-linux-timing-upgrade/task.md`. Exercise updated launchers against already-running registered services, including retained state and mixed backend/assets versions. A successful fresh-server or manual-restart test does not establish the live upgrade path. Verify loaded implementation identity and ownership cleanup across replacement. The prior rollout instructions required manual restart, so the observed compatibility report does not by itself establish a violated acceptance criterion or an accuracy handback.

## D5 — Loaded backend compatibility on viewer reuse

Current. Source is the Linux missing-timing-fields report and reproduced pre-timing backend reuse in `tasks/006-linux-timing-upgrade/task.md`. Reuse requires the same loaded backend revision as the launcher, in addition to service, project and instance identity. Capture the revision at load/server creation, so new files on disk cannot make an old process appear updated. Replace the registration with a compatible server on a new default port, preserve the activity store, and leave the old process running. Open the newly printed URL. Health readiness must not query state while the launch transaction holds SQLite's write lock.

## D4 — Feature and individual worker timing

Current. Source is the customer's December 8, 2026 timing request and explicit choices to show both totals and individual agents, recorded in `tasks/005-workplace-timing/task.md`. Elapsed time measures a run's creation through first completion, including waiting. Individual agent time accumulates accepted reported-active intervals across that worker's assignments, capped by the next event, 120-second lease, closure and snapshot time. Combined agent time sums workers, including parallel contributions. Preserve completed totals and run isolation. Missing historical evidence is unavailable; a disconnected viewer freezes last-confirmed displayed totals while server accounting still follows reports. These measurements do not establish internal reasoning time, CPU use or cost.

## D3 — Documentation at feature completion

Current. Source is the customer's December 8, 2026 documentation-role request and DOC-01 through DOC-05 in `tasks/004-documentation-role/task.md`. The Documentation Specialist owns assigned changelog and documentation updates after reviewing the actual finished changes. Maintain affected README files and guides, explain applicable introduced/changed/removed behavior and user impact, and follow existing changelog conventions or use an `Unreleased` section. Documentation review is a completion gate and is refreshed after relevant implementation corrections. Release and verification claims require evidence. The portable team and office now include this eighth role.

## D1 — Explicit reported activity

Current. Source is the live-workplace customer request and READY brief in `tasks/002-live-workplace/task.md`, WP-01 through WP-08. The office displays real reported work. Inactive workers always have dark monitors, no speech bubbles, and sleeping indicators. This supersedes the earlier concept's idle speech bubbles.

## D2 — Local lifecycle and freshness

Current. Architecture implementation choice supporting D1. Store events per project in `.dev-team/workplace.sqlite3`, separate task runs and assignment identities, and bind the read-only viewer to loopback. Use approximately one-second polling and 120-second activity leases refreshed only by real observations. Expired and disconnected evidence has inactive appearance and an explicit reason. It does not imply successful completion. Bundle everything in the existing Python 3.11+ installation.

## L1 — Verify composed lifecycle contracts

Current process lesson from the two accuracy handbacks in `tasks/002-live-workplace/task.md`, verified by QA and Process Reviewer. Exercise accepted real worker identifiers together with generated placeholders and check fresh assignments that change a worker's role. Verify those transitions through the API and actual viewer. Inspect the requested visual states directly. Preserve their automated regressions. The original green backend suite missed identifier composition and stale visible role text.
