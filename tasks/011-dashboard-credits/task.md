# Dashboard models, reasoning and reconciled credit estimates

Original customer request: “Let’s update the worker dashboard to show each agent’s model and reasoning level, and estimated credits used per agent and task so I can see what this budget setup is costing me. Also the total doesnt seem to add up to what the individual tasks/agents add up to.”

Initial working tree clean at d27bf2a. Budget: seven Luna/High roles and Terra/High QA, no automatic Sol/Astra escalation. The main coordinator is still client-selected Sol and must not be mislabeled Luna. All handoffs are fresh and role-specific.

## Reproduced mismatch

Read-only API check of budget-model-profile: task API-equivalent USD subtotal3.03146386, visible worker subtotal0.14583326, coordinator2.8856306. Existing cost_usage includes coordinator, but office renders only eight activity roles and hides this contributor. These exact values reconcile; the presentation is incomplete. Inspect additional ledger-only contributors and display rounding as further cases. Selected-run totals are distinct from a whole chat's lifetime totals.

## Current credit basis and domain facts

The new explicit credit request supersedes D7's old USD-primary scope. Primary metric: estimated credits at Standard Codex rate-card rates, not a confirmed account debit/balance. Keep existing API-equivalent USD secondary and distinctly labeled. The account-type string self_serve_business_usage_based does not independently prove either a USD agreement or a credit billing contract. No need to ask the customer again which unit is requested. State the Standard comparison assumption; do not claim unknown actual Fast/Ultrafast charges or seat promotions. This dashboard cannot observe actual account debits.

Sources read December9,2026: https://help.openai.com/en/articles/11481834-chatgpt-rate-card-business-enterpriseedu-credit-based-pricing and https://learn.chatgpt.com/docs/pricing.md. Standard credit rates per1M uncached input/cached input/output: gpt-6-luna2.5/.25/12.5; gpt-6.1-terra25/1.25/125; gpt-6-sol50/5/250; gpt-6.1-sol andgpt-6.2-sol50/2.5/250; gpt-6-astra250/25/1250; gpt-6.2-astra200/10/1000; gpt-5.6-luna5/.5/30. Match exact observed model ID, never apply one model's rates to all workers. Codex credits have no separate cache-write charge or long-context uplift. Inclusive recorded input I contains cached C; price ((I-C)*Ri+C*Rc+O*Ro)/1M. Reasoning tokens are inside output. Example Luna I100000,C40000,O20000=0.41credits; Terra I50000,C20000,O10000=2.025credits. Unknown model/rate/category evidence remains unpriced; retain known subtotals with coverage, source/hash/as-of, stale fallback and per-run pinned quote.

Selected effort is currently absent from the ledger, but own session turn_context records provide turn_id/model/effort. Preserve thread/turn/source ownership and bounded collection; no configured-role value may be presented as observed historical execution. Missing or mixed values must be labeled.

## Intake incident and early review

Accuracy handback1: /root/credits_intake first READY said it 'treated credits as D7 Standard API-equivalent USD estimates', despite the new original request and dispatch explicitly distinguishing Codex credit rates from API dollars. Root returned it to intake: new customer requirement takes precedence, do not ask to repeat the credit clarification.

Accuracy handback2: its corrected READY changed the unit but said to use 'confirmed 50/2.5/250 credits-per-million rates and the821-credit example', generalizing Sol rates rather than specifying actual per-response model rates for Luna/Terra and other models. This was grouped as one further returned intake delivery, not multiple findings. Early process review dispatched and affected credit planning/implementation paused. Model/effort investigation is independent, but no source implementation has started yet.

Domain Specialist initially requested a billing-unit question after treating the account string as a possible USD contract. Root clarified that the requested Standard credit-rate estimate is not an account-debit claim, and domain reissued CONSISTENT for this explicit comparison basis. This domain clarification is separate from the two intake accuracy handbacks.

Process Reviewer identified earliest mismatch in intake's use of old D7 and generalized Sol rates; requested corrected READY and CONSISTENT source-linked examples before dependent work. Targeted feedback and recipient responses/recovery verification are pending. No runtime data is edited by this incident review; no performance or savings claim is made.

## Provisional scoped plan

Separate new credit pricing module/catalog/tests; independently extend bounded token metadata/tests; root owns workplace integration, configured-vs-observed API and installer checks; frontend worker owns HTML/CSS/JS and Node tests. Add complete contributor reconciliation including coordinator/ledger-only IDs and explicit display rounding. Preserve timing/activity and old API behavior; unknown credit fields never fall back to USD. Final architecture/intake recovery acceptance precedes dependent credit implementation. Documentation, independent QA, installation, alignment, process closure and authorized publication follow actual verified work.

## Corrected READY and CONSISTENT recovery artifacts

