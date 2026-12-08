# Detect outdated workplace backends

## Brief and acceptance

Customer reported missing timings after updating Linux, then literal `undefined` displays, and confirmed the API lacks `run.elapsed_seconds`, `run.agent_work_seconds` and workers' `work_seconds`. Remote master `bdcaaf7` includes the implementation. Exact Linux installation and literal rendering remain unverified. Initial working tree was clean.

Customer Rep returned READY:

- UP-01: Updated installed launcher replaces a registered incompatible/pre-timing backend instead of reusing it.
- UP-02: Compatibility identifies loaded code; edits on disk do not change an old process's identity.
- UP-03: Compatible same-project reuse, concurrent-launcher serialization and project/run isolation remain correct.
- UP-04: Preserve persisted activity/completed timings and established timing fields, zero/null semantics and idle display.
- UP-05: Leave the old process running; use/open the new URL. Old-owner cleanup cannot delete the new registration. An occupied explicit port fails without publishing a broken viewer.
- UP-06: Document pull/download, installation, updated launcher and printed URL; qualify local reproduction versus the unverified Linux machine.

## Plan and checkpoint

Architect approved capturing a script fingerprint at module load, capturing it in each server health-handler closure, and requiring that revision during health validation. Preserve launch locking, readiness and ownership semantics; do not probe state under the SQLite launch transaction. Implementer owns only workplace Python and its tests. Documentation Specialist will own README/changelog/workplace reference after implementation QA. Coordinator owns this record and durable decisions.

Run `linux-timing-upgrade`; initial source viewer session 85422 at `http://127.0.0.1:65172/?run=linux-timing-upgrade`. Native opening returned queued. The next updated launch should replace that older process's registration without terminating it.

## Evidence

Coordinator reproduced the missing-fields upgrade failure in a labeled isolated project using actual backend `7484409`, current assets and current pre-fix launcher. The launcher reused exactly the old URL, and all three timing fields were absent. Harness retained at ignored `.dev-team/reproduce-backend-reuse.py`. The owned fixture process was terminated after the check. This establishes the compatibility defect, not the exact cause of literal `undefined` on the customer's machine.

Implementation is frozen pending independent QA: source SHA256 `d37b2883855b11937769430d7e444c1e33402fd9094b7459d1db7ea377839734`. Implementer reports 39 workplace tests passing, including real copied-script processes, changed files, legacy/mismatched revisions, concurrent replacement, registration ownership, occupied ports and preserved timing.

Independent implementation QA passed UP-01 through UP-05: 55 Python and 40 Node tests passed. Its actual legacy-process harness preserved a completed 60-second elapsed / 30-second worker and combined run, while moving the registration to a compatible new endpoint, retaining the old process, reusing the replacement and protecting registration ownership.

Documentation Specialist returned DOCUMENTED after updating README, changelog and workplace reference only. Current upgrade instructions launch the updated installed helper and open its newly printed URL; previous changelog content was retained, and token tracking is not represented as delivered.

The actual root launcher automatically selected `http://127.0.0.1:61599/?run=linux-timing-upgrade` (session 93834) while the older viewer remained running. The health response advertises the verified loaded revision. The prior completed timing run retained exactly 835.1559898853302 elapsed / 674.5937206745148 combined seconds and all per-worker fields. Native opening returned queued. Installation completed and immediate reinstall changed zero files; installed-helper launch reused the compatible source server.

Final combined QA returned PASS for UP-01 through UP-06, independently verifying all 16 managed source files match installed bytes, the runtime revision matches source, prior changelog content is preserved and diff whitespace is clean. Earlier 55 Python + 40 Node tests remain current against the unchanged backend. Rep returned ALIGNED on every criterion after inspecting source/docs against QA evidence. Exact Linux instance and literal `undefined` remain unverified.

Original customer sequence: “timings do not seem to be working on my linux box when I download the changes”; “I just see 'undefined' in each of the time slots”; “those fields do not exist when querying the api.” The supported fix addresses the independently reproduced incompatible-server reuse, without claiming remote-machine access. Role handles: `/root/upgrade_qa`, `/root/linux_timing_intake`, `/root/documentation_delivery`, `/root/upgrade_implementation` and `/root/upgrade_plan`.

Installer backup `C:/Users/benja/.codex/dev-team/backups/20261208T175245Z-0cf72760`; three updated files then zero on reinstall. Current installed helper and source viewer agree on the runtime revision. Process review remains pending. The token-tracker request is separate scope in task 007.

Classification: one grouped customer-reported compatibility issue after task 005 QA. Its original instructions required a manual server restart, so automatic replacement is an upgrade-recovery improvement, not a retrospectively established acceptance defect or accuracy handback. Exact Linux update steps remain unknown. Task 006 has no accuracy handbacks. The reviewer corrected the coordinator's initially overstrong proposed defect classification; the evidence and original requirements govern the metric.

Completed gates: Documentation DOCUMENTED, final QA PASS UP-01–06, Rep ALIGNED and Process Reviewer VERIFIED. Reviewer independently confirmed installed bytes/runtime/preserved timings; Architect and QA acknowledged the changed live-upgrade verification approach. Lesson L2 is recorded in the decision log. No role rewrite was warranted. Task006 first-delivery acceptance 1/1, zero accuracy handbacks; no performance trend inferred. Closed run `linux-timing-upgrade` after these gates. Token tracker remains separate unfinished work.
