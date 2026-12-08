# Per-task token usage

## Customer request

Add a token tracker showing how many tokens each task consumes, and provide that evidence to the Evaluation Engineer and Process Reviewer when consumption increases without results. This is separate from the Linux timing-upgrade fix in task 006.

## Investigation checkpoint

No implementation or material customer assumptions are finalized. Domain review is investigating actual Codex usage records, reliable coordinator/worker task attribution, repeated cumulative events, delayed final records, unsupported clients and partial coverage. Counts must come from observed usage, not token estimates or invented zeroes. Pricing is not requested.

The current host exposes a per-agent `CODEX_THREAD_ID`; a worker confirmed its exec identity differs from the coordinator. The current coordinator's own rollout includes structured per-response `token_usage_record` usage and cumulative `event_msg/token_count` records. Only usage and session metadata were inspected; prompts were not copied into the project. Official Codex issue 14489 warns that last-usage values may repeat on rate-limit updates, so blindly summing them would overcount.

Customer Rep returned READY with TOK-01 through TOK-07: observed task consumption for coordinator/registered workers; available input/output/cached-subset breakdown and explicit partial/unavailable coverage; no unrelated/inherited/replayed usage; persistent attribution with provisional versus reconciled completion; review packets linked to verified progress/blockers/handbacks; evidence-based no-progress flags without arbitrary token thresholds or automatic stops; portable installation and existing timing/activity semantics.

Domain review returned CONSISTENT. Structured records require explicit `payload.thread_id` filtering: a forked child file can contain inherited parent metadata and usage. Count per-response `usage` once using response identity, never sum parent records or cumulative fields. Bind turn ownership explicitly and allow final records to settle after work goes idle. Legacy cumulative-only capture needs a separate conservative baseline/cursor/reset adapter and partial coverage; do not mix source families. Cached input and reasoning are subsets, not extra totals. Only registered session usage/metadata may be retained, never prompts.

## Acceptance and ownership

Original customer wording: “Let's also add a token tracker so I can keep track of how many tokens each task is taking. That will be a good thing we can send back to the evaluation engineer and process reviewer when we are racking up tokens with no results.” No further token-specific choices or budget were given.

- TOK-01: Display observed consumption for the selected task's coordinator and registered workers where reliable records exist; isolate other tasks.
- TOK-02: Display total and available input/output/cached-input breakdown; cached input is a subset, and partial/unavailable coverage must be explicit. Never invent zeroes, estimates or costs.
- TOK-03: Exclude earlier/unrelated/inherited consumption and deduplicate response records or repeated cumulative observations.
- TOK-04: Persist attribution and counts through polling/reload/restart; distinguish pending final records from reconciled completed turns.
- TOK-05: Export task-linked usage, source/model/coverage, verified progress, blockers and grouped handback evidence to Evaluation Engineer and Process Reviewer.
- TOK-06: Flag review when observed consumption grows with explicitly recorded no-progress evidence. Counts alone do not establish waste or trigger an automatic stop; no numeric budget was requested.
- TOK-07: Preserve timing, truthful idle appearance and portable installation; document supported source formats and limitations.

Normal example: a correction consumes more reported tokens while the same agreed check still fails; export the increase, partial-coverage limits and handback evidence for review. Boundaries: inherited parent records/duplicate observations add no usage; an unbound session is unknown, not zero; delayed final usage before turn completion is included; a new unrelated turn is excluded; useful planning before QA is not automatically called waste.

Architecture complete. Backend worker owns token_usage.py and its tests; UI worker owns HTML/CSS/JS/Node tests; workflow worker owns skill plus Evaluation Engineer/Process Reviewer TOMLs. Coordinator owns workplace integration, installer and integration tests, records/decisions. Documentation Specialist will own README/changelog/workplace reference and new token-usage guide after implementation QA. New implementation contexts were scoped to this task rather than inheriting the entire chat.

## Implementation checkpoint

