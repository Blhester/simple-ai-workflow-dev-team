"""Install the reusable dev team for the current user using Python 3.11+."""

import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import uuid

try:
    import tomllib
except ModuleNotFoundError:
    sys.exit("The dev-team installer requires Python 3.11 or later.")


REQUIRED_ROLES = {
    "dev-team-architect", "dev-team-customer-rep", "dev-team-domain-specialist",
    "dev-team-evaluation-engineer", "dev-team-implementer", "dev-team-documentation-specialist",
    "dev-team-process-reviewer", "dev-team-qa",
}
UNCHECKED = object()


def digest(content):
    return hashlib.sha256(content).hexdigest() if content is not None else None


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def atomic_write(path, content, expected=UNCHECKED):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, staging_name = tempfile.mkstemp(prefix=".dev-team-", dir=path.parent)
    staging = Path(staging_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if expected is not UNCHECKED and read_destination(path) != expected:
            raise RuntimeError(f"Destination changed before replacement: {path}")
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)


def read_destination(path):
    if path.is_symlink():
        raise ValueError(f"Managed destination is a symbolic link: {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"Managed destination is not a regular file: {path}")
    return path.read_bytes() if path.exists() else None


@contextmanager
def installation_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = path.open("x", encoding="utf-8")
    except FileExistsError as error:
        raise RuntimeError(f"Installation lock exists at {path}. Check its process before removing a stale lock.") from error
    try:
        with stream:
            stream.write(f"pid={os.getpid()}\n")
        yield
    finally:
        path.unlink(missing_ok=True)


def source_files(source_root):
    agents = source_root / ".codex" / "agents"
    skill = source_root / ".agents" / "skills" / "dev-team"
    files = []
    names = set()
    for path in sorted(agents.glob("dev-team-*.toml")):
        if path.is_symlink():
            raise ValueError(f"Source agent is a symbolic link: {path}")
        content = path.read_bytes()
        role = tomllib.loads(content.decode("utf-8"))
        if role.get("name") != path.stem:
            raise ValueError(f"Agent name differs from filename: {path}")
        for field in ("name", "description", "developer_instructions"):
            if not isinstance(role.get(field), str) or not role[field].strip():
                raise ValueError(f"Missing agent field {field}: {path}")
        names.add(role["name"])
        files.append((Path("agents") / path.name, content))
    if not REQUIRED_ROLES.issubset(names):
        raise ValueError(f"Source is missing required roles: {sorted(REQUIRED_ROLES - names)}")

    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if len(parts) != 3 or parts[0].strip() or not re.search(r"^name: dev-team\s*$", parts[1], re.MULTILINE):
        raise ValueError("Invalid dev-team skill frontmatter")
    if not re.search(r"^description: \S.+$", parts[1], re.MULTILINE):
        raise ValueError("Skill description is missing")
    referenced = set(re.findall(r"`(dev-team-[a-z-]+)`", text))
    if not referenced.issubset(names):
        raise ValueError(f"Skill references missing roles: {sorted(referenced - names)}")
    if not (skill / "references" / "evaluations.md").is_file():
        raise ValueError("Evaluation procedure is missing")
    for required in ("scripts/workplace.py", "scripts/token_usage.py", "scripts/model_pricing.py", "assets/model-pricing.json",
                     "scripts/model_credits.py", "assets/model-credits.json",
                     "references/workplace.md", "assets/workplace/index.html",
                     "assets/workplace/workplace.css", "assets/workplace/workplace.js"):
        if not (skill / required).is_file():
            raise ValueError(f"Workplace component is missing: {required}")
    cases = json.loads((skill / "assets" / "evaluation-cases.json").read_text(encoding="utf-8"))["cases"]
    identifiers = [case["id"] for case in cases]
    if not cases or len(identifiers) != len(set(identifiers)):
        raise ValueError("Evaluation case IDs must be unique and nonempty")
    for case in cases:
        if not case["id"] or case["role"] not in names or not case["input"] or not case["required_outcomes"]:
            raise ValueError(f"Invalid evaluation case: {case}")
    for path in sorted(skill.rglob("*")):
        if "__pycache__" in path.relative_to(skill).parts or path.suffix in {".pyc", ".pyo"}:
            continue
        if path.is_symlink():
            raise ValueError(f"Source skill contains a symbolic link: {path}")
        if path.is_file() and path.relative_to(skill) != Path("installation.json"):
            files.append((Path("skill") / path.relative_to(skill), path.read_bytes()))
    return files, names


def installed_path(relative, codex_home, skill_destination):
    if relative.parts[0] == "agents":
        return codex_home / relative
    return skill_destination / Path(*relative.parts[1:])


def install(source_root, home, codex_home):
    source_root = source_root.expanduser().resolve()
    home = home.expanduser().resolve()
    codex_home = codex_home.expanduser().resolve()
    skill_destination = home / ".agents" / "skills" / "dev-team"
    files, names = source_files(source_root)
    targets = []
    inventory = {}
    for relative, content in files:
        destination = installed_path(relative, codex_home, skill_destination)
        targets.append((destination, content))
        inventory[relative.as_posix()] = digest(content)
    metadata_path = skill_destination / "installation.json"
    metadata = json_bytes({
        "schema_version": 1,
        "source_root": str(source_root),
        "home": str(home),
        "codex_home": str(codex_home),
        "skill_directory": str(skill_destination),
        "managed_files": inventory,
    })
    for destination, _ in targets + [(metadata_path, metadata)]:
        if destination.resolve().is_relative_to(source_root):
            raise ValueError(f"Installation would overwrite the source checkout: {destination}")

    lock_paths = {codex_home / "dev-team-install.lock", home / ".agents" / "dev-team-install.lock"}
    with ExitStack() as locks:
        for lock_path in sorted(lock_paths):
            locks.enter_context(installation_lock(lock_path))
        preserved = []
        previous_metadata = read_destination(metadata_path)
        if previous_metadata is not None:
            record = json.loads(previous_metadata)
            if not isinstance(record, dict):
                raise ValueError("Invalid installation record")
            # Ownership belongs to the recorded destination roots. A new root
            # gets a fresh inventory instead of deleting files at another root.
            if record.get("codex_home") == str(codex_home) and record.get("skill_directory") == str(skill_destination):
                previous_inventory = record.get("managed_files", {})
                if not isinstance(previous_inventory, dict):
                    raise ValueError("Invalid managed-file inventory")
                for key, old_hash in previous_inventory.items():
                    relative = PurePosixPath(key)
                    if (relative.is_absolute() or len(relative.parts) < 2
                            or relative.parts[0] not in {"agents", "skill"}
                            or ".." in relative.parts or "\\" in key or ":" in key
                            or not isinstance(old_hash, str) or not re.fullmatch(r"[a-f0-9]{64}", old_hash)):
                        raise ValueError(f"Invalid managed-file entry: {key}")
                    if key not in inventory:
                        destination = installed_path(relative, codex_home, skill_destination)
                        if destination.resolve().is_relative_to(source_root):
                            raise ValueError(f"Retired file overlaps source checkout: {destination}")
                        current = read_destination(destination)
                        if current is not None and digest(current) == old_hash:
                            targets.append((destination, None))
                        elif current is not None:
                            preserved.append(str(destination))
        # Publish ownership only after copies and retirements have completed,
        # so rerunning a terminated installation can still discover old files.
        targets.append((metadata_path, metadata))
        changes = []
        for destination, content in targets:
            previous = read_destination(destination)
            if previous != content:
                changes.append((destination, previous, content))
        if not changes:
            return {"changed_files": 0, "roles": len(names), "backup": None, "source_root": str(source_root), "preserved": preserved}

        revision = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        backup = codex_home / "dev-team" / "backups" / revision
        backup.mkdir(parents=True)
        manifest = {"source_root": str(source_root), "status": "prepared", "files": []}
        for index, (destination, previous, content) in enumerate(changes):
            backup_name = f"files/{index:04d}" if previous is not None else None
            if backup_name:
                atomic_write(backup / backup_name, previous)
            manifest["files"].append({
                "destination": str(destination), "before_sha256": digest(previous),
                "after_sha256": digest(content), "backup": backup_name, "installed": False,
            })
        manifest_path = backup / "manifest.json"
        atomic_write(manifest_path, json_bytes(manifest))
        attempted = []
        try:
            for index, (destination, previous, content) in enumerate(changes):
                if read_destination(destination) != previous:
                    raise RuntimeError(f"Destination changed during installation: {destination}")
                attempted.append((destination, previous, content))
                if content is None:
                    destination.unlink()
                else:
                    atomic_write(destination, content, expected=previous)
                if read_destination(destination) != content:
                    raise RuntimeError(f"Installed bytes did not match source: {destination}")
                manifest["files"][index]["installed"] = True
                atomic_write(manifest_path, json_bytes(manifest))
            for destination, content in targets:
                if read_destination(destination) != content:
                    raise RuntimeError(f"Final verification failed: {destination}")
            manifest["status"] = "complete"
            atomic_write(manifest_path, json_bytes(manifest))
        except BaseException:
            rollback_errors = []
            for destination, previous, content in reversed(attempted):
                try:
                    current = read_destination(destination)
                    if current == previous:
                        continue
                    if current != content:
                        raise RuntimeError(f"Concurrent change preserved at {destination}")
                    if previous is None:
                        destination.unlink()
                    else:
                        atomic_write(destination, previous, expected=content)
                except Exception as error:
                    rollback_errors.append(str(error))
            manifest["status"] = "rollback_incomplete" if rollback_errors else "rolled_back"
            manifest["rollback_errors"] = rollback_errors
            print(f"Installation failed. Recovery record: {manifest_path}", file=sys.stderr)
            try:
                atomic_write(manifest_path, json_bytes(manifest))
            except OSError as error:
                print(f"Could not update recovery record: {error}", file=sys.stderr)
            raise
        return {"changed_files": len(changes), "roles": len(names), "backup": str(backup), "source_root": str(source_root), "preserved": preserved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home(), help="Personal home directory (defaults to the current user's home)")
    parser.add_argument("--codex-home", type=Path, help="Agent destination root (defaults to CODEX_HOME, then <home>/.codex)")
    args = parser.parse_args()
    codex_home = args.codex_home or Path(os.environ.get("CODEX_HOME") or args.home / ".codex")
    try:
        result = install(Path(__file__).resolve().parent, args.home, codex_home)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        print(f"Dev-team installation failed: {error}", file=sys.stderr)
        return 1
    print(f"Verified {result['roles']} agents and the dev-team skill. Updated {result['changed_files']} files.")
    print(f"Source checkout: {result['source_root']}")
    if result["backup"]:
        print(f"Backup and installation record: {result['backup']}")
    for path in result["preserved"]:
        print(f"Preserved locally modified retired file: {path}")
    print("Start a fresh Codex chat and invoke $dev-team.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
