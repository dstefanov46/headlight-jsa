"""Matched LSTM reuses v2 telemetry and live policy safety machinery."""
from pathlib import Path
import json
import time
import numpy as np
import torch
from .runtime_v2 import HeadlightV2Runtime
from .bundle_lstm_matched import MatchedLSTMBundle
from .policy_v2 import HeadlightPolicyV2, enumerate_feasible_candidates
from .features import PrometheusMetricCollector
from .runtime import KubectlStateReader

class MatchedLSTMPolicy(HeadlightPolicyV2):
    """Preflight all predictions before allowing emergency or model actions."""
    def _evaluate_service(self, service_name, state, scorer, *, evaluate_emergency=True):
        node=self.profile.node(service_name)
        if not node.scalable:
            return super()._evaluate_service(service_name,state,scorer,evaluate_emergency=evaluate_emergency)
        enumeration=enumerate_feasible_candidates(self.profile,service_name,state,max_candidates=self.config.max_candidates_per_service)
        reason=None; predictions={}
        if not state.predictive_fresh or any(not state.is_fresh(name) for name in ('demand_rps','cpu_utilization','p95_latency_ms','error_rate')):
            reason='lstm-matched-input-unavailable-hold'
        else:
            try:
                if scorer is None: raise ValueError('missing scorer')
                predictions=dict(scorer(service_name,enumeration.candidates))
                if set(predictions)!={c.candidate_id for c in enumeration.candidates}: raise ValueError('incomplete predictions')
                # The canonical scoring path validates probability ranges and
                # candidate IDs before reactive decisions can bypass scoring.
                self._score(enumeration,state,predictions)
            except Exception:
                reason='lstm-matched-prediction-unavailable-hold'
        if reason:
            self.memory[service_name].healthy_windows=0
            current=tuple((cluster,int(state.desired_replicas[cluster])) for cluster in self.clusters)
            scored=self._score(enumeration,state,{})
            return self._decision(node,current,scored,self._hold_candidate(scored,current),reason)
        return super()._evaluate_service(service_name,state,lambda *_:predictions,evaluate_emergency=evaluate_emergency)

class MatchedLSTMRuntime(HeadlightV2Runtime):
    @classmethod
    def from_bundle(cls, bundle_path, *, runtime_profile, prometheus_url, prometheus_clusters, action_handler_url, policy_config, run_id, seed, namespace=None, shadow_mode=True, action_log=None, device=None, **kwargs):
        if tuple(prometheus_clusters) != tuple(runtime_profile.cluster_limits):
            raise ValueError('telemetry cluster order differs from profile')
        bundle=MatchedLSTMBundle.load(Path(bundle_path))
        if bundle.metadata['training']['profile_hash']!=runtime_profile.profile_hash:
            raise ValueError('matched runtime profile differs from selected bundle')
        selected=device or torch.device('cpu')
        collector=PrometheusMetricCollector(prometheus_url,runtime_profile,namespace=namespace or runtime_profile.namespace,forward_fill_seconds=30,cluster_names=prometheus_clusters,observed_zero_error_rate=True)
        return cls(bundle=bundle,profile=runtime_profile,model=bundle.build_model(selected),device=selected,collector=collector,state_reader=KubectlStateReader(namespace or runtime_profile.namespace),policy=MatchedLSTMPolicy(runtime_profile,controller_id='lstm-matched',config=policy_config),action_handler_url=action_handler_url,run_id=run_id,seed=seed,shadow_mode=shadow_mode,action_log=action_log,**kwargs)

    def _scorer(self, states, trace=None):
        # Demand is inferred exactly once per interval, then reused for each
        # service's candidate sets. Cache exists only for this synchronous call.
        self.model.cached_demand=None
        try:
            # Every endpoint score uses dependency-service demand/readiness.
            # A fresh target alone cannot qualify scores from stale inputs.
            if set(states)!=set(self.profile.node_order) or any(
                not state.exists or not state.predictive_fresh or
                any(not state.is_fresh(name) for name in ('demand_rps','cpu_utilization','p95_latency_ms','error_rate'))
                for state in states.values()
            ):
                raise ValueError('required LSTM dependency telemetry unavailable')
            started=time.perf_counter()
            with torch.no_grad():
                history=torch.as_tensor(np.stack(self.node_frames)[None],device=self.device,dtype=torch.float32)
                self.model.cached_demand=self.model.forecaster(history)
                if self.device.type=='cuda': torch.cuda.synchronize(self.device)
            print(json.dumps({'event':'LSTM_MATCHED_FORECAST','service_count':len(states),
                              'duration_ms':(time.perf_counter()-started)*1000.,
                              'bundle_id':self.bundle.bundle_id},separators=(',',':')),flush=True)
            parent=super()._scorer(states,trace)
        except Exception as exc:
            error=exc
            def unavailable(*args):
                raise ValueError('LSTM demand unavailable; runtime hold') from error
            return unavailable
        return parent

    def infer_states(self, states, *, timestamp=None):
        try:
            return super().infer_states(states,timestamp=timestamp)
        finally:
            self.model.cached_demand=None
