---
name: dev-team
description: Coordinate the user's AI dev team on a scoped software change with named architecture, implementation, and independent QA subagents. Use when asked to use the dev team, delegate a feature or bug fix through these roles, or resume a dev-team task.
---

# Dev Team

Run the workflow in the target project's Codex session. The main chat coordinates. It owns the brief, dispatch, validation, task state, and final report. Explicitly delegate the relevant stages to `dev-team-architect`, `dev-team-implementer`, and `dev-team-qa`. If a required role is unavailable, report the missing role and actual verification status before treating the workflow as complete.

## Run a task

1. **Intake.** Read the target project's instructions and inspect the working tree. Capture the goal, observable acceptance criteria, and scope. Resolve routine details from the repo and record material assumptions. Record the initial changed and untracked paths so later scope checks can distinguish the team's work from existing edits.
2. **Plan.** Ask `dev-team-architect` for the approach, dependencies, assigned write paths, and checks for each criterion. Wait for the plan and verify that it covers the brief before handing it off.
3. **Implement.** Give `dev-team-implementer` the brief, relevant files, plan, and permitted write paths. Wait for the changed paths and check results. Inspect the resulting Git diff and status, including untracked paths, against the assignment and the initial state. Resolve discrepancies with the worker while preserving user edits.
4. **Verify.** Give `dev-team-qa` the acceptance criteria, current diff, and relevant checks. Ask for an independent PASS, FAIL, or BLOCKED verdict backed by evidence. Tie the verdict to the current implementation. A subsequent code change requires verification of the updated code.
5. **Close or route back.** On FAIL, send the reproducible findings to the Implementer for one focused correction round by default, then have QA verify the updated result. A temporary tool failure or timeout can be retried once when safe after checking for partial work. If a dependency is missing or the correction still fails, record the blocker and next action. Complete the task when all required criteria have passing evidence. Summarize the outcome, actual checks, and any material assumptions or unresolved findings.

Keep dependent stages in order. Parallelize genuinely independent work when the benefit is clear. Give concurrent writers disjoint paths or separate worktrees and review the combined change before final QA.

## Persist or resume a task

Use the project's existing issue or task documentation if available within the user's scope. For longer, interrupted, or explicitly resumable work without an existing destination, keep a single record at `tasks/<task-id>/task.md`. Short tasks can use the chat. Include the brief and criteria, technical plan and allowed paths, last completed stage, pending stage, attempt count, and check results or blockers. Update the record when a stage finishes or its next action changes.

On resume, read the task record and compare its checkpoint with the current files and diff. Continue from the first unfinished or invalidated stage. If implementation changed since recorded QA, rerun QA for the current change. If a worker was interrupted, inspect its partial work before retrying.
