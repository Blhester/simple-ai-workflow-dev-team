# AI Dev Team source workspace

The reusable agent definitions are in `.codex/agents/` and the workflow skill is in `.agents/skills/dev-team/`. Keep installation copies in sync when changing them. Files under `pilot/` exercise the team locally.

For a dev-team pilot, use `$dev-team` and delegate to its named roles. Keep pilot implementation changes under `pilot/` and record the checkpoint in the named task file. Run `node --test pilot/equipment-slug.test.cjs` from the repository root to verify the pilot.
