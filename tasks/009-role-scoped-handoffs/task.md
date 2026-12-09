# Role-specific handoffs

Customer request: inspect current handoff instructions; agents should receive only role-relevant context, specific prior inspection findings and precise remaining work.

Relevant original wording: “what is the current instruction set for hand-offs hopefully they are not handing off the entire problem and last context to each agent. If so we should specify the hand-off should only be role relevant with specific instructions on what has already been inspected and what should be done.”

Initial working tree clean at ce4b478. Scope: central workflow skill and a focused handoff reference, affected README/changelog, this record and decision. No model selections, role TOML rewrites, runtime behavior or reporting changes. Existing skill already prefers fresh scoped contexts, but does not require explicit fresh spawning or a concrete inspected/remaining-work packet.

Read-only historical audit of this coordinator's actual spawn arguments found 14 earlier calls with fork_turns omitted (tool default inherits all) and 41 explicit none calls, including current intake. These counts span the chat history, not solely today. The latest prior cost-feature roles all used none. Audit retained only counts and task identifiers, not prompts. We cannot attribute a measured savings to this change.

Proposed delivery: require explicit fresh context for each new assignment where supported, with relevant customer evidence/criteria, prior inspected artifacts/findings and freshness, remaining steps/ownership, unresolved questions and expected result. Provide paths and selected evidence instead of inline full history. Reuse only a same-role same-scope thread with a bounded delta; reopen fresh when stale or cross-task. Preserve original-source requirements and independent QA rechecks. Intake and final delivery gates pending.

## Requirements and implementation

Customer Rep READY, no material questions. H-01 accurately distinguish existing preference from observed dispatch; H-02 role goal/customer criteria/write ownership/remaining work/expected return; H-03 inspected paths/findings/actual checks/freshness; H-04 exclude unrelated/full-context dumps while retaining material source requirements; H-05 preserve necessary inspection and independent QA; H-06 synchronize installed copies.

The coordinator updated only the central skill handoff section and decision D8. A separate reference was unnecessary: the compact packet checklist lives in the skill where dispatch already occurs, avoiding an extra file or repeated role instructions. No role TOML, model or runtime changes are needed. Documentation-only delivery follows documentation review and combined QA directly; no runtime tests are added for prose. Existing acceptance and process gates remain intact. Documentation, QA, installation, alignment and process review pending.

## Validation and installation checkpoint

Skill Creator quick_validate.py returned Skill is valid. The installer verified all eight roles and the skill, updating two files (skill and installation record) with backup C:/Users/benja/.codex/dev-team/backups/20261209T124310Z-641fd5fb. A second install updated zero files. Independent coordinator comparison found all20managed source/installed files byte-identical. No role TOML definitions changed. git diff --check passed. README/changelog documentation review and final combined QA remain pending; runtime tests are not applicable to this prose-only change.

## Documentation

Documentation Specialist returned DOCUMENTED after inspecting the scoped working-tree diff and relevant guide references. It changed only README.md and CHANGELOG.md, preserving all previous lines in order. Coverage includes fresh spawning, role-relevant requirements, inspected findings/checks/freshness, remaining work, bounded continuations, QA independence and installation adoption. Link/heading checks and diff --check passed. No other README needs an update; reporting/evaluation/runtime interfaces are unchanged. Current skill SHA256 ADDF46DCE876EFD7C42D79F386FFFF9BA33F947518E23858782BE8F94C666553. Final combined QA is in progress.

## Final combined QA

Independent QA returned PASS for H-01–H-06 on the current prose-only change. It reviewed the complete scoped diff, checked all 20 managed source/installed files and inventory hashes, verified links/anchors and preserved baseline lines, and evaluated its actual fresh-context handoff against the packet requirements. Skill hash matches the documented candidate. All final checks exited zero; one initial baseline-preservation check used the wrong Windows decoding, then passed with explicit UTF-8. This was a check issue, not a product defect or accuracy handback. Existing runtime suites were not rerun because no runtime code changed.

Actual spawn arguments for intake/docs/QA are recorded locally in .dev-team/handoff-dispatch-evidence.json, each explicitly fork_turns none. This demonstrates these dispatches, not guaranteed enforcement of every future agent action or measured savings. Alignment and process review pending.

## Alignment

Customer Rep returned ALIGNED on H-01–H-06 after inspecting the current scoped diff, documentation, D8 and final QA. The compact inline checklist satisfies the request without another reference file. No material requirement mismatch or open customer decision remains. Same-role alignment resumed with a bounded delta; new roles were spawned with explicit fresh context. This is internal alignment, not a claim of customer acceptance. Process review remains pending.

Final gate sources: /root/handoff_docs returned DOCUMENTED; /root/handoff_qa returned PASS for H-01–H-06; /root/handoff_intake returned ALIGNED for H-01–H-06. Coordinator observed their actual tool-return messages and relayed relevant verdict/check evidence to the Process Reviewer; these are distinguished from its independently repeated checks. The Reviewer requested the exact relevant customer wording and gate sources, which were supplied as a bounded evidence follow-up rather than a full conversation dump.

## Completed delivery

Process Reviewer returned VERIFIED on H-01–H-06, independently checking all 20 managed source/installed files and inventory hashes, the current skill hash, diff whitespace and preservation of baseline documentation. It inspected three recorded explicit-fresh dispatches and the relevant usage packet, distinguishing actual artifact checks from relayed role verdicts. No corrective feedback, role rewrite or performance comparison is warranted. Domain/architecture/implementation/evaluation roles were unnecessary for this narrow prose-only change; the coordinator handled the central contract.

All delivery gates are current: Documentation DOCUMENTED, final QA PASS, Rep ALIGNED and Process VERIFIED. First-delivery acceptance 1/1, grouped accuracy handbacks 0. This is internal workflow acceptance; customer acceptance and a post-QA user-defect rate are not yet established. No runtime enforcement or measured credit/token reduction is claimed.

Run closed as finished; checkpoint 9 records progress and signal none. Locally retained completion packet has 8857667 observed tokens with partial coverage; delayed final records can still reconcile. Source and installation remain synchronized. Fresh chats load the updated workflow; active-client cached instruction uptake is not guaranteed by installation alone. Validated source and records are prepared for the authorized repository push; remote commit equality is checked and reported in the delivery message.