Customer Rep corrected READY after direct Process Reviewer feedback. It explicitly acknowledges that new requested credits supersede old D7 USD-primary behavior, that actual per-response model IDs choose rates, and that Sol rates must not be applied to Luna/Terra. The historical821-credit illustration is not a frozen acceptance oracle without its full input buckets/model evidence; use the source-linked normal examples in this task instead.

- CR-01: show observed exact model and selected reasoning effort per agent when available, separately label configured defaults, and retain unknown/mixed evidence. Do not derive selected effort from reasoning-token count or label an observed Sol coordinator as Luna.
- CR-02: primary Standard Codex credit-rate estimate, not confirmed debit. Use each response's exact observed model and frozen official uncached-input/cached-read/output rates, then aggregate. Stored inclusive input requires I-C for ordinary input. Unknown model/rates/category remain unpriced/partial. No API cache-write or long-context charges; USD remains separate secondary. Preserve source/as-of/hash/pin and stale evidence; Standard speed is the disclosed comparison assumption.
- CR-03: visible task credit headline and all contributor rows reconcile at displayed precision; coordinator and ledger-only contributors cannot remain hidden. Retained USD must likewise have a visible reconciliation. Unknown contributors keep totals partial and are not zero.
- CR-04: preserve owned attribution/deduplication, distinct same-role workers, run isolation, pinned evidence, timing and truthful activity. No guessed historical data or recounting.
- CR-05: update affected docs and synchronize installed copies; explain observed/configured/unknown metadata, credit comparison versus account debit and secondary API dollars.

Rep independently checked model-specific rates and supplies an additional exclusive-bucket example: ordinary1000 +cached1000 +output1000 (stored inclusiveI2000,C1000,O1000) ->Luna0.01525credits, Terra0.15125credits. Domain's inclusive-input examples remain LunaI100000,C40000,O20000=0.41 and TerraI50000,C20000,O10000=2.025. Domain reissued CONSISTENT for this conditional Standard estimate basis and acknowledged the exact per-model distinction. These are actual received corrected role outputs, distinct from independently repeated implementation checks.

Independent selected-effort work is assigned only token_usage.py/test_token_usage.py; no credit pricing/frontend implementation has begun while the Process Reviewer verifies the intake recovery.

## Resume checkpoint — December 10, 2026

Before interruption, Process Reviewer verified intake recovery and Architect approved the separated implementation plan. The Reviewer also withdrew its own erroneous factor-1000 arithmetic criticism: the Rep's 0.01525 Luna and 0.15125 Terra examples above are correct. This false positive is distinct from the two intake accuracy handbacks; no role rewrite was ordered.

Three implementation workers stopped on workspace credit exhaustion. This was infrastructure failure, not an accuracy handback. Customer explicitly requested resumption. Inspection found partial changes to token_usage.py/tests and untracked model_credits.py; no frontend changes had been saved. Same scoped workers resumed with fresh impl-2 assignment IDs, Luna/High, preserving partial work. Root owns workplace.py integration, installer requirements and backend compatibility tests. Viewer resumed at http://127.0.0.1:54086/?run=dashboard-credit-reconciliation (session 39507); this URL will change if the backend is replaced after integration.

Metadata Implementer reports 57 collector tests and 4 pilot tests passing. Its next disjoint assignment owns new tests/test_workplace_credits.py integration evidence. Pricing and frontend implementation remain in progress; full QA, documentation, alignment, process closure and installation remain pending. No completion or publication claim is made at this checkpoint.

## Implementation delivery

Pricing module/catalog/fixture: 10 focused tests pass, official Learn Standard credit table fetched December 9 with SHA256 47d3020676af6c209434243a08ce833a451f40f6729e03f6cfb2cd76f8ba09c4. Runtime refresh independently pinned a December 10 snapshot for this run. Metadata: 57 tests pass. Root integration adds separate credit quotes, complete contributor reconciliation, observed/configured execution labels, compact reviewer evidence and installer/backend revision support. Full Python suite passed 167 tests before the final compact-evidence/configured-home adjustments; subsequent 6 existing USD integration and 4 new credit integration tests passed. Frontend delivered 84 passing Node tests. Pilot's 4 tests passed.

During ongoing implementation QA/root caught separate USD coverage/staleness using credit state, unknown execution portions hidden in hover text, unqualified partial contributor rows and an official credit URL rejected by the existing API URL validator. These findings were sent together as ongoing pre-delivery feedback and corrected before the frontend's delivered result; independent final QA remains pending. Integration's initial USD oracle failure was a test fixture missing explicit zero cache-write counts, corrected to preserve unknown-category rules; no production pricing change was needed.

Current settled backend viewer: http://127.0.0.1:60737/?run=dashboard-credit-reconciliation (session 7081). Root resumed usage registration against its verified new turn; historical and current coordinator usage remain separate bound turns in the same run. Checkpoint records progress with 2 historical intake accuracy handbacks; no spending-waste conclusion is inferred from consumption. Review packet saved locally in .dev-team/dashboard-credit-review.json. QA resumed with implementation-2; documentation and final closure gates remain pending.

