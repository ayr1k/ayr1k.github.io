"""Read-only second pass for receipt-less mirror staging. Never retires an entry."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from types import SimpleNamespace

from amber_sync import NAME, PRODUCTS, SHA, SyncError, confined, key, require
from retention import public, verified_tree

ENTRY = re.compile(r"[0-9a-f]{32}\Z")
STATE_FIELDS = {"schema", "records", "observations", "website", "release_failures", "restored_pins"}
SERVICES = ("amber-sync.service", "amber-web-build.service", "amber-web-install.service")


def regular(path, device=None):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and (device is None or info.st_dev == device), "UNSAFE_FILE")
    return info


def safe_directory(path, device):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_dev == device, "UNSAFE_DIRECTORY")


def identity(info):
    fields = (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns)
    return fields if os.name == "nt" else fields + (info.st_ctime_ns,)


def open_readonly(path):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    return os.fdopen(os.open(path, flags), "rb")


def read_json(path, limit):
    before = regular(path)
    require(before.st_size <= limit, "METADATA_TOO_LARGE")
    with open_readonly(path) as handle:
        require(identity(os.fstat(handle.fileno())) == identity(before), "METADATA_CHANGED")
        data = handle.read(limit + 1)
        require(identity(os.fstat(handle.fileno())) == identity(before) and len(data) == before.st_size,
                "METADATA_CHANGED")
    return json.loads(data)


def sha256(path, before):
    with open_readonly(path) as handle:
        require(identity(os.fstat(handle.fileno())) == identity(before), "FILE_CHANGED")
        result = hashlib.file_digest(handle, "sha256").hexdigest()
        require(identity(os.fstat(handle.fileno())) == identity(before), "FILE_CHANGED")
        return result


def workers_idle():
    for service in SERVICES:
        result = subprocess.run(["/usr/bin/systemctl", "show", "--property=ActiveState", "--value", service],
                                check=True, capture_output=True, text=True, timeout=5)
        require(result.stdout.strip() in {"inactive", "failed"}, "SERVICE_NOT_IDLE")


def transaction_metadata(config, engine):
    state = engine.state
    require(not (set(state) - STATE_FIELDS) and not state.get("release_failures"), "UNRESOLVED_STATE")
    require(all(row.get("status") in {"ready", "quarantined", "gc-released"}
                for row in state["records"].values()), "UNRESOLVED_RELEASE_TRANSACTION")
    require(set(state["observations"]) <= set(state["records"]), "ORPHANED_RELEASE_OBSERVATION")
    website = state.get("website") or {}
    require(not (set(website) - {"commit", "paused", "rollback"}), "UNKNOWN_WEBSITE_STATE")
    rollback = website.get("rollback")
    require(rollback is None or rollback.get("phase") == "complete", "UNRESOLVED_WEBSITE_TRANSACTION")
    status = read_json(confined(engine.root, "private/status.json"), 2 ** 20)
    references = [state, status]
    for path in sorted(confined(engine.root, "private/plans").iterdir()):
        require(re.fullmatch(r"[0-9a-f]{32}\.json", path.name), "UNRECOGNIZED_PLAN")
        plan = read_json(path, 2 ** 20)
        require(isinstance(plan, dict), "INVALID_PLAN")
        references.append(plan)
    requests = Path(config["builder_requests"])
    results = Path(config["builder_results"])
    require(requests.is_absolute() and requests.resolve(strict=True) == requests
            and results.is_absolute() and results.resolve(strict=True) == results,
            "UNSAFE_BUILDER_ROOT")
    request_path = confined(requests, "request.json")
    if request_path.exists():
        request = read_json(request_path, 2 ** 20)
        job = request.get("id")
        require(request.get("schema") == 2 and isinstance(job, str) and ENTRY.fullmatch(job),
                "INVALID_BUILD_REQUEST")
        result = read_json(confined(results, f"{job}/result.json"), 2 ** 20)
        require(result.get("schema") == 2 and result.get("id") == job
                and result.get("commit") == request.get("commit") and result.get("ok") is True,
                "UNRESOLVED_BUILD_REQUEST")
        references.extend((request, result))
    return json.dumps(references).lower()


def ready_records(state):
    for ident, row in state["records"].items():
        if row.get("status") != "ready":
            continue
        release = row["release"]
        product, version = row["product"], row["version"]
        key(version)
        require(product in PRODUCTS and ident == f"{product}/{version}"
                and release["product"] == product and release["version"] == version
                and release["repo"] == PRODUCTS[product]
                and state["observations"].get(ident) == release["identity"], "UNVERIFIED_READY_RECORD")
        assets = release["files"]
        require(isinstance(assets, dict) and assets and
                all(NAME.fullmatch(name) and type(a["size"]) is int and a["size"] > 0
                    and SHA.fullmatch(a["sha256"]) for name, a in assets.items()),
                "INVALID_READY_ASSET")
        yield ident, row


def classify(engine, stage, device, ready, references, verified):
    if not ENTRY.fullmatch(stage.name):
        return {"outcome": "keep_unrecognized_entry"}
    info = {"entry": stage.name}
    try:
        safe_directory(stage, device)
        paths = {path.name: (path, regular(path, device)) for path in stage.iterdir()}
        if not paths or not all(NAME.fullmatch(name) for name in paths):
            return {**info, "outcome": "keep_unknown_names"}
        possible = [(ident, row) for ident, row in ready
                    if all(name in row["release"]["files"] and row["release"]["files"][name]["size"] == item.st_size
                           for name, (_, item) in paths.items())]
        if not possible:
            return {**info, "outcome": "keep_no_single_ready_release"}
        hashes = {name: sha256(path, item) for name, (path, item) in paths.items()}
        matches = [(ident, row) for ident, row in possible
                   if all(row["release"]["files"][name]["sha256"] == sha for name, sha in hashes.items())]
        if len(matches) != 1:
            return {**info, "outcome": "keep_missing_or_ambiguous_match"}
        ident, row = matches[0]
        if ident not in verified:
            destination = public(engine, row)
            safe_directory(destination, device)
            for child in destination.iterdir():
                regular(child, device)
            verified_tree(destination, row["release"])
            verified.add(ident)
        info.update(release=ident, objects=len(paths))
        if references is None or stage.name in references:
            return {**info, "outcome": "keep_transaction_review_required"}
        return {**info, "outcome": "duplicate_for_operator_review"}
    except (OSError, ValueError, KeyError, TypeError, SyncError):
        return {**info, "outcome": "keep_inventory_requires_review"}


def audit(config):
    import fcntl
    root = Path(config["root"])
    require(root.is_absolute() and root.resolve(strict=True) == root, "UNSAFE_ROOT")
    lock = confined(root, "private/run.lock")
    with os.fdopen(os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        info = os.fstat(handle.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "INVALID_RUN_LOCK")
        try:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SyncError("ALREADY_RUNNING") from None
        workers_idle()
        private_state = confined(root, "private/state.json")
        state = read_json(private_state, 32 * 2 ** 20)
        require(isinstance(state, dict) and state.get("schema") == 1, "UNKNOWN_STATE_SCHEMA")
        engine = SimpleNamespace(root=root, state=state)
        ready = list(ready_records(state))
        try:
            references = transaction_metadata(config, engine)
            review = None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, SyncError) as error:
            references = None
            review = str(error) if isinstance(error, SyncError) else type(error).__name__
        staging = confined(root, "private/staging")
        device = root.stat().st_dev
        safe_directory(staging, device)
        verified = set()
        entries = [classify(engine, entry, device, ready, references, verified)
                   for entry in sorted(staging.iterdir())]
        return {"transaction_review": review, "entries": entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    try:
        config = read_json(args.config, 2 ** 20)
        print(json.dumps(audit(config), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, SyncError) as error:
        code = str(error) if isinstance(error, SyncError) else type(error).__name__
        print(json.dumps({"event": "secondary_staging_audit_blocked", "code": code}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
