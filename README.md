# Portable AI Dev Team

Install Python 3.11 or later and a current Codex client on each computer. Clone or copy this entire checkout, including its hidden `.codex` and `.agents` directories.

```sh
git clone git@github.com:Blhester/simple-ai-workflow-dev-team.git
cd simple-ai-workflow-dev-team
```

From the checkout, run this on Windows.

```powershell
python install.py
```

On macOS or Linux, use the available Python 3.11+ command.

```sh
python3 install.py
```

The installer derives the source location from its own file, so it can also be launched from another working directory. It installs eight agents into `~/.codex/agents/` and the complete skill into `~/.agents/skills/dev-team/`. The `CODEX_HOME` environment variable changes the agent destination. An explicit `--codex-home` argument takes precedence.

For an isolated installation or another personal destination, pass paths explicitly.

```sh
python3 install.py --home "/path/to/test home" --codex-home "/path/to/test codex"
```

Start a fresh Codex chat in your application project and invoke `$dev-team`.

## Role handoffs

The workflow now requires an explicit, role-specific brief for each new assignment, including nested delegations. Where the spawning tool supports it, the coordinator sets `fork_turns: "none"` explicitly; an omitted option can inherit the whole chat. Each brief contains the relevant customer requirements and expected behavior, assigned scope, paths and findings already inspected, actual checks and their results with revision or working-tree freshness, precise remaining work, targeted evidence references and the expected return. Reported findings, verified facts, assumptions and unknowns stay distinct. Full conversations, previous model context and entire task records do not replace this brief.

