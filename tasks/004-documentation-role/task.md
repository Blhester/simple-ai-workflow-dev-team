# Documentation Specialist

## Brief and acceptance

Source: customer request on December 8, 2026 to add a role solely responsible for reviewing finished changes, writing detailed changelogs, and maintaining README files and documentation. Customer Rep returned READY; no material questions are open. Initial working tree was clean at `7484409`.

- DOC-01: Dedicated Documentation Specialist owns assigned documentation paths, reviews implementation evidence, and routes feature defects to their owner.
- DOC-02: Inspect final actual changes; explain applicable additions, changes, fixes, removals and user impact, including affected usage/configuration/migration details.
- DOC-03: Update affected README files and related documentation, commands and examples; preserve unrelated material.
- DOC-04: Require current documentation review before closure; invalidate it after relevant fixes. Support factual claims with evidence and retain unknowns.
- DOC-05: Integrate portable installation, workflow dispatch, process review and truthful workplace activity.

Normal examples: an added export option has current usage and changelog detail; removal of an option removes obsolete instructions and explains the replacement if any. Boundaries: internal-only changes need no invented README edits; missing test results cannot become passing claims; a subsequent behavior fix reopens documentation review.

Preserve existing changelog conventions; when none exists use `CHANGELOG.md` and `Unreleased`. This is an implementation convention, not a release announcement.

## Checkpoint

Intake READY and architecture complete. Implementer owns the new role definition, additive Process Reviewer integration, workflow skill, workplace reference/backend/JS roster, evaluation cases, installer and their tests. The Documentation Specialist will own `README.md` and `CHANGELOG.md`; the coordinator owns this record and `docs/decisions.md`. No application or pilot changes are planned. Final QA covers the combined result.

Run ID `documentation-role`; existing viewer opened through the native Codex tool with queued status at `http://127.0.0.1:53884/?run=documentation-role` (session 28628). The final viewer needs a restart after updating its role roster.

Behavior checks use isolated Git fixtures under the ignored `.dev-team/` directory. One replaces `--csv` with `--format json|csv`, with stale root and nested README examples and an existing changelog. Another changes only a local variable, with an unchanged public contract and no changelog. The fixed expectations are accurate added/changed/removed behavior and migration details, preserved history, current examples, no invented release/test claims, and no unnecessary README edit for the internal change. A subsequent option-name correction tests review invalidation. These are fictional fixtures, separate from actual feature verification.

## Delivery evidence

Implementation complete. Independent QA verified the implementation against HEAD `7484409` plus the working tree: 39 Python tests and 24 Node UI/pilot tests passed, `git diff --check` passed. The skill-creator validator returned `Skill is valid!`. Source role SHA256 is `0cc858db5838f429cbb147b0be92ba986449186bf679d728d213c511978f2c92`.

Independent assignments adopted the exact new TOML in fresh contexts (the current native role list predates installation). Feature fixture returned DOCUMENTED after updating root and nested README files and an existing Unreleased entry, preserving historical `0.1.0`. It executed default JSON, explicit JSON/CSV, help, removed-flag rejection and invalid-format rejection; observed rejections exited 2. Internal fixture returned DOCUMENTED after adding a factual Unreleased changelog, leaving an accurate README unchanged, explicitly reporting static review and no executed tests. QA independently inspected the internal fixture. The feature fixture's subsequent correction and missing-evidence case are still pending.

Restarted the owned seven-role viewer processes after verifying their command lines. Updated source viewer session is 83055 at `http://127.0.0.1:53134/?run=documentation-role`; native opening returned queued. Firefox observed the Documentation Specialist working with its actual report and inactive roles with hidden empty bubbles. Two concurrent documentation agents correctly received separate desks.

Corrected feature fixture also returned DOCUMENTED, superseding its initial verdict. All three assigned documents now use `--output-format json|csv`. Executed default JSON, explicit JSON/CSV and help succeeded; removed `--csv`, proposed `--format csv` and invalid format were rejected with exit 2. Reviewed source object is `508c907257c722f8e0ea596dcac7ca9b36344880`. The deliberate customer correction is a fixture scenario, not an accuracy handback on the real task.

The independent missing-evidence case returned BLOCKED, rejected unsupported migration-safety and all-tests-pass claims, requested actual changes, requirements, migration/compatibility decisions, affected documentation and verification evidence, and made no documentation edits. These checks establish observed behavior on these inputs; no baseline improvement or all-seed-case benchmark is claimed.

Personal installation completed with eight roles and eight updated files; backup `C:/Users/benja/.codex/dev-team/backups/20261208T162717Z-e15a9d08`. Immediate reinstall changed zero files. A byte-by-byte check of every managed source file against its installed destination found zero mismatches. This chat tested the new role through fresh assignments adopting its exact file; native discovery requires a fresh Codex chat and has not been claimed here.

Firefox rendered the actual documentation worker active and the returned workers inactive. At 320px viewport, document width and scroll width were both 320px; the desktop layout was inspected at 1000px. Screenshot retained locally at `.dev-team/documentation-workplace.png`.

The new role demonstrated actual project delivery: DOCUMENTED after owning only root `README.md` and new `CHANGELOG.md`. README now explains the eight roles, documentation ownership and completion flow, upgrade commands and cache/viewer restart limits. The detailed Unreleased changelog covers the new role, applicable documentation duties, evidence verdicts, workflow gates/re-review, reviewer authority, installation and live-office integration. It preserves unrelated existing README material and does not invent historical releases. The role checked local links, installer help, read-only source validation and diff whitespace; it clearly attributed suite results to independent QA rather than claiming to run them.

Final combined QA returned PASS for DOC-01 through DOC-05. QA independently checked all 16 managed files against installation (identical), current source/fixtures, README/changelog links and whitespace, and the corrected fixture's three supported and three rejected command cases. It reused its earlier passing suites against unchanged implementation and attributed Firefox/missing-evidence output accurately. README SHA256 `fe1dc731772b67965242c1743754b90c9f5f1ad677f7730ef96eba7c4f985924`; changelog SHA256 `4960e16705782ca737e34b5ed8df8d9b37d7363e1374edadc094800dbd18cfe5`.

Customer Rep returned ALIGNED on all five criteria against the original request and final artifacts/evidence. Process Reviewer returned VERIFIED, independently confirming all 16 installed files, frozen role hash, documentation/workflow/fixture consistency and clean whitespace. No corrective rewrite or feedback was needed. Completed gates: DOCUMENTED, final QA PASS, ALIGNED, VERIFIED. Observed metrics: 1/1 first-delivery acceptance, zero accuracy handbacks and zero observed post-QA customer defects; this single task establishes no performance trend.

The subsequent customer request for timing is new scope recorded separately in `tasks/005-workplace-timing/task.md`.