Implemented per-Codex-home usage ledger with unique thread/turn ownership, bounded collection, structured response deduplication and conservative legacy baselines. UI consumes an additive token_usage state object with coverage, totals/contributors/review signal. CLI adds usage-bind, usage-sync, usage, usage-checkpoint and review-packet export. API summaries read persisted data; viewer background collection imports registered usage. Backend compatibility fingerprint includes both Python modules.

Reported checks: 31 token synthetic cases, 5 CLI/API integration checks, 39 workplace checks, 17 installer checks and 57 Node UI/pilot tests passed. Independent implementation QA is underway; no combined PASS or completed installation is claimed yet. Token module SHA256 `aaa9a40d19960432960cd5509b32bb4ec513b4c893461336e10e4e30940950e2`.

Current viewer `http://127.0.0.1:62067/?run=task-token-tracking`, session 32599; native opening queued. Actual fresh implementation workers bound their own task-only usage turns. The coordinator and reused Architect turn remain intentionally unbound because this parent chat spans tasks; their contribution is unavailable and task totals are labeled partial. Current actual checkpoint records verified implementation checks as progress, so high token consumption alone does not flag waste. Snapshot review packet is retained locally at `.dev-team/token-review-packet.json`.

Unsupported or ambiguous records remain unknown. No token budget, price or automatic spending stop was requested. Independent QA, documentation, installation, final alignment and process review remain pending.

## First implementation QA and handback

Independent QA ran all 92 Python and 57 Node tests successfully, then independently reproduced defects the suites did not cover. Initial delivery verdict FAIL: missing cached-input counter became a fabricated zero with complete coverage; summary growth incorrectly included recovered historical usage; auto detection selected legacy too early and discarded later structured usage. TOK-03 and TOK-04 passed; other required evidence remains pending. Reproducer `.dev-team/token-qa-check.py` is ignored. Grouped accuracy handbacks: 1. First-delivery acceptance: 0/1 evaluated deliveries. This is one correction round, not three separate handbacks.

Corrections assigned: preserve a null/unknown cached subset while retaining known primary totals, propagate nullable cached values in UI, calculate summary growth only over previously known contributors, and prefer structured records without combining families when cumulative records appear first. Add regression inputs for these exact boundaries, then independent QA rechecks the combined implementation. No process or role improvement is claimed from the earlier green suites.

Evaluation Engineer independently assessed the frozen actual packet at 18:10:20 UTC: input 2,966,784 plus output 44,697 equals observed subtotal 3,011,481; cached 2,804,864 and reasoning 9,900 are included subsets. Coordinator/Architect were unavailable, QA pending and one source model unknown. It returned INCONCLUSIVE for comparative efficiency/role improvement, accurately separating actual consumption from synthetic test evidence and reported test execution. Its earlier performance denominator was pending at that snapshot; this later QA failure establishes 0/1 first deliveries and one handback. No waste, efficiency gain, dollar cost or trend is established.

## Second handback and process-reviewed recovery

Correction hash `51394de9bdb10cb4e4c8587762b2e76e131e8f0d1c2eb4b1f924fbd454f00cf9` passed 101 Python and 58 Node tests. Independent QA confirmed the original fixes but found a composition regression: provisional owned legacy 40/partial became null after unrelated next-turn structured usage because family replacement mutated state before ownership filtering. `.dev-team/token-qa-recheck.py` exited 1. This is grouped handback 2, not a post-PASS defect. Affected corrections paused for early review.

Process Reviewer independently reproduced it and returned ACTIONS REQUIRED. Earliest stage: implementation design for the ownership-gated transition. Approved one bounded recovery: exact bound thread/turn must be established before structured records mutate adapter/counters/baseline/completion/reasons/models/identities. Test baseline-only/observed40/completed40 across own/inherited/wrong-thread/next-turn inputs, same/later polls and restarts; unrelated accounting is unchanged, then owned structured25 replaces40 rather than adding to65. Preserve nullable subsets, conservative deltas, explicit legacy, late own records and bounded shared IO. Backend and QA acknowledged this approach. QA retains an independent foreign-thread/same-turn/same-response collision case and normal CLI/persisted-state verification. No role rewrite was warranted; existing role instructions and lesson L1 already cover composed behavior.