Same-role, same-scope continuations receive a bounded update; a changed role, task or stale context requires a fresh assignment. Prior inspection helps focus the work while recipients still check relevant sources and freshness; QA retains applicable original customer evidence and independently verifies the expected behavior. If fresh context is unavailable, the coordinator discloses that limitation. This is workflow guidance rather than runtime enforcement, and it makes no measured savings claim. See the [handoff checklist](.agents/skills/dev-team/SKILL.md#role-specific-handoffs). To adopt the guidance in an existing installation, update the checkout, rerun the installer and start a fresh Codex chat.

## Role model and reasoning profile

The eight installed role definitions pin the following model and reasoning level:

| Roles | Model | Reasoning |
| --- | --- | --- |
| Customer Rep, Domain Specialist, Architect, Implementer, Documentation Specialist, Process Reviewer, Evaluation Engineer | `gpt-6-luna` | High |
| QA | `gpt-6.1-terra` | High |

Nested helpers use Luna/High by default; QA work uses Terra/High. The workflow does not automatically escalate to Sol or Astra, raise the reasoning level, or substitute another model on retries or fallback. If a configured model is unavailable, the coordinator reports the limitation.

The eight role files do not select the main coordinating chat's model. To start a new CLI chat with this profile, select Luna and High explicitly:

```sh
codex -m gpt-6-luna -c model_reasoning_effort='"high"'
```

In the Codex client, choose Luna and High before starting the chat. An already-running chat is not changed by installing the role files. To adopt updated role settings, update this checkout, rerun `python install.py` on Windows or `python3 install.py` on macOS/Linux, and start a fresh Codex chat. Installation confirms file synchronization, not active model uptake; use observed session metadata when confirming a role's active model and reasoning level. See the [budget profile instructions](.agents/skills/dev-team/SKILL.md#budget-model-profile).

## Documentation and completion

The team includes Customer Rep, Domain Specialist, Architect, Implementer, QA, Documentation Specialist, Process Reviewer, and Evaluation Engineer. The coordinator assigns each role its scope and keeps the task record current.

At feature completion, the Documentation Specialist reviews the actual implementation and complete change set, including relevant untracked files, against the request, decisions and verification evidence. It owns assigned changelog, README and related documentation paths; implementation defects go back to their responsible owner through the coordinator. It explains applicable additions, changes, fixes, removals and user impact, with current commands, options and migration steps where needed. It follows the project's changelog conventions, or creates `CHANGELOG.md` with an `Unreleased` section when none exists. Internal changes can leave accurate README files unchanged with an explicit no-impact assessment. Release, deployment and passing-test claims require evidence.

Implementation QA comes first, followed by documentation review and independent QA of the combined implementation and documentation. The Documentation Specialist returns `DOCUMENTED`, `NEEDS CHANGES` or `BLOCKED`. Closure requires current `DOCUMENTED`, final QA `PASS`, Customer Rep `ALIGNED` and Process Reviewer `VERIFIED` verdicts with all required criteria covered. A relevant implementation correction reopens affected documentation review and QA before alignment or closure. Documentation-only tasks proceed directly to documentation review and combined QA.

The Process Reviewer also assesses documentation accuracy and may revise the Documentation Specialist's instructions when a process finding supports an improvement, using the skill's existing validation, evaluation and installation procedure. See the [workflow skill](.agents/skills/dev-team/SKILL.md) for handoffs and [changelog](CHANGELOG.md) for unreleased changes.

## Live workplace

The team includes a local 2D office showing reported activity from all eight roles, including the Documentation Specialist. Working agents have lit monitors, gentle typing, and a speech bubble describing their current work. Inactive agents have dark monitors, no bubbles, and Zz. Stale and disconnected activity is labeled and displayed inactive.

Invoking `$dev-team` automatically opens the workplace in a right-side Codex app panel when the app tool is available, or in your default browser from a terminal. The workflow creates a task run, opens its run-specific URL, and supplies reporting identities to agents. Healthy viewer servers with matching loaded backend code are reused per project; stale or incompatible registrations recover automatically. Browser window/tab reuse follows your browser's behavior. You can explicitly ask to keep the viewer closed.

Each role reports actual starts, progress and stops. The coordinator also shares the local URL and closes assignments when agents return or wait for your input. Reports expire after 120 seconds without a fresh real observation. The page checks for updates around once per second. This shows reported work, rather than agent internals.

The selected feature shows **Elapsed time** from run creation to its first closure, including waiting and idle periods, and **Combined agent time**, the sum of all individual workers' reported active time in that run. Each worker's desk shows **Agent time** accumulated across its assignments, separately from other workers with the same role. Parallel work counts separately and can make combined agent time exceed elapsed time. For example, a 10-minute feature with A active for 3 minutes and B for 4 minutes shows 7 minutes combined, even when some work overlaps.

Worker time follows accepted start/progress reports until the next accepted report for that worker, 120-second lease expiry, run closure or the current snapshot, whichever comes first. Waiting, finished/failed periods and expired gaps do not count. A new assignment for the same worker ends its previous interval without double counting. These are measures of reported activity, not internal reasoning time, CPU use or billing.

Completed totals stay fixed across polling, reloads, workplace server restarts and run selection while the project's activity database is retained. Counters use confirmed server snapshots without advancing between polls; the display floors durations to whole seconds. When disconnected, the viewer freezes the last confirmed times and labels them stale while desks sleep; this does not record server-side idle. Unused role stations show zero. Detectably incomplete reporting history shows `Unavailable` for the affected worker and combined total, preserving known individual values and elapsed time. See the [workplace guide](.agents/skills/dev-team/references/workplace.md) for accounting and API details.

To open a viewer yourself, use the installed script from your application's directory. On Windows with the default installation location, run the following in PowerShell.

```powershell
python "$env:USERPROFILE/.agents/skills/dev-team/scripts/workplace.py" --project . serve --open
```

On macOS or Linux, run the following.

```sh
python3 "$HOME/.agents/skills/dev-team/scripts/workplace.py" --project . serve --open
```

The server binds to loopback and prints its URL. Keep the command running while viewing. Its bundled viewer assets require no external service or browser dependencies; obtaining current price quotes uses the official HTTPS source described below. The activity database lives in your project's `.dev-team/` directory, which should be locally ignored by Git. Different projects and task runs have separate activity. Multiple simultaneous workers sharing a role get their own desks. See the installed skill's `references/workplace.md` for reporting commands and lifecycle semantics.

## Task credits, USD and token estimates

The selected task shows **estimated credits at Standard Codex rates** as its primary consumption measure. This is a rate-card comparison, not a confirmed account debit, credit balance or subscription charge. The contributor table includes every ledger contributor, including the coordinator and contributors without an activity desk. Each row's desk amount repeats that row for convenience and is not an extra amount. The displayed total reconciles to displayed rows at six decimal places; any final rounding adjustment is shown explicitly. Partial, pending and unavailable contributors remain identified, and unknown amounts are not treated as zero.

Credit estimates use each response's exact observed model and the official [Standard credit rate card](https://learn.chatgpt.com/docs/pricing.md). Stored input is inclusive of cached input: for inclusive input `I`, cached input `C`, and output `O`, credits are `((I-C)*Ri + C*Rc + O*Ro) / 1,000,000`, using that model's uncached-input (`Ri`), cached-input (`Rc`) and output (`Ro`) rates. Reasoning is already included in output. Codex credits have no separate cache-write charge or long-context uplift. Unknown model, rates or token categories stay unpriced. A run's validated quote is pinned; later refreshes do not reprice it, and stale quotes are labeled.

The separate **Standard API-equivalent USD estimate** remains visible as a secondary comparison. It uses its own API pricing categories and provenance; it is not a conversion of credits and does not report the account's charge. USD and credit contributor totals each reconcile independently.

The dashboard also reports observed model and selected reasoning effort for owned work when recorded. It labels role-file fallbacks as configured, and distinguishes mixed or unavailable values. Configured defaults do not establish how historical work actually ran. Tokens remain visible as observed total, input, output and cached input; cached input is reused context already included in input, and reasoning is already included in output. Activity time is not token usage or billing.

The helper binds an actual coordinator turn at `run-start` and an actual executing worker turn at an accepted `start`. Each thread/turn has one owner across projects in that Codex home. Structured usage is filtered by both identities and deduplicated by response ID. Legacy cumulative records provide conservative partial samples. Use `run-start --no-usage-bind` when a coordinator turn spans tasks, and `start --no-usage-bind` for coordinator-relayed starts. Progress and idle never bind their caller. Leave uncertain identities unknown; a report's worker name is not proof of the caller's usage identity.

From the application project, substitute the installed script path for `WORKPLACE_SCRIPT` (use `python` in PowerShell):

```sh
python3 WORKPLACE_SCRIPT --project . usage-sync --run RUN_ID
python3 WORKPLACE_SCRIPT --project . usage --run RUN_ID --review-packet
```

The viewer's background collector imports usage; state/API reads use persisted evidence. Final records can arrive after worker idle or run closure, so reconcile again before calling totals final. The coordinator records verified outcomes with `usage-checkpoint --run RUN_ID --outcome progress|no-progress|blocked --evidence TEXT --handbacks N` and sends the review packet with acceptance results and grouped handback evidence to the Evaluation Engineer and Process Reviewer. Positive attributable consumption growth plus documented no-progress evidence flags review-needed. Consumption alone establishes neither waste nor a defect, and introduces no budget or automatic stop.

Credit pricing uses each actual response model and inclusive input-minus-cached, cached-input and output categories. The helper obtains rates from the official Codex credit rate card, attempts a bounded refresh at most once per UTC day when obtaining a quote, and labels stale validated fallback rates. Existing run quotes are not automatically repriced. Reviewer exports include the applied rates and category subtotals needed to recompute known credits, with unresolved portions. See the [token usage and pricing guide](.agents/skills/dev-team/references/token-usage.md) for binding, evidence limits, separate credit and API-dollar calculations, review commands and upgrade steps.

Activity, timing and per-run catalog quotes stay in the project database. Usage ownership, counters, models, response identities and collection cursors live separately at `<CODEX_HOME>/dev-team/token-usage.sqlite3`, with `~/.codex` as the default home. Raw prompts and raw session text are not retained there. Retain both stores to retain both histories; moving only a project does not move the device's usage ledger. Pricing refresh uses bounded HTTPS; the viewer assets and usage collection remain local.

## Updating and moving devices

Pull validated team changes into the checkout and rerun the installer. Reinstallation verifies files and backs up changed destinations. Identical installations produce no new backup. Existing files at managed team destinations are replaced after backup. The installation record tracks owned files. Files retired from the source are backed up and removed when their installed contents still match the previous inventory. Locally modified retired files are preserved and reported. Other agents and skills are preserved.

To adopt the Documentation Specialist in an existing installation, rerun the same installer command and start a fresh Codex chat. Installation updates the role files and workflow; active agents may retain cached instructions, so installation alone does not establish their uptake. Launch the updated installed workplace helper to select a compatible viewer.

For timing, token usage, credit estimates and USD comparisons on Linux or macOS, update the checkout and reinstall, then launch the updated installed helper from the application project. For a downloaded copy, replace the checkout with the updated copy, including hidden directories, before running the installer and skip `git pull` below. With the default installation location, use the following, substituting your paths and an existing run ID.

```sh
cd /path/to/simple-ai-workflow-dev-team
git pull
python3 install.py
cd /path/to/application-project
python3 "$HOME/.agents/skills/dev-team/scripts/workplace.py" --project . serve --run RUN_ID --open
```

If the run ID is unknown, omit `--run RUN_ID` and use the viewer's run picker. For a custom installation home, use that home's installed helper path. Pulling the checkout alone does not update the installed helper. The updated launcher checks the running backend's loaded revision and automatically starts a compatible server on a new default port when the registered viewer is incompatible, including older servers without a revision. A manual stop/restart is not required for this replacement. Open the newly printed URL if automatic opening is unavailable; an old tab is not automatically moved to the new server. The old process remains running and may be stopped separately. Retained activity and completed timings remain in the same project database. Timing uses the existing reporting commands; token binding adds the relay and mixed-turn opt-outs described above. Complete older histories can supply timing, while missing evidence is not reconstructed as work.

An older server may still show activity while omitting newer fields. Check the new URL's `/api/health` for `backend_revision`, and `/api/state?run=RUN_ID` for `run.elapsed_seconds`, `run.agent_work_seconds`, each worker's `work_seconds`, and top-level `token_usage`, `cost_usage` and `credit_usage`. The revision fingerprints the loaded workplace helper, token module, API pricing module and catalog, credit pricing module and bundled credit catalog; updating files does not change an existing process's identity. A replaced managed collector stops importing even though its old HTTP process can remain open. See the [workplace troubleshooting guide](.agents/skills/dev-team/references/workplace.md#updating-and-diagnosing-an-older-viewer) for details. Start a fresh Codex chat to load updated review instructions.

The generated `installation.json` beside the installed skill records this computer's source checkout, Codex home, and skill directory. The Process Reviewer uses this local record to find the editable source. If you move the checkout, rerun the installer from its new location. Install separately on each computer so each record points to its own checkout. Keep the checkout available for later role rewrites.

## Recovery and verification

Original files and a progress manifest are saved under `<codex-home>/dev-team/backups/<revision>/`. A recoverable write failure rolls back the files already attempted. A hard process termination can leave a partial installation. After confirming the earlier installer process has stopped, remove its stale `dev-team-install.lock` files at the Codex home and personal `.agents` directory and rerun installation to finish synchronization. Keep the original backup for recovery of pre-installation contents.

Pause edits to installed team files during installation. Locks coordinate installer processes, and byte checks detect intervening changes before replacement. Arbitrary editors operate outside those locks, so the final check and filesystem replacement still have a small race window.

The installer validates source role TOML, skill identity, role references, and evaluation cases before changing installed files. It checks installed bytes against source and prevents installing over the source checkout. Backups and the manifest identify originals, newly created files, and hashes for manual recovery when required.

Run installer regression checks from this checkout.

```sh
python3 -m unittest discover -s tests -v
```

The equipment pilot uses `node --test pilot/equipment-slug.test.cjs`.

The viewer's DOM-contract regressions use Node's built-in test runner and execute the actual browser script with isolated reporting fixtures.

```sh
node --test tests/workplace-ui.test.cjs
```

Browser appearance and motion behavior were additionally verified in Firefox on Windows, including 320px and 1000px widths, disconnected and expired activity, and reduced motion.
