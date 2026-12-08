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

The installer derives the source location from its own file, so it can also be launched from another working directory. It installs seven agents into `~/.codex/agents/` and the complete skill into `~/.agents/skills/dev-team/`. The `CODEX_HOME` environment variable changes the agent destination. An explicit `--codex-home` argument takes precedence.

For an isolated installation or another personal destination, pass paths explicitly.

```sh
python3 install.py --home "/path/to/test home" --codex-home "/path/to/test codex"
```

Start a fresh Codex chat in your application project and invoke `$dev-team`.

## Live workplace

The team includes a local 2D office showing reported activity from all seven roles. Working agents have lit monitors, gentle typing, and a speech bubble describing their current work. Inactive agents have dark monitors, no bubbles, and Zz. Stale and disconnected activity is labeled and displayed inactive.

Invoking `$dev-team` automatically opens the workplace in a right-side Codex app panel when the app tool is available, or in your default browser from a terminal. The workflow creates a task run, opens its run-specific URL, and supplies reporting identities to agents. Healthy viewer servers are reused per project; stale registrations recover automatically. Browser window/tab reuse follows your browser's behavior. You can explicitly ask to keep the viewer closed.

Each role reports actual starts, progress and stops. The coordinator also shares the local URL and closes assignments when agents return or wait for your input. Reports expire after 120 seconds without a fresh real observation. The page checks for updates around once per second. This shows reported work, rather than agent internals.

To open a viewer yourself, use the installed script from your application's directory. On Windows with the default installation location, run the following in PowerShell.

```powershell
python "$env:USERPROFILE/.agents/skills/dev-team/scripts/workplace.py" --project . serve --open
```

On macOS or Linux, run the following.

```sh
python3 "$HOME/.agents/skills/dev-team/scripts/workplace.py" --project . serve --open
```

The server binds to loopback and prints its URL. Keep the command running while viewing. It serves bundled assets with no external service or browser dependencies. The activity database lives in your project's `.dev-team/` directory, which should be locally ignored by Git. Different projects and task runs have separate activity. Multiple simultaneous workers sharing a role get their own desks. See the installed skill's `references/workplace.md` for reporting commands and lifecycle semantics.

## Updating and moving devices

Pull validated team changes into the checkout and rerun the installer. Reinstallation verifies files and backs up changed destinations. Identical installations produce no new backup. Existing files at managed team destinations are replaced after backup. The installation record tracks owned files. Files retired from the source are backed up and removed when their installed contents still match the previous inventory. Locally modified retired files are preserved and reported. Other agents and skills are preserved.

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