Actual checkpoint3 records no-progress, handbacks2 and attributable growth1,128,608 with partial coverage, producing review-needed. Reviewer consumed `.dev-team/token-process-incident.json`: known subtotal6,302,507 (input6,234,183 + output68,324), cached5,917,056/reasoning18,641 included. It did not infer waste, cost or an efficiency trend. First-delivery acceptance remains0/1. Current dollar-display request is separate task008 and must not obscure the paused token-recovery gate.

Backend recovery hash `9ba011ed07ed7bc4169c09382a16d0e65f930009a5b496f6c8cbd49c189d805f` passed 41 token tests (including 40 transition subcases), reserved independent collision/CLI/restart/bounded-source checks, and the prior QA reproducers. Full suites were 103 Python and 58 Node passing. QA confirmed the owned legacy40 is retained for unrelated records, and owned structured25 replaces it correctly.

QA then found a distinct coordinator-owned integration defect in the documented relay flow: automatic binding after every applied report associates the caller's unbound coordinator turn with a worker during an idle relay. Worker25 becomes1025 after unrelated coordinator1000; `.dev-team/token-qa-relay.py` exits1. This is grouped handback3 (qa-3 FAIL), not a recurrence of the corrected backend defect. First-delivery acceptance remains0/1. Root integration corrections are paused for the Reviewer's revised recovery plan: bind only actual worker starts, never progress/idle; explicit opt-out for ambiguous run starts and relayed starts; verify caller identity separately from activity metadata. Backend source remains frozen.

Reviewer approved one narrow integration recovery. Root implemented accepted-start-only binding and explicit --no-usage-bind on run-start/start; skipped sources get unknown markers without deleting verified contributions. QA qa-4 independently verified25fresh CLI processes, original relay25 retained, duplicate/progress/idle no caller binding, opts preserve known36 plus unknown, explicit verified binding adds7 to43, rejected closed-run start unchanged, state/packet/persistence agree. Backend matrix/reserved collision and bounded IO remain passing. Root8 integration tests passed. Reviewer independently inspected evidence and returned recovery actions VERIFIED, with no role rewrite. This is verified progress after3grouped handbacks, not final task acceptance.

Cost008 now adds owned per-response pricing metadata and immutable rate quotes under its newly authorized scope. The original no-price request statement remains historical; D7 authorizes only validated API-equivalent estimates, preserving token ownership/unknown rules. Metadata tests preserve all41 prior token cases. Final combined documentation/install/rendered QA/alignment remain pending for the integrated delivery.

## Combined implementation verification checkpoint

Cost008 integration preserves TOK01–06 and TOK07 runtime behavior under independent current QA: 153 Python and85 Node tests pass, along with independent relay, bounded-IO, CLI recovery and source-ownership checks. Late model provenance enrichment was corrected in the grouped cost handback without recounting usage. The current viewer55217 can select both runs; the old62067 preview is obsolete. Documentation, installation, combined final QA, alignment and final process review remain pending. Historical no-cost statements above describe the original token scope; the later explicit customer request and D7 authorize labeled API-equivalent estimates.

## Documentation and personal installation

Documentation Specialist returned DOCUMENTED for the current final implementation and five affected documents: README.md, CHANGELOG.md, workplace.md, token-usage.md and evaluations.md. It inspected the complete tracked/untracked implementation, reconciled the pricing/model-provenance corrections and exercised nine documented commands in an isolated project/Codex home, with local-link checks and no unsupported release claims. Root skill validation returned Skill is valid.

