# Current project decisions

## D1 — Explicit reported activity

Current. Source is the live-workplace customer request and READY brief in `tasks/002-live-workplace/task.md`, WP-01 through WP-08. The office displays real reported work. Inactive workers always have dark monitors, no speech bubbles, and sleeping indicators. This supersedes the earlier concept's idle speech bubbles.

## D2 — Local lifecycle and freshness

Current. Architecture implementation choice supporting D1. Store events per project in `.dev-team/workplace.sqlite3`, separate task runs and assignment identities, and bind the read-only viewer to loopback. Use approximately one-second polling and 120-second activity leases refreshed only by real observations. Expired and disconnected evidence has inactive appearance and an explicit reason. It does not imply successful completion. Bundle everything in the existing Python 3.11+ installation.

## L1 — Verify composed lifecycle contracts

Current process lesson from the two accuracy handbacks in `tasks/002-live-workplace/task.md`, verified by QA and Process Reviewer. Exercise accepted real worker identifiers together with generated placeholders and check fresh assignments that change a worker's role. Verify those transitions through the API and actual viewer. Inspect the requested visual states directly. Preserve their automated regressions. The original green backend suite missed identifier composition and stale visible role text.
