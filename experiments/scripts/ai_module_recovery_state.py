"""Safe identity checks, optimistic scale mutations and durable recovery state."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import socket
import uuid


class SafetyError(Exception):
    """A safely reportable refusal. Never include command output or credentials."""


class ConflictError(SafetyError):
    pass


@dataclass(frozen=True)
class Target:
    context: str = "cluster3"
    namespace: str = "trainticket"
    deployment: str = "ai-module-v2"


@dataclass(frozen=True)
class TargetSnapshot:
    uid: str
    template_sha256: str
    original_replicas: int
    resource_version: str
    generation: int
    selector: dict
    images: dict
    container: str
    actuation: bool
    reactive_emergency: bool

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, value):
        try:
            result = cls(**value)
        except (TypeError, KeyError) as exc:
            raise SafetyError("invalid-journal-snapshot") from exc
        if (not result.uid or type(result.original_replicas) is not int or result.original_replicas <= 0
                or len(result.template_sha256) != 64 or not result.selector
                or type(result.actuation) is not bool or type(result.reactive_emergency) is not bool):
            raise SafetyError("invalid-journal-snapshot")
        return result


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def deployment_ready(deployment, count):
    meta, spec, status = deployment.get("metadata", {}), deployment.get("spec", {}), deployment.get("status", {})
    return (not meta.get("deletionTimestamp") and not spec.get("paused")
        and spec.get("replicas", 1) == count and count > 0
        and status.get("observedGeneration", 0) >= meta.get("generation", 1)
        and status.get("readyReplicas", 0) >= count and status.get("availableReplicas", 0) >= count)


def snapshot_target(deployment, pods):
    meta, spec = deployment.get("metadata", {}), deployment.get("spec", {})
    count = spec.get("replicas", 1)
    if type(count) is not int or not deployment_ready(deployment, count) or len(pods) != count:
        raise SafetyError("target-not-ready-or-ambiguous")
    selector = spec.get("selector", {}).get("matchLabels", {})
    if not selector or spec.get("selector", {}).get("matchExpressions"):
        raise SafetyError("target-selector-must-use-matchLabels")
    containers = spec.get("template", {}).get("spec", {}).get("containers", [])
    primary = [c for c in containers if c.get("name") in ("ai-module-v2", "ai-module")]
    if not primary and len(containers) == 1:
        primary = containers
    if len(primary) != 1:
        raise SafetyError("ambiguous-AI-container")
    c = primary[0]
    env = {e["name"]: e.get("value") for e in c.get("env", [])}
    disabled = env.get("HEADLIGHT_V2_DISABLE_REACTIVE_EMERGENCY")
    args = c.get("args", [])
    if disabled not in ("0", "1") or not isinstance(args, list):
        raise SafetyError("unknown-runtime-mode")
    images = {}
    for pod in pods:
        pm, status = pod.get("metadata", {}), pod.get("status", {})
        if (pm.get("deletionTimestamp") or status.get("phase") != "Running"
                or not all(pm.get("labels", {}).get(k) == v for k, v in selector.items())
                or not any(x.get("type") == "Ready" and x.get("status") == "True" for x in status.get("conditions", []))):
            raise SafetyError("target-pod-not-ready")
        statuses = status.get("containerStatuses", [])
        for container in containers:
            matches = [s for s in statuses if s.get("name") == container["name"]]
            if len(matches) != 1 or not matches[0].get("ready") or not matches[0].get("imageID"):
                raise SafetyError("missing-ready-container-identity")
            images.setdefault(container["name"], set()).add(matches[0]["imageID"])
    if not meta.get("uid") or not meta.get("resourceVersion"):
        raise SafetyError("missing-deployment-identity")
    return TargetSnapshot(meta["uid"], fingerprint(spec["template"]), count, meta["resourceVersion"],
        meta.get("generation", 1), selector, {k: sorted(v) for k, v in images.items()}, c["name"],
        "--enable-actuation" in args, disabled == "0")


def validate_current(current, saved):
    meta, spec = current.get("metadata", {}), current.get("spec", {})
    if (meta.get("uid") != saved.uid or meta.get("deletionTimestamp") or spec.get("paused")
            or fingerprint(spec.get("template", {})) != saved.template_sha256):
        raise SafetyError("target-identity-or-template-conflict")
    if spec.get("replicas", 1) not in (0, saved.original_replicas):
        raise SafetyError("replica-ownership-conflict")


def guarded_scale(io, target, saved, desired):
    if desired not in (0, saved.original_replicas):
        raise SafetyError("invalid-scale-count")
    for _ in range(3):
        current = io.read_deployment(target)
        validate_current(current, saved)
        count = current["spec"].get("replicas", 1)
        if count == desired:
            return current
        patch = [
            {"op": "test", "path": "/metadata/uid", "value": saved.uid},
            {"op": "test", "path": "/metadata/resourceVersion", "value": current["metadata"]["resourceVersion"]},
            {"op": "test", "path": "/spec/replicas", "value": count},
            {"op": "replace", "path": "/spec/replicas", "value": desired},
        ]
        try:
            return io.patch_deployment(target, patch)
        except ConflictError:
            continue
    raise SafetyError("scale-precondition-conflict")


def write_journal(path, payload):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, sort_keys=True, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)
    if os.name == "posix":
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def process_identity(pid):
    if os.name != "posix":
        return "current" if pid == os.getpid() else None
    try:
        # Fields after the final ')' start at stat field 3; starttime is field 22.
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except FileNotFoundError:
        return "dead"
    except (OSError, IndexError):
        return None


def boot_identity():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "unknown"


class TargetLock:
    def __init__(self, root, key, run_id, recover_run=None):
        self.path = Path(root) / hashlib.sha256(key.encode()).hexdigest()
        self.recover_run = recover_run
        self.owner = {"host": socket.gethostname(), "boot": boot_identity(), "pid": os.getpid(),
                      "start": process_identity(os.getpid()), "run_id": run_id, "token": uuid.uuid4().hex}
        self.handle = None

    def __enter__(self):
        self.path.mkdir(parents=True, exist_ok=True)
        self.handle = (self.path / "guard.lock").open("a+b")
        self.handle.seek(0, os.SEEK_END)
        if self.handle.tell() == 0:
            self.handle.write(b"0")
            self.handle.flush()
        self.handle.seek(0)
        try:
            if os.name == "posix":
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                import msvcrt
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            self.handle.close()
            raise SafetyError("target-locked-by-active-process") from exc
        try:
            return self._claim()
        except BaseException:
            self._unlock()
            raise

    def _claim(self):
        if (self.path / "owner.json").exists():
            try:
                previous = json.loads((self.path / "owner.json").read_text())
            except (OSError, ValueError):
                raise SafetyError("unverifiable-lock-owner") from None
            identity = process_identity(previous.get("pid", -1)) if previous.get("host") == self.owner["host"] else None
            proven_dead = (identity == "dead" or
                (previous.get("boot") not in (None, "unknown", self.owner["boot"]) and self.owner["boot"] != "unknown") or
                (identity is not None and identity != previous.get("start") and identity != "current"))
            if not (self.recover_run and previous.get("host") == self.owner["host"]
                    and previous.get("run_id") == self.recover_run and proven_dead):
                raise SafetyError("target-locked-by-live-or-unverifiable-owner")
            # Ownership is examined while holding the OS lock. Never unlink or
            # rename its inode: a waiter must always synchronize on the same file.
        write_journal(self.path / "owner.json", self.owner)
        return self

    def __exit__(self, *_):
        try:
            current = json.loads((self.path / "owner.json").read_text())
            if current.get("token") == self.owner["token"]:
                (self.path / "owner.json").unlink()
        except (OSError, ValueError):
            pass
        finally:
            self._unlock()

    def _unlock(self):
        if self.handle and not self.handle.closed:
            if os.name == "posix":
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            else:
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
