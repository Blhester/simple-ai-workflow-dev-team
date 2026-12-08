import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dev_team_installer", ROOT / "install.py")
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="dev-team-installer-test-")
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        self.source = self.base / "checkout with spaces"
        self.source.mkdir()
        shutil.copyfile(ROOT / "install.py", self.source / "install.py")
        shutil.copytree(ROOT / ".codex" / "agents", self.source / ".codex" / "agents")
        shutil.copytree(ROOT / ".agents" / "skills" / "dev-team", self.source / ".agents" / "skills" / "dev-team")
        self.home = self.base / "personal home"
        self.codex = self.home / ".codex"

    def run_install(self):
        return installer.install(self.source, self.home, self.codex)

    def managed_snapshot(self):
        if not self.home.exists():
            return {}
        return {
            str(path.relative_to(self.home)): path.read_bytes()
            for directory in [self.codex / "agents", self.home / ".agents" / "skills"]
            if directory.exists()
            for path in directory.rglob("*") if path.is_file()
        }

    def test_fresh_install_and_idempotent_reinstall(self):
        result = self.run_install()
        self.assertEqual(result["roles"], len(installer.REQUIRED_ROLES))
        self.assertTrue((self.codex / "agents/dev-team-documentation-specialist.toml").is_file())
        self.assertEqual(result["changed_files"], len(installer.source_files(self.source)[0]) + 1)
        metadata_path = self.home / ".agents/skills/dev-team/installation.json"
        metadata = json.loads(metadata_path.read_text())
        self.assertEqual(metadata["source_root"], str(self.source.resolve()))
        self.assertEqual(metadata["home"], str(self.home.resolve()))
        self.assertEqual(metadata["codex_home"], str(self.codex.resolve()))
        for relative, content in installer.source_files(self.source)[0]:
            destination = self.codex / relative if relative.parts[0] == "agents" else metadata_path.parent / Path(*relative.parts[1:])
            self.assertEqual(destination.read_bytes(), content)
        snapshot = self.managed_snapshot()
        repeated = self.run_install()
        self.assertEqual(repeated["changed_files"], 0)
        self.assertIsNone(repeated["backup"])
        self.assertEqual(snapshot, self.managed_snapshot())

    def test_update_backs_up_originals_and_preserves_unrelated_files(self):
        self.run_install()
        target = self.codex / "agents/dev-team-qa.toml"
        previous = target.read_bytes() + b"\n# Local customization\n"
        target.write_bytes(previous)
        unrelated = self.codex / "agents/other-team.toml"
        unrelated.write_text("unrelated")
        result = self.run_install()
        self.assertEqual(result["changed_files"], 1)
        backup = Path(result["backup"])
        manifest = json.loads((backup / "manifest.json").read_text())
        self.assertEqual(manifest["status"], "complete")
        self.assertEqual((backup / manifest["files"][0]["backup"]).read_bytes(), previous)
        self.assertEqual(unrelated.read_text(), "unrelated")

    def test_invalid_source_changes_no_installed_files(self):
        self.run_install()
        before = self.managed_snapshot()
        (self.source / ".codex/agents/dev-team-qa.toml").write_text("invalid = [")
        with self.assertRaises(ValueError):
            self.run_install()
        self.assertEqual(before, self.managed_snapshot())

    def test_missing_documentation_role_changes_no_installed_files(self):
        self.run_install()
        before = self.managed_snapshot()
        (self.source / ".codex/agents/dev-team-documentation-specialist.toml").unlink()
        with self.assertRaisesRegex(ValueError, "missing required roles.*dev-team-documentation-specialist"):
            self.run_install()
        self.assertEqual(before, self.managed_snapshot())

    def test_runtime_caches_are_excluded_and_workplace_is_installed(self):
        cache = self.source / ".agents/skills/dev-team/scripts/__pycache__"
        cache.mkdir(parents=True, exist_ok=True)
        (cache / "workplace.cpython-311.pyc").write_bytes(b"local cache")
        self.run_install()
        destination = self.home / ".agents/skills/dev-team"
        self.assertTrue((destination / "scripts/workplace.py").is_file())
        self.assertTrue((destination / "assets/workplace/index.html").is_file())
        self.assertFalse((destination / "scripts/__pycache__").exists())
        result = subprocess.run(
            [sys.executable, str(destination / "scripts/workplace.py"), "--project", str(self.source), "state"],
            cwd=self.base, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(json.loads(result.stdout)["workers"]), len(installer.REQUIRED_ROLES))
        self.assertEqual(self.run_install()["changed_files"], 0)

    def test_missing_workplace_asset_changes_no_installed_files(self):
        self.run_install()
        before = self.managed_snapshot()
        (self.source / ".agents/skills/dev-team/assets/workplace/workplace.js").unlink()
        with self.assertRaisesRegex(ValueError, "Workplace component is missing"):
            self.run_install()
        self.assertEqual(before, self.managed_snapshot())

    def test_missing_token_adapter_changes_no_installed_files(self):
        self.run_install()
        before = self.managed_snapshot()
        (self.source / ".agents/skills/dev-team/scripts/token_usage.py").unlink()
        with self.assertRaisesRegex(ValueError, "Workplace component is missing.*token_usage"):
            self.run_install()
        self.assertEqual(before, self.managed_snapshot())

    def test_write_failure_restores_original_installation(self):
        self.run_install()
        before = self.managed_snapshot()
        for name in ["dev-team-architect.toml", "dev-team-qa.toml"]:
            path = self.source / ".codex/agents" / name
            path.write_bytes(path.read_bytes() + b"\n# New source revision\n")
        original_write = installer.atomic_write
        failure_path = self.codex / "agents/dev-team-qa.toml"
        failed = False

        def fail_one_write(path, content, **kwargs):
            nonlocal failed
            if path == failure_path and not failed:
                failed = True
                raise OSError("Simulated write failure")
            original_write(path, content, **kwargs)

        with patch.object(installer, "atomic_write", side_effect=fail_one_write):
            with self.assertRaisesRegex(OSError, "Simulated write failure"):
                self.run_install()
        self.assertTrue(failed)
        self.assertEqual(before, self.managed_snapshot())
        statuses = [json.loads(path.read_text())["status"] for path in (self.codex / "dev-team/backups").glob("*/manifest.json")]
        self.assertIn("rolled_back", statuses)
        self.assertGreater(self.run_install()["changed_files"], 0)

    def test_failed_fresh_install_removes_created_managed_files(self):
        original_write = installer.atomic_write
        failure_path = self.codex / "agents/dev-team-qa.toml"

        def fail_write(path, content, **kwargs):
            if path == failure_path:
                raise OSError("Simulated first installation failure")
            original_write(path, content, **kwargs)

        with patch.object(installer, "atomic_write", side_effect=fail_write):
            with self.assertRaises(OSError):
                self.run_install()
        self.assertEqual(self.managed_snapshot(), {})
        self.assertFalse((self.codex / "dev-team-install.lock").exists())

    def test_moved_checkout_refreshes_source_location(self):
        self.run_install()
        relocated = self.base / "another checkout location"
        shutil.move(str(self.source), relocated)
        self.source = relocated
        result = self.run_install()
        self.assertEqual(result["changed_files"], 1)
        metadata = json.loads((self.home / ".agents/skills/dev-team/installation.json").read_text())
        self.assertEqual(metadata["source_root"], str(relocated.resolve()))

    def test_removed_source_resource_is_backed_up_and_retired(self):
        resource = self.source / ".agents/skills/dev-team/references/obsolete.md"
        resource.write_text("old guidance", encoding="utf-8")
        self.run_install()
        destination = self.home / ".agents/skills/dev-team/references/obsolete.md"
        resource.unlink()
        result = self.run_install()
        self.assertFalse(destination.exists())
        backup = Path(result["backup"])
        manifest = json.loads((backup / "manifest.json").read_text())
        retired = next(entry for entry in manifest["files"] if entry["destination"] == str(destination))
        self.assertIsNone(retired["after_sha256"])
        self.assertEqual((backup / retired["backup"]).read_text(), "old guidance")

    def test_modified_retired_resource_is_preserved(self):
        resource = self.source / ".agents/skills/dev-team/references/obsolete.md"
        resource.write_text("old guidance", encoding="utf-8")
        self.run_install()
        destination = self.home / ".agents/skills/dev-team/references/obsolete.md"
        destination.write_text("personal edits", encoding="utf-8")
        resource.unlink()
        result = self.run_install()
        self.assertEqual(destination.read_text(), "personal edits")
        self.assertIn(str(destination), result["preserved"])

    def test_edit_before_replacement_is_preserved(self):
        self.run_install()
        source = self.source / ".codex/agents/dev-team-qa.toml"
        source.write_bytes(source.read_bytes() + b"\n# Candidate update\n")
        target = self.codex / "agents/dev-team-qa.toml"
        concurrent_content = target.read_bytes() + b"\n# Concurrent personal edit\n"
        original_write = installer.atomic_write
        edited = False

        def edit_before_write(path, content, **kwargs):
            nonlocal edited
            if path == target and not edited:
                edited = True
                target.write_bytes(concurrent_content)
            original_write(path, content, **kwargs)

        with patch.object(installer, "atomic_write", side_effect=edit_before_write):
            with self.assertRaisesRegex(RuntimeError, "changed before replacement"):
                self.run_install()
        self.assertEqual(target.read_bytes(), concurrent_content)

    def test_cli_honors_environment_and_explicit_codex_home(self):
        environment = os.environ.copy()
        environment["CODEX_HOME"] = str(self.base / "environment codex")
        command = [sys.executable, str(self.source / "install.py"), "--home", str(self.home)]
        result = subprocess.run(command, cwd=self.base, env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((Path(environment["CODEX_HOME"]) / "agents/dev-team-qa.toml").is_file())
        explicit = self.base / "explicit codex"
        result = subprocess.run(command + ["--codex-home", str(explicit)], cwd=self.base, env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((explicit / "agents/dev-team-qa.toml").is_file())
        self.assertFalse((self.codex / "agents").exists())

    def test_installation_lock_prevents_concurrent_writes(self):
        self.codex.mkdir(parents=True)
        lock = self.codex / "dev-team-install.lock"
        lock.write_text("pid=existing-installer\n")
        with self.assertRaisesRegex(RuntimeError, "Installation lock exists"):
            self.run_install()
        self.assertEqual(self.managed_snapshot(), {})
        self.assertEqual(lock.read_text(), "pid=existing-installer\n")
        self.assertFalse((self.home / ".agents/dev-team-install.lock").exists())

    def test_source_checkout_cannot_be_installation_destination(self):
        before = (self.source / ".codex/agents/dev-team-qa.toml").read_bytes()
        with self.assertRaisesRegex(ValueError, "overwrite the source checkout"):
            installer.install(self.source, self.source, self.source / ".codex")
        self.assertEqual(before, (self.source / ".codex/agents/dev-team-qa.toml").read_bytes())

    def test_conflicting_destination_directory_changes_no_managed_files(self):
        self.run_install()
        path = self.home / ".agents/skills/dev-team/installation.json"
        path.unlink()
        path.mkdir()
        before = self.managed_snapshot()
        with self.assertRaisesRegex(ValueError, "not a regular file"):
            self.run_install()
        self.assertEqual(before, self.managed_snapshot())


if __name__ == "__main__":
    unittest.main()
