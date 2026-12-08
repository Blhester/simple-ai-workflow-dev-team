# Live workplace

Use `scripts/workplace.py` relative to the loaded dev-team skill. It needs Python 3.11+ and its bundled assets. Keep all commands bound to the actual application project directory. The SQLite database is stored at `<project>/.dev-team/workplace.sqlite3`. Keep `.dev-team/` out of version control using the project's normal local-ignore mechanism.

## Start a task and viewer

The coordinator creates one run at task intake and records its returned `run_id` in the task record. For example, from the application project use the actual installed script path in place of `WORKPLACE_SCRIPT`.

```sh
python WORKPLACE_SCRIPT --project . run-start --title "Add equipment slot validation"
python WORKPLACE_SCRIPT --project . serve
```

Keep the server command running in a background command session managed by the client. It prints a loopback URL. Show that URL to the user so the viewer can be opened. An existing viewer for the same project can select the new run. `serve --open` explicitly opens the default browser when requested. Development can continue if reporting or the viewer is unavailable; disclose that activity tracking is unavailable and use normal chat updates.

## Report actual work

For each dispatch the coordinator supplies the script path, project, run ID, worker ID, and a new assignment ID. Use an agent handle as worker ID, or another stable identifier unique to that agent within the run. Give concurrent agents distinct worker IDs even when their role is the same. Reuse a worker ID for a later assignment only with a new assignment ID. Resume after waiting with a new assignment as well.

The role reports its own start when it actually begins, meaningful progress during its work, and idle before returning, waiting for customer input, or stopping after a failure.

```sh
python WORKPLACE_SCRIPT --project . start --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --role dev-team-implementer --message "Implementing case-insensitive slot checks"
python WORKPLACE_SCRIPT --project . progress --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --message "Running the duplicate-name regression checks"
python WORKPLACE_SCRIPT --project . idle --run RUN_ID --worker WORKER_ID --assignment ASSIGNMENT_ID --reason finished
```

Use `--reason waiting` or `--reason failed` when appropriate. These metadata writes are permitted during otherwise read-only role assignments. Keep summaries short, truthful, and suitable for the user. Report current observable activity around once per minute during extended work, or at actual work boundaries. A renewed report can say that a specific command is still running when that was actually observed. Never run a synthetic keepalive merely to keep a worker animated. The coordinator can report idle after observing a role return, interruption, or failure, and can relay observed progress if the agent cannot run commands itself. Supply all the same identities. Polling or an agent being allocated is insufficient evidence to report work.

An active report expires after 120 seconds without a fresh actual observation. Expiry means no current reported activity, not verified completion. Each accepted event has a timestamp; view requests never refresh it. The browser polls about once per second and independently expires cached leases. On connection loss it sleeps the workers and identifies the connection problem outside their bubbles.

Use `--event-id` with the same value and content when retrying a specific event. Identical retries do not renew leases. Conflicting event reuse is rejected. Repeating a start for an already-known assignment cannot restart it. Late progress or completion from an old assignment cannot change a newer assignment. Progress after idle requires a new assignment. Finished runs reject new work.

When the task finishes or stops, the coordinator closes the run so all remaining workers sleep.

```sh
python WORKPLACE_SCRIPT --project . run-end --run RUN_ID
```

For troubleshooting, print the exact selected run's state.

```sh
python WORKPLACE_SCRIPT --project . state --run RUN_ID
```

## Meaning of the display

Only a currently working worker with a valid activity lease has a lit computer, typing movement, and a speech bubble. Unused, finished, waiting, failed, expired, and disconnected workers have dark computers, no bubbles, and Zz. Their small status labels distinguish those reasons. Worker timestamps describe their reports, not page refreshes. Seven role stations remain visible, and simultaneous workers sharing a role get separate desks. This is explicit reported activity, not inspection of internal reasoning or CPU usage. Role instructions and coordinator lifecycle cleanup provide the integration.
