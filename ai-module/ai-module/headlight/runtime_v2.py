"""Shadow-first live runtime for immutable HeadLight-v2 bundles."""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import requests
import torch

from .bundle_v2 import HeadlightV2Bundle, load_v2_checkpoint
from .features import BASE_FEATURES, MetricSample, PrometheusMetricCollector
from .models_v2 import build_headlight_v2_model
from .observability import content_sha256
from .policy_v2 import (
    HEADLIGHT_V2_FULL_CONTROLLER,
    CandidatePredictionV2,
    HeadlightPolicyV2,
    PolicyV2Config,
    PolicyV2Decision,
    PolicyV2Executor,
    ReplicaPlacementCandidateV2,
    ServiceRuntimeStateV2,
    calibrated_predictions_from_model_output,
)
from .profile import ServiceProfile
from .readiness import PendingAgeTracker
from .runtime import KubectlStateReader


class HeadlightV2Runtime:
    """Collect v1-compatible telemetry, assemble v2 tensors, and run Policy-v2."""

    def __init__(
        self,
        *,
        bundle: HeadlightV2Bundle,
        profile: ServiceProfile,
        model: torch.nn.Module,
        device: torch.device,
        collector: PrometheusMetricCollector,
        state_reader: KubectlStateReader,
        policy: HeadlightPolicyV2,
        action_handler_url: str,
        run_id: str,
        seed: int,
        shadow_mode: bool = True,
        action_log: str | Path | None = None,
        session: requests.Session | None = None,
    ) -> None:
        if tuple(bundle.model_config["node_order"]) != profile.node_order:
            raise ValueError("runtime service-profile node order differs from the v2 bundle")
        if tuple(profile.cluster_limits) != ("cluster2", "cluster3"):
            raise ValueError("HeadLight-v2 checkpoint expects cluster2,cluster3 placement order")
        if bundle.calibration.get("schema_version") != "headlight.calibration/identity-v1":
            raise ValueError("live v2 runtime supports only the frozen identity calibration contract")
        if bundle.calibration.get("calibrated") is not True:
            raise ValueError("v2 bundle must explicitly mark candidate outputs calibrated")
        self.bundle = bundle
        self.profile = profile
        self.model = model
        self.device = device
        self.collector = collector
        self.state_reader = state_reader
        self.policy = policy
        self.executor = PolicyV2Executor(policy, shadow_mode=shadow_mode)
        self.action_handler_url = action_handler_url
        self.run_id = run_id
        self.seed = int(seed)
        self.shadow_mode = bool(shadow_mode)
        self.session = session or requests.Session()
        self.lookback = int(bundle.model_config.get("lookback_steps", 24))
        self.interval = int(bundle.model_config["sampling_interval_seconds"])
        self.node_frames: deque[np.ndarray] = deque(maxlen=self.lookback)
        self.edge_frames: deque[np.ndarray] = deque(maxlen=self.lookback)
        self.last_action_at: dict[str, float] = {}
        self.pending_age_tracker = PendingAgeTracker()
        self.action_log = Path(action_log) if action_log else None
        if self.action_log:
            self.action_log.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_bundle(
        cls,
        bundle_path: str | Path,
        *,
        runtime_profile: ServiceProfile,
        prometheus_url: str,
        action_handler_url: str,
        policy_config: PolicyV2Config,
        run_id: str,
        seed: int,
        namespace: str | None = None,
        shadow_mode: bool = True,
        metric_diagnostics: bool = False,
        prometheus_clusters: tuple[str, ...] | None = None,
        cpu_rate_window: str = "90s",
        action_log: str | Path | None = None,
        device: torch.device | None = None,
    ) -> "HeadlightV2Runtime":
        if prometheus_clusters is None:
            raise ValueError(
                "Prometheus cluster mapping is required for live v2: set "
                "HEADLIGHT_V2_PROMETHEUS_CLUSTERS and provide one controller-reachable "
                "Prometheus URL per profile cluster"
            )
        collector = PrometheusMetricCollector(
            prometheus_url,
            runtime_profile,
            namespace=namespace or runtime_profile.namespace,
            forward_fill_seconds=30,
            diagnostic_logging=metric_diagnostics,
            cluster_names=prometheus_clusters,
            cpu_rate_window=cpu_rate_window,
            observed_zero_error_rate=True,
        )
        selected_device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        bundle = HeadlightV2Bundle.load(bundle_path, expected_model_type="headlight-v2")
        static = torch.tensor(bundle.adjacency["matrix"], dtype=torch.float32, device=selected_device)
        observed = np.asarray(bundle.adjacency["observed_mask"], dtype=bool)
        observed_tensor = torch.tensor(
            observed,
            dtype=torch.float32,
            device=selected_device,
        )
        model = build_headlight_v2_model(bundle.model_config, static, observed_tensor)
        model.load_state_dict(load_v2_checkpoint(bundle, selected_device), strict=True)
        model.eval()
        selected_namespace = namespace or runtime_profile.namespace
        return cls(
            bundle=bundle,
            profile=runtime_profile,
            model=model,
            device=selected_device,
            collector=collector,
            state_reader=KubectlStateReader(selected_namespace),
            policy=HeadlightPolicyV2(
                runtime_profile,
                controller_id=HEADLIGHT_V2_FULL_CONTROLLER,
                config=policy_config,
            ),
            action_handler_url=action_handler_url,
            run_id=run_id,
            seed=seed,
            shadow_mode=shadow_mode,
            action_log=action_log,
        )

    def _states(
        self,
        sample: MetricSample,
        raw_states: Mapping[str, Any],
    ) -> dict[str, ServiceRuntimeStateV2]:
        result: dict[str, ServiceRuntimeStateV2] = {}
        index = {name: BASE_FEATURES.index(name) for name in BASE_FEATURES}
        now = float(sample.timestamp)
        for node_index, node in enumerate(self.profile.nodes):
            raw = raw_states[node.name]
            desired = {cluster: int(raw.placements[cluster]) for cluster in self.profile.cluster_limits}
            ready = {cluster: int(raw.ready_replicas[cluster]) for cluster in self.profile.cluster_limits}
            pending = {cluster: max(0, desired[cluster] - ready[cluster]) for cluster in desired}
            pending_ages = self.pending_age_tracker.ages(node.name, pending, now)

            def metric(name: str) -> float | None:
                value = float(sample.values[node_index, index[name]])
                return value if math.isfinite(value) else None

            field_map = {
                "demand_rps": "request_rate",
                "cpu_utilization": "cpu_utilization",
                "p95_latency_ms": "p95_latency_ms",
                "error_rate": "error_rate",
            }
            missing = {
                target
                for target, source in field_map.items()
                if bool(sample.missing[node_index, index[source]])
            }
            stale = {
                target
                for target, source in field_map.items()
                if int(sample.ages_seconds[node_index, index[source]]) > 30
            }
            missing.add("queue_depth")
            result[node.name] = ServiceRuntimeStateV2(
                desired_replicas=desired,
                ready_replicas=ready,
                pending_replicas=pending,
                pending_age_seconds=pending_ages,
                demand_rps=metric("request_rate"),
                cpu_utilization=metric("cpu_utilization"),
                queue_depth=None,
                p95_latency_ms=metric("p95_latency_ms"),
                error_rate=metric("error_rate"),
                predictive_fresh=not bool(sample.stale_nodes[node_index]),
                missing_fields=frozenset(missing),
                stale_fields=frozenset(stale),
                time_since_last_action_seconds=(
                    now - self.last_action_at[node.name]
                    if node.name in self.last_action_at
                    else None
                ),
                exists=bool(raw.exists),
                cluster_request_rate=sample.cluster_values.get("request_rate", {}).get(node.name, {}),
                cluster_cpu_utilization=sample.cluster_values.get("cpu_utilization", {}).get(node.name, {}),
            )
        return result

    def _assemble_frames(
        self,
        sample: MetricSample,
        states: Mapping[str, ServiceRuntimeStateV2],
    ) -> tuple[np.ndarray, np.ndarray]:
        names = tuple(self.bundle.model_config["node_feature_names"])
        scales = np.asarray(self.bundle.feature_schema["node_feature_scales"], dtype=np.float32)
        node = np.zeros((len(self.profile.nodes), len(names)), dtype=np.float32)
        base_index = {name: BASE_FEATURES.index(name) for name in BASE_FEATURES}
        for i, service in enumerate(self.profile.node_order):
            state = states[service]
            values = {
                "request_rate": sample.values[i, base_index["request_rate"]],
                "cpu_usage_cores": sample.values[i, base_index["cpu_usage_cores"]],
                "cpu_utilization": sample.values[i, base_index["cpu_utilization"]],
                "mean_latency_ms": sample.values[i, base_index["mean_latency_ms"]],
                "p95_latency_ms": sample.values[i, base_index["p95_latency_ms"]],
                "error_rate": sample.values[i, base_index["error_rate"]],
                "desired_replicas": state.total_desired,
                "ready_replicas": sum(state.ready_replicas.values()),
                "pending_replicas": state.total_pending,
                "pending_age_seconds": max(state.pending_age_seconds.values(), default=0.0),
                "time_since_last_action_seconds": state.time_since_last_action_seconds or 0.0,
                "request_rate_missing": float("demand_rps" in state.missing_fields),
                "cpu_missing": float("cpu_utilization" in state.missing_fields),
                "latency_missing": float("p95_latency_ms" in state.missing_fields),
                "error_missing": float("error_rate" in state.missing_fields),
                "request_rate_stale": float("demand_rps" in state.stale_fields),
                "cpu_stale": float("cpu_utilization" in state.stale_fields),
                "latency_stale": float("p95_latency_ms" in state.stale_fields),
                "error_stale": float("error_rate" in state.stale_fields),
            }
            node[i] = [float(values[name]) if math.isfinite(float(values[name])) else 0.0 for name in names]
        node /= scales

        edge_names = tuple(self.bundle.model_config["edge_feature_names"])
        edge_scales = np.asarray(self.bundle.feature_schema["edge_feature_scales"], dtype=np.float32)
        adjacency = np.asarray(self.bundle.adjacency["matrix"], dtype=np.float32)
        observed = np.asarray(self.bundle.adjacency["observed_mask"], dtype=bool)
        edge = np.zeros((*adjacency.shape, len(edge_names)), dtype=np.float32)
        for source in range(len(self.profile.nodes)):
            for destination in range(len(self.profile.nodes)):
                source_rate = node[source, names.index("request_rate")] * scales[names.index("request_rate")]
                destination_state = states[self.profile.node_order[destination]]
                source_placement = states[self.profile.node_order[source]].desired_replicas
                destination_placement = destination_state.desired_replicas
                dominant_source = max(source_placement, key=source_placement.get)
                dominant_destination = max(destination_placement, key=destination_placement.get)
                values = {
                    "call_rate": source_rate * adjacency[source, destination],
                    "call_ratio": adjacency[source, destination],
                    "latency_ms": destination_state.p95_latency_ms or 0.0,
                    "error_rate": destination_state.error_rate or 0.0,
                    "cross_cluster": float(dominant_source != dominant_destination),
                    "missing": float(not observed[source, destination]),
                    "stale": float(not destination_state.predictive_fresh),
                }
                edge[source, destination] = [values[name] for name in edge_names]
        edge /= edge_scales
        return node, edge

    def append_observation(
        self,
        sample: MetricSample,
        raw_states: Mapping[str, Any],
    ) -> dict[str, ServiceRuntimeStateV2]:
        states = self._states(sample, raw_states)
        node, edge = self._assemble_frames(sample, states)
        self.node_frames.append(node)
        self.edge_frames.append(edge)
        return states

    def prime(self, node_window: np.ndarray, edge_window: np.ndarray) -> None:
        if node_window.shape[0] != self.lookback or edge_window.shape[0] != self.lookback:
            raise ValueError("v2 prime windows must match the bundle lookback")
        self.node_frames.clear()
        self.edge_frames.clear()
        self.node_frames.extend(np.asarray(node_window, dtype=np.float32))
        self.edge_frames.extend(np.asarray(edge_window, dtype=np.float32))

    def _scorer(self, states: Mapping[str, ServiceRuntimeStateV2]) -> Callable[..., Mapping[str, CandidatePredictionV2]]:
        node_window = torch.tensor(np.stack(self.node_frames)[None], dtype=torch.float32, device=self.device)
        edge_window = torch.tensor(np.stack(self.edge_frames)[None], dtype=torch.float32, device=self.device)
        node_index = {name: i for i, name in enumerate(self.profile.node_order)}
        clusters = tuple(self.profile.cluster_limits)

        def score(
            service_name: str,
            candidates: tuple[ReplicaPlacementCandidateV2, ...],
        ) -> Mapping[str, CandidatePredictionV2]:
            count = len(candidates)
            placement = np.zeros((1, count, len(self.profile.nodes), len(clusters)), dtype=np.float32)
            readiness = np.ones((1, count, len(self.profile.nodes), 2), dtype=np.float32)
            for c in range(count):
                for service, state in states.items():
                    i = node_index[service]
                    values = candidates[c].placement_dict() if service == service_name else state.desired_replicas
                    placement[0, c, i] = [values[cluster] for cluster in clusters]
                    total = max(1, sum(values.values()))
                    ready_total = min(total, sum(state.ready_replicas.values()))
                    readiness[0, c, i, 0] = ready_total / total
                    readiness[0, c, i, 1] = max(state.pending_age_seconds.values(), default=0.0)
                target = node_index[service_name]
                readiness[0, c, target, 0] = candidates[c].readiness.ready_fraction
                readiness[0, c, target, 1] = candidates[c].readiness.pending_age_seconds
            replicas = placement.sum(axis=-1)
            started = time.perf_counter()
            with torch.no_grad():
                output = self.model(
                    node_window,
                    edge_window,
                    torch.tensor(replicas, device=self.device),
                    torch.tensor(placement, device=self.device),
                    torch.tensor(readiness, device=self.device),
                )
            performance = dict(output["candidate_performance"])
            performance.update(
                calibrated=True,
                endpoint_names=list(self.bundle.model_config["endpoint_names"]),
                horizons_seconds=list(self.bundle.model_config["horizons_seconds"]),
            )
            predictions = calibrated_predictions_from_model_output(
                HEADLIGHT_V2_FULL_CONTROLLER,
                candidates,
                performance,
                expected_endpoint_names=tuple(self.bundle.model_config["endpoint_names"]),
                expected_horizons_seconds=tuple(self.bundle.model_config["horizons_seconds"]),
            )
            print(json.dumps({
                "event": "HEADLIGHT_V2_INFERENCE",
                "service": service_name,
                "candidate_count": count,
                "duration_ms": (time.perf_counter() - started) * 1000.0,
                "bundle_id": self.bundle.bundle_id,
            }, separators=(",", ":")), flush=True)
            return predictions

        return score

    def _actuate(self, decisions: tuple[PolicyV2Decision, ...]) -> None:
        placements = []
        node_by_name = {node.name: node for node in self.profile.scalable_nodes}
        for decision in decisions:
            node = node_by_name.get(decision.service)
            if node is None:
                continue
            previous = decision.previous_placement_dict
            for cluster, replicas in decision.desired_placement.items():
                if replicas == previous[cluster]:
                    continue
                placements.append({
                    "workload": {
                        "apiVersion": "apps/v1",
                        "kind": "Deployment",
                        "namespace": self.profile.namespace,
                        "name": node.workload,
                    },
                    "clusterName": cluster,
                    "replicas": replicas,
                })
        if not placements:
            return
        canonical = json.dumps(placements, sort_keys=True, separators=(",", ":"))
        response = self.session.post(
            self.action_handler_url,
            json=placements,
            headers={"Idempotency-Key": hashlib.sha256(canonical.encode()).hexdigest()},
            timeout=5.0,
        )
        response.raise_for_status()
        now = time.time()
        for decision in decisions:
            self.last_action_at[decision.service] = now

    def infer_states(
        self,
        states: Mapping[str, ServiceRuntimeStateV2],
        *,
        timestamp: float | None = None,
    ) -> dict[str, Any]:
        if len(self.node_frames) != self.lookback:
            return {"ready": False, "observations": len(self.node_frames), "lookback": self.lookback}
        recorded: list[PolicyV2Decision] = []
        started = time.perf_counter()
        result = self.executor.execute(
            states,
            self._scorer(states),
            recorder=recorded.append,
            actuator=self._actuate,
        )
        payload = {
            "event": "HEADLIGHT_V2_DECISION_INTERVAL",
            "timestamp": float(timestamp if timestamp is not None else time.time()),
            "run_id": self.run_id,
            "seed": self.seed,
            "bundle_id": self.bundle.bundle_id,
            "feature_schema_hash": content_sha256(self.bundle.feature_schema),
            "adjacency_hash": content_sha256(self.bundle.adjacency),
            "policy_id": self.policy.config.policy_id,
            "shadow_mode": self.shadow_mode,
            "actuator_called": result.actuator_called,
            "inference_duration_ms": (time.perf_counter() - started) * 1000.0,
            "decisions": [
                {
                    "service": decision.service,
                    "reason": decision.reason,
                    "changed": decision.changed,
                    "selected_candidate_id": decision.selected_candidate_id,
                    "desired_placement": decision.desired_placement,
                    "pending_replicas": dict(states[decision.service].pending_replicas),
                    "pending_age_seconds": dict(states[decision.service].pending_age_seconds),
                }
                for decision in result.decisions
            ],
        }
        if self.action_log:
            with self.action_log.open("a", encoding="utf-8") as handle:
                for decision in result.decisions:
                    handle.write(json.dumps({
                        "schema_version": "headlight.controller-action/v2",
                        "timestamp": payload["timestamp"],
                        "run_id": self.run_id,
                        "seed": self.seed,
                        "bundle_id": self.bundle.bundle_id,
                        "policy_id": self.policy.config.policy_id,
                        "service": decision.service,
                        "previous_replicas": decision.previous_placement_dict,
                        "desired_replicas": decision.desired_placement,
                        "policy_reason": decision.reason,
                        "changed": decision.changed,
                        "batch_successful": bool(
                            not decision.changed
                            or (not self.shadow_mode and result.actuator_called)
                        ),
                        "shadow_mode": self.shadow_mode,
                    }, sort_keys=True) + "\n")
        print(json.dumps(payload, separators=(",", ":")), flush=True)
        return {"ready": True, **payload}

    def run_once(self, timestamp: int | None = None) -> dict[str, Any]:
        sample = self.collector.collect(timestamp)
        raw_states = self.state_reader.read(self.profile)
        states = self.append_observation(sample, raw_states)
        return self.infer_states(states, timestamp=sample.timestamp)

    def run_forever(self) -> None:
        next_run = time.monotonic()
        while True:
            self.run_once()
            next_run += self.interval
            time.sleep(max(0.0, next_run - time.monotonic()))
