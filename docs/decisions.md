# Current project decisions

## D10 — Reconciled Standard credit estimates and execution metadata

Current. Source: the dashboard request and CR-01–05 in `tasks/011-dashboard-credits/task.md`. Estimated Standard Codex credits become the primary task and agent consumption metric; D7's API-equivalent USD remains separate and secondary. Credits use each response's observed exact model and inclusive input minus cached input, cached input, and output buckets. No API cache-write fees or long-context uplift apply. These are rate-card comparisons, not confirmed account debits or balance changes. Preserve unknown portions, immutable run rate snapshots, source dates and stale warnings. Include coordinator and ledger-only contributors in a complete financial breakdown and show any display-rounding adjustment so both credit and USD totals reconcile. Observed model/selected effort comes from owned execution evidence; configured fallbacks must be explicitly labeled and never used to price unknown historical work. No budget, automatic escalation or spending stop is introduced.

## D9 — Customer-selected Luna/Terra budget profile

Current. Source is the December 9, 2026 request in `tasks/010-budget-model-profile/task.md`. Pin the seven non-QA roles to `gpt-6-luna` and QA to `gpt-6.1-terra`; explicitly set High reasoning for all eight as the coordinator's delegated implementation decision. Preserve role instructions. Nested helpers, retries and process recovery must not automatically switch to Sol/Astra or increase reasoning; a later explicit user instruction is required to change the profile. If a configured model is unavailable, disclose the limitation instead of substituting one. The main coordinating chat needs Luna/High selected in Codex; role files cannot switch its active model. Do not change unrelated global defaults or claim activation from installed files alone. No measured savings or comparative accuracy claim is made.

## D8 — Explicit role-specific handoffs

Current. Source is the December 9, 2026 customer request in `tasks/009-role-scoped-handoffs/task.md`. This strengthens the former preference for fresh scoped contexts into an explicit handoff contract. New assignments use a fresh context (`fork_turns: "none"` when supported), relevant customer requirements and expected behavior, prior inspected artifacts/findings/checks with freshness, precise remaining work and ownership, targeted evidence references and an expected return. Omitted fork options must not silently inherit full history. Same-role, same-scope continuations use bounded deltas; unrelated or stale contexts start fresh. Condensing must retain material customer evidence and independent QA responsibilities. This applies to nested delegation. No model selection, runtime enforcement or measured credit-savings claim is introduced.

## D7 — Model-priced API-equivalent dollar estimates

Partially superseded by D10 for the primary display unit; the separate API-equivalent USD calculation remains current. Source is the task008 dollar-display request and subscription answer. This supersedes D6's earlier pricing exclusion only for this requested feature; token attribution and unknown-coverage rules still apply. Dollars are Standard API-equivalent USD estimates from reported per-response model/context and disjoint ordinary input, cached reads, cache-write lifetimes and output. They are not actual subscription charges. Use current official Standard rates with provenance and a bounded daily refresh; retain a validated stale fallback explicitly and pin a full rate snapshot per run. Missing model/rates/category evidence stays unpriced; keep a defensible priced subtotal distinct from the remainder. Supply the same qualified figures to review roles. No budget or automatic spending stop is authorized by this addition.

## L4 — Activity subjects are not usage provenance

Current process lesson from task007's third grouped handback. The caller executing an activity relay can differ from its reported worker. Auto-bind usage only on the actual worker's start; progress/idle relays must never attach caller usage. Explicit opt-outs mark ambiguous run starts or relayed starts unknown while retaining prior verified sources; later binding requires verified subject identity. Verify caller/subject separation through normal CLI and persisted state, including duplicates and rejected reports.

## L3 — Preserve attribution through adapter transitions

Current process lesson from the two grouped token handbacks in task007. Adapter replacement must preserve ownership isolation as well as arithmetic. Validate exact thread/turn before any counters, family, baseline, completion, reasons, model or identity mutation. Exercise owned and unrelated/inherited records across provisional/completed states using persisted snapshots, then verify bounded owned reconciliation. Separate tests for filtering and family replacement do not establish their combined behavior.

## D6 — Observed task token usage with coverage

Current. Source is the token-tracker customer request and TOK-01–07 in `tasks/007-task-token-tracking/task.md`. Attribute actual Codex usage only to registered task thread/turn ownership, with structured response identity deduplication and a separate conservative legacy adapter. Do not count inherited parent records or add cached/reasoning subsets twice. Keep unknown breakdowns null, known subtotals available, and pending/partial/unavailable coverage explicit. A mixed-task coordinator turn remains unbound rather than being guessed. Retain numeric usage/attribution metadata, not prompts. Review packets join usage and models with verified progress/checkpoint/handback evidence. Only an attributable positive delta plus recorded no-progress evidence recommends review; consumption alone establishes neither waste nor a spending stop. No prices or numeric budgets were requested.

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
