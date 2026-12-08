# Automatically open the workplace

## Brief and criteria

The customer asks for the workplace to open automatically when invoking `$dev-team`, in a Codex app panel or the default browser from the terminal.

- AO-01. The coordinator uses the available native app-panel tool with the printed current-run URL and right placement in Codex desktop.
- AO-02. A known terminal session launches the default browser through `serve --run RUN_ID --open`.
- AO-03. The same project's verified viewer server is reused; stale or wrong-project registrations recover safely.
- AO-04. Opening targets the current run, respects an explicit opt-out, treats queued app opening as success, and provides browser/URL fallback when opening is unavailable.
- AO-05. The portable installation includes the updated launcher and workflow. Existing reporting and idle behavior continue to pass regression checks.

These criteria follow the exact current customer request and existing local-viewer behavior. Browser tab reuse follows OS/browser behavior. App opening is performed by the coordinator's native tool, not Python environment detection.

## Implementation and evidence

The project SQLite store now records a single viewer instance. Launchers serialize lookup and registration, validate loopback health, instance and project identity, and retain cleanup ownership. A stale owner cannot remove a replacement registration. The server accepts requests before attempting browser opening. Explicit run-scoped URLs prevent showing an old pinned run. The skill selects native app-panel opening by client capabilities or known terminal context and falls back without blocking development.

Initial 35 Python tests passed, including eight new launch/reuse/browser tests. Independent QA then exposed a startup scheduling gap: the registry was committed before the server thread started. Root moved serving and a positive health check inside the launch transaction before publication. The server now returns from acquisition already serving. A related Windows occupied-port check now prevents a second listener from sharing an explicit port. Two targeted regressions were added, and all 22 workplace tests passed.

This was one grouped verification handback before the recovery candidate. The default app/terminal criteria remain unchanged. Root requested native right-panel browser opening with the run-scoped URL. The app returned queued, which means the panel is scheduled for the chat when shown. After updating the personal installation, root restarted the task-owned viewer using the installed helper; its printed current-run URL was accepted by the native panel tool, and a repeated installed launch reused that same URL and exited. OS browser launching is tested with an isolated mocked opener, including failure fallback; no claim of actual terminal-browser UI execution is made.

Independent recovery QA returned PASS for AO-01 through AO-05. The original startup reproduction now reuses the already-serving owner, six cold CLI launchers converge on one healthy owner, stale-owner recovery succeeds, startup health failures leave no registration, and occupied explicit ports reject. Final verification passed 37 Python tests plus 23 Node UI/pilot tests. The installed source matched the reviewed helper and the next install changed zero files.

## Status

Complete. Run ID is `auto-open-workplace`. One verification handback was corrected and independently retested. No unresolved customer decisions or acceptance findings remain.