## Implementation acceptance and measurement

QA independently returned PASS for CR-01–04 on the settled working tree: 4 credit integration tests, 84 UI tests, 67 pricing/metadata tests, 4 pilot tests and diff whitespace check. Rendered final viewer at 60737 confirmed all contributors/coordinator, partial credit estimates, separately qualified USD, observed/configured/mixed/unknown execution, negative desk estimates, rounding and sleeping/working states. CR-05 remains pending documentation and installation; no final combined PASS yet.

Evaluation Engineer reviewed the local packet at 18:07:50 UTC: 34,484,280 observed tokens, partial Standard estimate 285.947896 credits; these are checkpoint figures, not final consumption or account debits. Two oversized coordinator source lines were skipped, so coverage remains partial despite all 365 observed responses being priced. The 1,863,532-token growth since the progress checkpoint does not establish waste or no-progress. Two historical intake handbacks and infrastructure credit interruption remain distinct. No role rewrite, comparative performance or savings claim is supported. Coordinator observed models include Sol/Astra selected by the client; role settings do not switch that chat. All delegated roles retain the requested budget models.

Documentation Specialist dispatched after implementation PASS with the complete changed/untracked source scope. Local install, combined QA, alignment and final process review remain pending.

## Documentation and local installation

Documentation Specialist returned DOCUMENTED after updating README, CHANGELOG, SKILL and workplace/token-usage/evaluation guides. It inspected actual changed modules/catalog/UI/backend and installer behavior, recomputed examples and passed diff checks. Root's pre-delivery review caught a documentation example pairing Terra's 2.025 amount with doubled inputs; corrected same-input Terra result is 4.05, while the separate half-input example remains 2.025. No production pricing defect or post-delivery handback resulted.

`python install.py` succeeded December 10: verified 8 agents and skill, updated 12 files. Backup/installation record: C:/Users/benja/.codex/dev-team/backups/20261210T181534Z-66801887. Combined QA dispatched to inspect final docs, numeric examples, commands and source/installed equality. No source code changed after implementation QA. Alignment/process/publication gates remain pending.

QA's first combined PASS verified 22 managed source/installed files, installed state/review packet and corrected documentation examples. A subsequent root scan found two role consumption paragraphs still describing USD-only evidence. Only the Process Reviewer and Evaluation Engineer consumption guidance was updated to accept primary credit comparisons and separate USD with provenance, uncertainty and reconciliation; budget models/High and all workflow gates remain unchanged. This is additive feature integration, not a corrective role redesign or measured accuracy improvement. Documentation Specialist reviewed those two diffs and refreshed DOCUMENTED with an Unreleased changelog note. CR-05 was explicitly reopened for the final installation sync; runtime implementation evidence remains valid.

## Final combined acceptance

Final reinstall succeeded with 3 files updated, backup C:/Users/benja/.codex/dev-team/backups/20261210T181715Z-cc12d424. QA independently restored final combined PASS CR-01–05: 22/22 source/installed/inventory hashes match, both role TOMLs parse with only one consumption paragraph changed each and Luna/High preserved, changelog covers the delta, and diff checks pass. Runtime source did not change after its passing verification. Already-running agents may retain cached configuration; installation is not a claim of fresh-session uptake.

Customer Rep returned ALIGNED for all CR-01–05, explicitly distinguishing role alignment from customer acceptance. It confirmed original request traceability, separate Standard credit/API USD bases, model/effort evidence labels, complete contribution/rounding presentation and documentation/install evidence. Final process review and publication remain pending.

## Process closure

Process Reviewer returned VERIFIED for CR-01–05 and the recorded intake recovery. It confirmed final QA, ALIGNED, preserved runtime evidence and 22-file installed sync. No corrective role redesign or performance comparison is warranted. Its reviewed usage packet remained partial, including two coordinator turns with skipped source lines; the 451.5826755 credit and 23.61803162 USD checkpoint estimates are not final totals or account debits, and the USD quote was stale. Recorded progress supports no waste conclusion. Current delivery gates are complete: DOCUMENTED, final QA PASS, ALIGNED and VERIFIED. Publication verification follows; late usage remains explicitly partial/pending.

## Published outcome

Feature commit 9a461db9e3953bde923cdbf9b500cbf51fad8896 pushed to origin/master; remote ref independently matched local HEAD. Run dashboard-credit-reconciliation closed successfully and usage was synchronized afterward without declaring partial consumption complete. Installed viewer reuses http://127.0.0.1:60737/?run=dashboard-credit-reconciliation. A concurrently created untracked tasks/012-role-specialization/ directory is unrelated and was left untouched. Task011 is complete; other devices must pull and rerun their installer to receive the changes.
