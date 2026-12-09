# Luna/Terra budget profile

Original request: “Let’s go ahead and apply that budget setup: Luna for all roles except Terra for QA, with no automatic escalation to Sol or Astra. Install it locally and push the changes. Also specify the reasoning level.”

Initial working tree clean at 5bab161. Scope: pin all eight source role files; seven non-QA roles use gpt-6-luna and QA uses gpt-6.1-terra; High reasoning for all. Preserve role instructions and settings. Add central budget dispatch/fallback policy, README/changelog, task and decision. No automatic Sol/Astra model escalation or paid-model recovery. This is a customer-requested model configuration, not an accuracy-driven role rewrite or claimed performance improvement. No comparative role benchmark is required to set the requested profile.

The main coordinating chat has no exposed model-switch tool and is not one of the eight custom role files. Document selecting Luna/High for a new main chat; do not falsely claim this existing chat changed model, silently change unrelated global defaults, or launch a new user-owned chat. Explicit model/effort values on this task's fresh worker dispatches apply the requested budget while native configuration may be cached.

Intake pending. Verification plan: parse all eight TOMLs and preserve existing instructions, run focused installer regressions, validate skill, install/idempotence/byte inventory checks, confirm actual representative Luna and Terra worker session metadata where available, then documentation/QA/alignment/process gates and authorized push.

## Ready and implementation

Customer Rep returned READY CR-01 role model mapping, CR-02 no automatic Sol/Astra fallback, CR-03 local installation and push, CR-04 explicit High reasoning for all eight. It initially treated the unspecified reasoning level as a customer decision; the coordinator clarified that “specify the reasoning level” delegates a sensible choice. High is recorded as an implementation decision, not an invented customer answer. No material question remains.

The coordinator applied the narrow configuration edit: two explicit fields in each role TOML, preserving every existing parsed key/value and developer instruction exactly. Added central dispatch/nested-helper/fallback policy and D9. Configuration-only change; no runtime implementation or architecture change is required. Source settings hashes are retained locally at .dev-team/budget-profile-settings.json. Focused checks and required delivery gates follow.

## Configuration validation and installation

All 17 focused installer regressions passed; expected rollback-failure fixtures printed recovery records but the suite exited zero. Skill Creator validation passed, and diff --check passed. Installation updated 10 files (eight roles, skill and installation metadata), with backup C:/Users/benja/.codex/dev-team/backups/20261209T130230Z-8705d4e8. A second installation updated zero files. All 20 managed source/installed files are byte-identical, and every role has the expected model and High reasoning. Existing parsed role settings and developer instructions match baseline exactly apart from the two added fields.

Native role tool definitions now advertise the pinned model/effort for all eight roles. Representative fresh-worker metadata additionally confirms Customer Rep gpt-6-luna/high and QA gpt-6.1-terra/high, including their own structured usage model IDs and turn-context effort. The bounded audit is .dev-team/budget-model-uptake.json; no prompts or raw log text were retained. This verifies observed dispatches, not a full behavioral benchmark of all eight roles or an automatic switch of the current parent chat.

Independent implementation QA is in progress; documentation and final combined QA/alignment/process gates remain pending.

## Implementation QA

Independent Terra/High QA returned implementation PASS for CR-01, CR-02, CR-04 and the local-install part of CR-03. It parsed all eight role TOMLs and compared every other parsed field against 5bab161, verified all 20 installed bytes and inventory hashes, ran 17 installer and four pilot tests with exit zero, and checked the budget policy including nested helpers/retries/recovery. The no-escalation constraint is workflow guidance; fixed role model settings and this observed policy are not a global runtime model allowlist. The supplied metadata audit verifies representative Luna/High and Terra/High dispatches only.

CR-03 push and final combined documentation QA are pending. Push is explicitly authorized and will be verified before the final full-delivery verdict; no circular claim that publication occurred before it actually does is made. Documentation is assigned README/changelog only.

## Documentation and publication checkpoint

Documentation Specialist returned DOCUMENTED after reviewing the final model fields/policy and updating only README.md and CHANGELOG.md. The README includes the role/model/reasoning table, no-escalation rule, main-chat selection limit, CLI command and reinstall steps; the Unreleased entry preserves history and does not claim an unperformed push. It independently parsed all eight model/effort fields, verified the documented command accepts --help, and passed diff --check. Other linked guides have no affected interface.

The tested configuration and documented source are prepared for the explicitly authorized repository publication. Combined documentation QA is running; final remote equality, customer alignment and process review remain pending until observed. A subsequent task-record-only commit will persist final delivery evidence. No required gate is considered complete merely because Git publication is authorized.

## Combined QA and source publication

Independent combined technical QA passed the configuration and README/changelog with current model/High mapping, no-escalation policy and main-chat distinction. It rechecked all 20 source/installed/inventory hashes and CLI option acceptance; help acceptance is not treated as active model execution. The previously passing 17 installer and four pilot checks remain applicable.

The coordinator committed the reviewed source/documentation as 963dc3c3cf1eeff3ec64c049d95b72f0a070d2e0 and pushed origin/master successfully. git ls-remote confirmed equality with local HEAD. The QA return had raced with that publication and correctly left CR-03 push pending; it is now checking the published commit before final full-delivery PASS. This is sequencing, not an accuracy defect. Alignment and process review follow.

## Final QA and requirements alignment

Final Terra QA returned PASS for all CR-01 through CR-04 after independently checking git rev-parse HEAD and git ls-remote origin refs/heads/master both return 963dc3c3cf1eeff3ec64c049d95b72f0a070d2e0. Previous combined configuration/documentation and installation evidence remains current. This resolves the earlier chronological pending-push/QA checkpoint.

Customer Rep returned ALIGNED for all four criteria, including High as the coordinator-selected reasoning level, exact role mappings, installation and the verified push. It retained the main-chat limitation and workflow-policy-versus-runtime distinction. Its initial progress/idle reporting used an incorrect helper path, then succeeded using scripts/workplace.py; this was an activity-reporting hiccup, not a product defect or changed requirement. No material customer decision remains. Process review is pending.

## Completed delivery

Process Reviewer returned VERIFIED for the eight installed roles and published source after reviewing the limited configuration diff, current documentation/gates, installation and representative model metadata. It confirmed that the user-directed configuration does not require a corrective-role-rewrite benchmark. No recovery action or product accuracy handback is outstanding. It noted the historical checkpoint packet predates final gates, which is reconciled below without overwriting its historical status.

All CR-01 through CR-04 have current passing evidence: Documentation DOCUMENTED, final Terra QA PASS including remote equality, Customer Rep ALIGNED and Process VERIFIED. Source configuration is published in 963dc3c3cf1eeff3ec64c049d95b72f0a070d2e0. This completion-record-only update preserves the observed final gates. First technical delivery acceptance 1/1; grouped accuracy handbacks 0. No comparative quality, savings, full-role behavior benchmark or post-QA user-defect rate is claimed.

The current main coordinator remains on its client-selected model; recorded usage identifies gpt-6.1-sol. This was not an automatic escalation and was disclosed before configuration. The eight custom role files cannot switch the running main chat; select Luna/High in a new main chat to put the coordinator on the requested budget too. Unrelated global defaults were preserved. This limitation must remain in the user-facing delivery.

Run closed as finished; completion checkpoint 11 records verified progress and signal none. Reconciled local usage packet .dev-team/budget-profile-closed-review-packet.json records 13778214 observed tokens with partial coverage. Pending or skipped-source uncertainty remains explicit; final owned records may still arrive after closure. The packet is actual recorded usage, not a complete credit debit or proof of budget-model uptake by the current coordinator.