Personal installation completed: python install.py updated14files and verified8roles plus skill, with backup C:/Users/benja/.codex/dev-team/backups/20261208T192107Z-0556fd54. A second invocation changed0files. Root independently compared all20managed source files with the configured installed destinations and found exact matching bytes. Active role contexts may cache prior configuration; use a fresh Codex chat to load installed instructions. Final combined QA, customer alignment and final process review remain pending.

## Consumption evaluation

Independent Evaluation Engineer reconciled the frozen final-review packet:10,913,936input +90,713output =11,004,649observed tokens;10,476,672cached and24,066reasoning are included subsets. Standard API-equivalent priced subtotal $2.8293252 is partial, not a subscription charge. Coordinator/Architect unknowns and a partial workflow source remain explicit. All175observed responses have priced categories, which does not cover missing task usage. The current checkpoint5 records progress with3handbacks and signalnone; the packet's historical no-progress checkpoint remains incident evidence, not a current failure. Preserve the earlier3,011,481-token evaluator snapshot.

Evaluation verdict INCONCLUSIVE for comparative efficiency or causal role improvement: no comparable baseline exists. First-delivery acceptance0/1 for each of these two tasks, grouped handbacks3/1; these are distinct from consumption. Final accepted task denominator remains pending at this checkpoint. No post-final-QA user-defect rate can yet be established. Historical007checkpoint3 supports a no-progress review with1,128,608attributable tokens and2handbacks; growth alone does not establish waste. No corrective role rewrite is claimed.

## Final combined QA

Independent QA returned PASS for all TOK01–07 and COST01–08 on the current combined implementation, documentation and personal installation. It independently verified20managed files and inventory hashes,8roles,10documentation links and the live backend fingerprint; exercised11documented installed-helper commands in isolation; and confirmed the installed launcher reuses55217. All final commands exited0. Earlier153Python and85Node plus reserved arithmetic/source/packet/attribution/rendered checks remain current because implementation files have not changed. Actual usage remains partial; this PASS does not assert complete billing data or fresh-client role uptake. Customer alignment and final process review are pending.

## Final requirements alignment

Customer Rep returned ALIGNED after reviewing current implementation, relevant untracked files, documentation, current decisions and final combined QA. Every TOK01–07 and COST01–08 criterion traces to the request, subscription answer or established domain rule. No material requirement question remains. Partial coverage and fresh-chat instruction uptake are explicitly retained. This is the team's alignment verdict, not a claim of customer acceptance. Final Process Reviewer verdict remains pending.

## Completed delivery

Process Reviewer returned VERIFIED after independently inspecting all20 source/installed files and inventory hashes, current backend/documentation hashes, corrected rendering, acceptance evidence and completion-packet category/worker/task arithmetic. Its per-role assessment confirms the prior bounded recoveries; no additional correction or reusable role rewrite is warranted. Documentation DOCUMENTED, final combined QA PASS, Rep ALIGNED and Process VERIFIED are all current. Both features have completed technical delivery gates (2/2); this is not a customer-acceptance or efficiency claim. First-delivery acceptance remains0/1 per task, handbacks3/1, and no post-final-QA defect rate is yet established.

Run closed with elapsed time 5780.091154575348 seconds and combined agent time 1701.6338925361633 seconds. Completion checkpoint 6 records verified progress with 3 grouped accuracy handbacks and signal none. Reconciled observed usage is 11004649 tokens; known Standard API-equivalent USD subtotal 2.8293252, coverage partial. These are not subscription charges. Missing/unpriced sources remain explicit; delayed owned final records can still reconcile after closure. The local closed packet is .dev-team/task-token-tracking-closed-review-packet.json; the frozen evaluator and historical incident snapshots are retained separately.

Source and personal installation remain synchronized. Updated instructions require a fresh Codex chat; current-client uptake was not asserted. The verified source, documentation, tests and task records are prepared for the authorized repository push; remote commit verification is reported in the final delivery message.
