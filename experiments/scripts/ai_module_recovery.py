#!/usr/bin/env python3
"""Qualify a bounded AI Deployment interruption and guarded restoration."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import argparse
import json
import math
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
import uuid

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.scripts import preflight_capture as preflight
from experiments.scripts.ai_module_recovery_state import (Target, TargetSnapshot, SafetyError, ConflictError,
    TargetLock, snapshot_target, guarded_scale, validate_current, write_journal, fingerprint)
from experiments.scripts.ai_module_recovery_observation import Observer, EvidenceWriter

ROOT = preflight.ROOT


@dataclass
class Options:
    output: Path
    config: dict = field(default_factory=lambda: {**preflight.load_config(None), "duration_seconds": 150})
    execute: bool = False
    target: Target = field(default_factory=Target)
    outage_seconds: float = 90
    shutdown_timeout: float = 120
    recovery_timeout: float = 480
    restore_from: Path | None = None
    lock_root: Path = field(default_factory=lambda: ROOT / ".cache/ai-module-recovery/locks")


class RecoveryIO(preflight.LiveIO):
    monotonic = staticmethod(time.monotonic)

    def _json(self, context, *args):
        try:
            result = subprocess.run(self.command(context) + list(args), capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SafetyError("kubectl-unavailable-or-timeout") from exc
        if result.returncode:
            error = result.stderr.lower()
            if "conflict" in error or "test failed" in error or "test operation" in error or "testing value" in error:
                raise ConflictError("scale-precondition-conflict")
            if "notfound" in error or "not found" in error or "doesn't have a resource type" in error:
                raise SafetyError("resource-absent")
            raise SafetyError("kubectl-" + preflight.classify_error(error))
        try:
            return json.loads(result.stdout)
        except ValueError as exc:
            raise SafetyError("invalid-kubernetes-json") from exc

    def read_deployment(self, target):
        return self._json(target.context, "get", "deployment", target.deployment, "-n", target.namespace, "-o", "json")

    def list_target_pods(self, target):
        dep = self.read_deployment(target)
        selector = dep.get("spec", {}).get("selector", {}).get("matchLabels", {})
        if not selector or dep["spec"]["selector"].get("matchExpressions"):
            raise SafetyError("unsupported-target-selector")
        expression = ",".join(f"{k}={v}" for k, v in sorted(selector.items()))
        return self._json(target.context, "get", "pods", "-n", target.namespace, "-l", expression, "-o", "json")["items"]

    def patch_deployment(self, target, patch):
        return self._json(target.context, "patch", "deployment", target.deployment, "-n", target.namespace,
                          "--type=json", "-p", json.dumps(patch), "-o", "json")

    def eligibility(self, target, dep, pods):
        replicasets = self._json(target.context, "get", "replicasets", "-n", target.namespace, "-o", "json")["items"]
        owners = {r["metadata"]["uid"] for r in replicasets if any(
            o.get("uid") == dep["metadata"]["uid"] and o.get("kind") == "Deployment"
            for o in r["metadata"].get("ownerReferences", []))}
        if any(not any(o.get("kind") == "ReplicaSet" and o.get("uid") in owners
            for o in p["metadata"].get("ownerReferences", [])) for p in pods):
            raise SafetyError("ambiguous-target-pod-ownership")
        hpas = self._json(target.context, "get", "hpa", "-n", target.namespace, "-o", "json")["items"]
        if any(h.get("spec", {}).get("scaleTargetRef", {}).get("name") == target.deployment for h in hpas):
            raise SafetyError("AI-target-has-HPA")
        try:
            scaled = self._json(target.context, "get", "scaledobjects.keda.sh", "-n", target.namespace, "-o", "json")["items"]
        except SafetyError as exc:
            if str(exc) != "resource-absent":
                raise
            scaled = []
        if any(s.get("spec", {}).get("scaleTargetRef", {}).get("name") == target.deployment for s in scaled):
            raise SafetyError("AI-target-has-KEDA")
        for context in preflight.PHYSICAL:
            inventory = self._json(context, "get", "pods", "-A", "-o", "json")["items"]
            if any("locust" in p["metadata"]["name"].lower() and p.get("status", {}).get("phase") in ("Pending", "Running")
                   for p in inventory):
                raise SafetyError("active-load-generator-detected")
        if os.name == "posix" and Path("/proc").exists():
            names = (b"run_experiment.py", b"run_seed102_103_campaign.py", b"run_threshold_evaluation_campaign.py")
            for folder in Path("/proc").iterdir():
                if not folder.name.isdigit() or folder.name == str(os.getpid()):
                    continue
                try:
                    args = (folder / "cmdline").read_bytes().split(b"\0")
                except OSError:
                    continue
                if any(a.rsplit(b"/", 1)[-1] in names for a in args):
                    raise SafetyError("active-campaign-process-detected")

    def runtime_logs(self, target, pod_name, container):
        try:
            result = subprocess.run(self.command(target.context) + ["logs", pod_name, "-n", target.namespace,
                "-c", container, "--timestamps=true", "--limit-bytes=8388609"],
                capture_output=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SafetyError("runtime-log-unavailable") from exc
        if result.returncode:
            raise SafetyError("runtime-log-unavailable")
        if len(result.stdout) > 8 * 1024 * 1024:
            raise SafetyError("runtime-log-byte-limit")
        return result.stdout.decode("utf-8", errors="replace")

    def preflight(self, output, config):
        return preflight.run_capture(output, config, preflight.LiveIO())


class Session:
    def __init__(self, options, io, operation="qualify"):
        self.options, self.io, self.operation = options, io, operation
        self.output = Path(options.output)
        self.writer = EvidenceWriter(self.output)
        self.run_id = uuid.uuid4().hex
        self.saved = None
        self.journal = {}
        self.observer = None
        self.checks = {}
        self.errors = []
        self.restoration_confirmed = None
        self.replica_restored = False
        self.cleaning = False
        self.worker = None
        self.worker_done = None
        self.worker_cancel = None
        self.restore_requested_at = None
        self.ready_at = None
        self.runtime_at = None
        self.git = preflight.git_state()

    def clock(self):
        return self.io.monotonic()

    def event(self, event, **details):
        self.writer.record("events", {"event": event, "timestamp": self.io.time(), **details}, essential=True)

    def observe(self, phase, tolerate=False):
        if self.observer is None:
            return
        try:
            self.observer.sample(phase)
        except (SafetyError, preflight.EvidenceError) as exc:
            self.errors.append(str(exc))
            self.checks["evidence-complete"] = False
            if not tolerate:
                raise

    def wait(self, predicate, phase, deadline, tolerate=False):
        while True:
            self.observe(phase, tolerate)
            if predicate():
                if self.clock() > deadline:
                    raise SafetyError(phase + "-deadline-exceeded")
                return
            if self.clock() >= deadline:
                raise SafetyError(phase + "-deadline-exceeded")
            self.io.sleep(min(self.options.config["interval_seconds"], deadline - self.clock()))

    def mutate(self, desired, phase, deadline):
        if self.worker is not None and self.worker.is_alive():
            raise SafetyError("previous-scale-outcome-unresolved")
        result = {}
        self.worker_done = threading.Event()
        self.worker_cancel = threading.Event()
        session = self

        def check_dispatch():
            if session.worker_cancel.is_set() or session.clock() >= deadline:
                raise SafetyError("scale-cancelled-before-dispatch")

        class JournalTransport:
            def read_deployment(self, target):
                check_dispatch()
                return session.io.read_deployment(target)

            def patch_deployment(self, target, patch):
                check_dispatch()
                rv = next(p["value"] for p in patch if p["path"] == "/metadata/resourceVersion")
                session.journal["last_mutation"] = {"desired": desired, "resource_version": rv,
                    "acknowledged": False, "requested_at": session.io.time()}
                if desired == 0:
                    session.journal["fault_attempted"] = True
                write_journal(session.output / "restoration-journal.json", session.journal)
                response = session.io.patch_deployment(target, patch)
                session.journal["last_mutation"]["acknowledged"] = True
                write_journal(session.output / "restoration-journal.json", session.journal)
                return response

        def work():
            try:
                result["value"] = guarded_scale(JournalTransport(), self.options.target, self.saved, desired)
            except BaseException as exc:
                result["error"] = exc
            finally:
                self.worker_done.set()

        self.event("scale-requested", desired=desired)
        self.worker = threading.Thread(target=work, daemon=False)
        self.worker.start()
        try:
            while not self.worker_done.wait(.01):
                self.observe(phase, tolerate=True)
                if self.clock() >= deadline:
                    raise SafetyError("scale-outcome-unresolved")
                self.io.sleep(min(self.options.config["interval_seconds"], deadline - self.clock()))
        finally:
            # Do not unwind the caller's TargetLock until no worker can issue
            # another request. Cancellation stops retries after the current
            # bounded transport call; draining waits for that call's outcome.
            self.drain_worker()
        if "error" in result:
            error = result["error"]
            if isinstance(error, (SafetyError, KeyboardInterrupt)):
                raise error
            raise SafetyError("mutation-transport-failed") from error
        self.event("scale-acknowledged", desired=desired)
        return result["value"]

    def drain_worker(self):
        if self.worker is None:
            return
        if self.worker_cancel is not None:
            self.worker_cancel.set()
        previous = self.cleaning
        self.cleaning = True
        next_observation = self.clock()
        try:
            while self.worker.is_alive():
                self.worker.join(.1)
                if self.worker.is_alive() and self.clock() >= next_observation:
                    try:
                        self.observe("cleanup", tolerate=True)
                    except BaseException as exc:
                        # Even a disk write failure must not release a lock
                        # while an in-flight mutation can still complete.
                        self.errors.append("worker-drain-observation-" + type(exc).__name__)
                    next_observation = self.clock() + self.options.config["interval_seconds"]
            self.worker.join()
        finally:
            try:
                self.worker.join()
            finally:
                self.cleaning = previous

    def stopped(self):
        current = self.io.read_deployment(self.options.target)
        validate_current(current, self.saved)
        return (current["spec"].get("replicas", 1) == 0 and current.get("status", {}).get("replicas", 0) == 0
                and not self.io.list_target_pods(self.options.target))

    def ready(self):
        current = self.io.read_deployment(self.options.target)
        validate_current(current, self.saved)
        if current["spec"].get("replicas", 1) != self.saved.original_replicas:
            return False
        self.replica_restored = True
        from experiments.scripts.ai_module_recovery_state import deployment_ready
        pods = self.io.list_target_pods(self.options.target)
        return (deployment_ready(current, self.saved.original_replicas) and len(pods) == self.saved.original_replicas
            and all(not p["metadata"].get("deletionTimestamp") and any(c.get("type") == "Ready" and c.get("status") == "True"
                for c in p.get("status", {}).get("conditions", [])) for p in pods))

    def restore(self, runtime=False):
        self.drain_worker()
        current = self.io.read_deployment(self.options.target)
        validate_current(current, self.saved)
        last = self.journal.get("last_mutation", {})
        if (last.get("desired") == 0 and not last.get("acknowledged")
                and current["spec"].get("replicas", 1) == self.saved.original_replicas
                and current["metadata"].get("resourceVersion") == last.get("resource_version")):
            raise SafetyError("timed-out-fault-cannot-be-proved-cancelled")
        self.restore_requested_at = self.restore_requested_at or self.io.time()
        deadline = self.clock() + self.options.recovery_timeout
        self.event("restoration-requested", original_replicas=self.saved.original_replicas)
        mutation_error = None
        try:
            self.mutate(self.saved.original_replicas, "startup" if runtime else "cleanup", deadline)
        except SafetyError as exc:
            mutation_error = exc
            if self.worker is not None and self.worker.is_alive():
                raise
        self.wait(self.ready, "startup" if runtime else "cleanup", deadline, tolerate=True)
        self.ready_at = self.ready_at or self.io.time()
        self.restoration_confirmed = True
        self.event("restoration-confirmed")
        self.journal["restoration_confirmed"] = True
        write_journal(self.output / "restoration-journal.json", self.journal)
        if mutation_error:
            self.errors.append(str(mutation_error))
        if runtime:
            def recovered():
                if not self.ready():
                    return False
                return self.observer.runtime_recovered(self.io.list_target_pods(self.options.target), self.restore_requested_at)
            self.wait(recovered, "startup", deadline)
            self.runtime_at = self.io.time()
            self.checks["runtime-recovery"] = True
            self.event("runtime-recovered")

    def hold(self, phase, duration):
        start, deadline = self.io.time(), self.clock() + duration
        self.event(phase + "-started")
        while True:
            self.observe(phase)
            if phase == "outage" and not self.stopped():
                raise SafetyError("AI-reappeared-during-outage")
            if phase == "recovered" and not self.ready():
                raise SafetyError("AI-readiness-lost-after-restoration")
            if self.clock() >= deadline:
                break
            self.io.sleep(min(self.options.config["interval_seconds"], deadline - self.clock()))
        result = self.observer.assess_window(phase, start, self.io.time())
        self.checks[phase + "-coverage"] = result["passed"]
        if not result["passed"]:
            raise SafetyError(phase + "-resource-coverage-failed")
        self.event(phase + "-completed")

    def finish(self, exit_code):
        self.checks["application-continuity"] = self.observer.continuity if self.observer else None
        if self.observer and not self.observer.evidence_complete:
            self.checks["evidence-complete"] = False
        summary = {"schema_version": "headlight.ai-module-recovery/v1", "operation": self.operation,
            "executed": self.options.execute, "qualification_passed": (exit_code == 0) if self.options.execute and self.operation == "qualify" else None,
            "restoration_confirmed": self.restoration_confirmed, "replica_restored": self.replica_restored,
            "exit_code": exit_code, "checks": self.checks, "errors": sorted(set(self.errors)), "run_id": self.run_id,
            "target": asdict(self.options.target), "restore_requested_at": self.restore_requested_at,
            "ready_at": self.ready_at, "runtime_at": self.runtime_at}
        provenance = {"git": self.git, "helper_sha256": {p.name: preflight.file_hash(p) for p in (
            Path(__file__), Path(__file__).with_name("ai_module_recovery_state.py"),
            Path(__file__).with_name("ai_module_recovery_observation.py"))},
            "configuration": self.options.config, "target": asdict(self.options.target),
            "saved": self.saved.to_dict() if self.saved else None,
            "source_journal_sha256": self.journal.get("source_journal_sha256")}
        for name, payload in (("summary.json", summary), ("provenance.json", provenance)):
            write_journal(self.output / name, payload)
        lines = ["# AI module interruption qualification", "", f"Operation: {self.operation}",
            f"Executed: {self.options.execute}", f"Qualification passed: {summary['qualification_passed']}",
            f"Restoration confirmed: {self.restoration_confirmed}", f"Exit code: {exit_code}", "",
            "This qualification is separate from measured load experiments. A dry-run is not live recovery evidence.",
            "", "## Checks", "", *[f"- {key}: {value}" for key, value in self.checks.items()], "",
            "## Errors and recovery", "", *[f"- {error}" for error in summary["errors"]]]
        if exit_code == 3:
            command = "bash experiments/scripts/qualify_ai_module_recovery.sh --restore-from " + shlex.quote(str(self.output)) + " --execute"
            lines += ["", "Restoration needs operator attention. Inspect the target UID/template before recovery.",
                f"Original desired replicas: {self.saved.original_replicas if self.saved else 'unknown'}", "", "```bash", command, "```"]
            print(f"RESTORATION_UNCONFIRMED target={self.options.target} recovery={command}", file=sys.stderr)
        lines += ["", "Expected AI absence during the verified outage is not zero resource usage.",
            "See events.jsonl, coverage.jsonl, runtime.jsonl and phase-tagged raw evidence.",
            "Old instance samples cannot establish replacement-instance coverage.",
            "Normal termination attempts restoration. SIGKILL, host failure or API loss can require explicit recovery.", ""]
        (self.output / "report.md").write_text("\n".join(lines), encoding="utf-8")
        files = sorted(p for p in self.output.rglob("*") if p.is_file() and p != self.output / "SHA256SUMS")
        (self.output / "SHA256SUMS").write_text("".join(f"{preflight.file_hash(p)}  {p.relative_to(self.output).as_posix()}\n" for p in files), encoding="utf-8")
        return exit_code


def _output(options):
    try:
        Path(options.output).mkdir(parents=True, exist_ok=False)
        return True
    except OSError:
        print("Output must be a new writable directory.", file=sys.stderr)
        return False


def _signals(session):
    previous = {}
    def stop(*_):
        if not session.cleaning:
            raise KeyboardInterrupt
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None:
            previous[sig] = signal.signal(sig, stop)
    return previous


def _lock_key(target):
    configs = os.environ.get("HEADLIGHT_KUBECONFIG") or os.environ.get("KUBECONFIG") or str(Path.home() / ".kube/config")
    return fingerprint({"kubeconfig": configs, "target": asdict(target)})


def run_qualification(options, io=None):
    if not _output(options):
        return 2
    io = io or RecoveryIO()
    session = Session(options, io)
    if not options.execute:
        session.event("dry-run-plan", phases=["baseline", "shutdown", "outage", "startup", "recovered", "final-preflight"])
        return session.finish(0)
    previous = _signals(session)
    code = 1
    try:
        with TargetLock(options.lock_root, _lock_key(options.target), session.run_id):
            try:
                dep = io.read_deployment(options.target)
                pods = io.list_target_pods(options.target)
                snapshot_target(dep, pods)
                io.eligibility(options.target, dep, pods)
                session.checks["eligibility"] = True
                baseline_code = io.preflight(session.output / "baseline", options.config)
                session.checks["baseline"] = baseline_code == 0
                if baseline_code:
                    raise SafetyError("baseline-readiness-failed")
                baseline = json.loads((session.output / "baseline/provenance.json").read_text())
                session.saved = snapshot_target(io.read_deployment(options.target), io.list_target_pods(options.target))
                io.eligibility(options.target, io.read_deployment(options.target), io.list_target_pods(options.target))
                session.observer = Observer(io, options.config, session.output, options.target, session.saved)
                session.observer.expected_identities = {k: baseline["checkout"][k] for k in ("bundle_id", "policy_sha256")}
                # Ensure the preflight selected this exact AI workload.
                selected = {p["metadata"]["uid"] for c, p in session.observer.capture.ai_pods if c == options.target.context}
                actual = {p["metadata"]["uid"] for p in io.list_target_pods(options.target)}
                if selected != actual or not selected:
                    raise SafetyError("preflight-and-fault-target-disagree")
                # Standalone preflight stays compatible. Qualify an additional
                # baseline window with this runner's lifetime-aware joins before
                # any mutation, rather than treating its pod-name join as proof.
                session.hold("baseline", max(options.config["duration_seconds"], 3 * session.observer.scrape_interval))
                session.journal = {"schema_version": "headlight.ai-module-restoration/v1", "run_id": session.run_id,
                    "target": asdict(options.target), "saved": session.saved.to_dict(), "fault_attempted": False,
                    "kubeconfig_source": "HEADLIGHT_KUBECONFIG" if os.environ.get("HEADLIGHT_KUBECONFIG") else "kubectl-default"}
                write_journal(session.output / "restoration-journal.json", session.journal)
                shutdown_deadline = session.clock() + options.shutdown_timeout
                session.mutate(0, "shutdown", shutdown_deadline)
                if not session.journal.get("fault_attempted"):
                    raise SafetyError("fault-not-injected-by-this-run")
                session.wait(session.stopped, "shutdown", shutdown_deadline)
                session.checks["fault-verified"] = True
                session.event("outage-confirmed")
                session.hold("outage", max(options.outage_seconds, 3 * session.observer.scrape_interval))
                session.restore(runtime=True)
                session.hold("recovered", max(options.config["duration_seconds"], 3 * session.observer.scrape_interval))
                final_code = io.preflight(session.output / "final-preflight", options.config)
                session.checks["final-preflight"] = final_code == 0
                if final_code or session.checks.get("evidence-complete") is False or not session.observer.continuity:
                    raise SafetyError("final-readiness-or-evidence-failed")
                code = 0
            except KeyboardInterrupt:
                session.errors.append("interrupted")
            except (SafetyError, preflight.EvidenceError) as exc:
                session.errors.append(str(exc))
            except Exception as exc:
                session.errors.append("unexpected-" + type(exc).__name__)
            finally:
                session.cleaning = True
                session.drain_worker()
                if session.journal.get("fault_attempted"):
                    try:
                        session.restore(runtime=False)
                    except (SafetyError, preflight.EvidenceError) as exc:
                        session.restoration_confirmed = False
                        session.errors.append(str(exc))
                        code = 3
                    except Exception as exc:
                        session.restoration_confirmed = False
                        session.errors.append("restoration-" + type(exc).__name__)
                        code = 3
    except (SafetyError, KeyboardInterrupt) as exc:
        session.errors.append(str(exc) or "interrupted")
    finally:
        try:
            io.close()
        except Exception:
            session.errors.append("owned-forward-cleanup-failed")
            if code == 0:
                code = 1
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    return session.finish(code)


def run_restore(options, io=None):
    if not _output(options):
        return 2
    io = io or RecoveryIO()
    session = Session(options, io, "restore")
    previous = {}
    code = 3
    try:
        source = Path(options.restore_from) / "restoration-journal.json"
        journal = json.loads(source.read_text(encoding="utf-8"))
        session.saved = TargetSnapshot.from_dict(journal["saved"])
        options.target = Target(**journal["target"])
        if options.target.context not in preflight.PHYSICAL or not journal.get("run_id"):
            raise ValueError("invalid-recovery-target")
        session.journal = {**journal, "source_journal_sha256": preflight.file_hash(source)}
        if not options.execute:
            session.event("recovery-dry-run", target=asdict(options.target), original_replicas=session.saved.original_replicas)
            return session.finish(0)
        previous = _signals(session)
        session.cleaning = True
        with TargetLock(options.lock_root, _lock_key(options.target), session.run_id, recover_run=journal["run_id"]):
            session.restore(runtime=False)
            code = 0
    except (OSError, ValueError, KeyError, TypeError):
        session.errors.append("invalid-restoration-journal")
        code = 2
    except (SafetyError, preflight.EvidenceError) as exc:
        session.errors.append(str(exc))
        session.restoration_confirmed = False
    finally:
        io.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    return session.finish(code)


def default_output():
    return Path("results/ai-module-recovery") / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:10])


def validate_target(target):
    if target.context not in preflight.PHYSICAL:
        raise ValueError("target context must name a known physical cluster")
    for value in (target.namespace, target.deployment):
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", value):
            raise ValueError("invalid target namespace or deployment")


def main(argv=None):
    parser = preflight.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="permit live qualification or explicit restoration")
    parser.add_argument("--config", type=Path, help="existing preflight JSON configuration")
    parser.add_argument("--output", type=Path, help="new output directory")
    parser.add_argument("--context")
    parser.add_argument("--namespace")
    parser.add_argument("--deployment")
    parser.add_argument("--outage-seconds", type=float, default=90)
    parser.add_argument("--shutdown-timeout", type=float, default=120)
    parser.add_argument("--recovery-timeout", type=float, default=480)
    parser.add_argument("--restore-from", type=Path, help="interrupted output directory containing a restoration journal")
    args = None
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown:
            raise ValueError("unknown arguments")
        config = preflight.load_config(args.config)
        supplied = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
        if "duration_seconds" not in supplied:
            config["duration_seconds"] = 150
        for name, limit in (("outage_seconds", 300), ("shutdown_timeout", 120), ("recovery_timeout", 900)):
            value = getattr(args, name)
            if not math.isfinite(value) or not 0 < value <= limit:
                raise ValueError(f"{name} must be positive and at most {limit}")
        selector = config["components"].get("ai-module", {})
        target = Target(args.context or selector.get("context", "cluster3"),
                        args.namespace or selector.get("namespace", config["namespace"]), args.deployment or "ai-module-v2")
        validate_target(target)
        if args.restore_from and any((args.context, args.namespace, args.deployment)):
            raise ValueError("explicit recovery uses the journal target, not target overrides")
        if selector and (target.context != selector["context"] or target.namespace != selector["namespace"]):
            raise ValueError("target disagrees with preflight AI selector")
        options = Options(output=args.output or default_output(), config=config, execute=args.execute,
            target=target, outage_seconds=args.outage_seconds, shutdown_timeout=args.shutdown_timeout,
            recovery_timeout=args.recovery_timeout, restore_from=args.restore_from)
    except (ValueError, OSError) as exc:
        output = args.output if args and args.output else default_output()
        options = Options(output=output)
        if not _output(options):
            return 2
        session = Session(options, RecoveryIO())
        session.errors.append("invalid-arguments-or-configuration")
        code = session.finish(2)
        print(f"Invalid arguments/configuration. Report: {output / 'report.md'}", file=sys.stderr)
        return code
    code = run_restore(options) if options.restore_from else run_qualification(options)
    print(f"AI_MODULE_RECOVERY exit={code} operation={'restore' if options.restore_from else 'qualify'} "
          f"executed={str(options.execute).lower()} output={options.output}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
