"""Matched LSTM reuses v2 telemetry and live policy safety machinery."""
from pathlib import Path
import json
import time
import numpy as np
import torch
from .runtime_v2 import HeadlightV2Runtime
from .bundle_lstm_matched import MatchedLSTMBundle
from .policy_v2 import HeadlightPolicyV2, enumerate_feasible_candidates
from .features import PrometheusMetricCollector, BASE_FEATURES
from .runtime import KubectlStateReader

class MatchedLSTMMetricCollector(PrometheusMetricCollector):
    """Verify sidecar scrape coverage before masking never-observed HTTP data."""
    def collect(self, timestamp=None):
        sample=super().collect(timestamp)
        self.http_scrape_counts={}
        try:
            self._query(f'up{{namespace="{self.namespace}",container="istio-proxy"}}',sample.timestamp,'http_scrape_up')
            for endpoint in self.observation_evidence['http_scrape_up']['endpoints']:
                if endpoint['status']!='ok':
                    continue
                cluster=endpoint['cluster']
                healthy={}; failed=set()
                for series in endpoint['result']:
                    node=self._result_node(series.get('metric',{}))
                    if node is None:
                        continue
                    if float(series['value'][1])==1.:
                        healthy.setdefault(node,set()).add(series['metric']['pod'])
                    else:
                        failed.add(node)
                for node,pods in healthy.items():
                    self.http_scrape_counts.setdefault(node,{})[cluster]=0 if node in failed else len(pods)
        except Exception:
            # Failed monitoring is unknown, never evidence of idle traffic.
            self.http_scrape_counts={}
        return sample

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
        collector=MatchedLSTMMetricCollector(prometheus_url,runtime_profile,namespace=namespace or runtime_profile.namespace,forward_fill_seconds=30,cluster_names=prometheus_clusters,observed_zero_error_rate=True,capture_observations=True)
        return cls(bundle=bundle,profile=runtime_profile,model=bundle.build_model(selected),device=selected,collector=collector,state_reader=KubectlStateReader(namespace or runtime_profile.namespace),policy=MatchedLSTMPolicy(runtime_profile,controller_id='lstm-matched',config=policy_config),action_handler_url=action_handler_url,run_id=run_id,seed=seed,shadow_mode=shadow_mode,action_log=action_log,**kwargs)

    def _states(self, sample, raw_states):
        states=super()._states(sample,raw_states)
        self.masked_http_fields={}
        self.dependency_cpu_fresh={}
        http_fields={'demand_rps':'request_rate','p95_latency_ms':'p95_latency_ms','error_rate':'error_rate'}
        never_observed=np.iinfo(np.int32).max
        for i,node in enumerate(self.profile.nodes):
            state=states[node.name]
            cpu=BASE_FEATURES.index('cpu_usage_cores')
            self.dependency_cpu_fresh[node.name]=bool(np.isfinite(sample.values[i,cpu]) and sample.ages_seconds[i,cpu]<=30)
            counts=getattr(self.collector,'http_scrape_counts',{}).get(node.name,{})
            scraped=all(counts.get(cluster,0)>=max(1,state.ready_replicas[cluster]) for cluster in self.profile.cluster_limits)
            masked=set()
            for field,feature in http_fields.items():
                if field not in state.missing_fields:
                    continue
                age=sample.ages_seconds[i,BASE_FEATURES.index(feature)]
                idle_latency=field!='demand_rps' and state.is_fresh('demand_rps') and state.demand_rps==0.
                if (not node.scalable and age==never_observed) or (scraped and (age==never_observed or idle_latency)):
                    masked.add(field)
            self.masked_http_fields[node.name]=frozenset(masked)
        return states

    def _dependency_available(self, name, state):
        masked=getattr(self,'masked_http_fields',{}).get(name,frozenset())
        if not state.exists or not getattr(self,'dependency_cpu_fresh',{}).get(name,True):
            return False
        if not state.predictive_fresh and not masked:
            return False
        return all(field in masked or state.is_fresh(field) for field in ('demand_rps','cpu_utilization','p95_latency_ms','error_rate'))

    def _scorer(self, states, trace=None):
        # Demand is inferred exactly once per interval, then reused for each
        # service's candidate sets. Cache exists only for this synchronous call.
        self.model.cached_demand=None
        try:
            # Never-observed HTTP fields retain the frozen model's missing
            # masks. They are distinct from stale observations or failed
            # scrapes; the target's policy still requires its own fresh data.
            if set(states)!=set(self.profile.node_order) or any(
                not self._dependency_available(name,state) for name,state in states.items()
            ):
                raise ValueError('required LSTM dependency telemetry unavailable')
            started=time.perf_counter()
            with torch.no_grad():
                history=torch.as_tensor(np.stack(self.node_frames)[None],device=self.device,dtype=torch.float32)
                self.model.cached_demand=self.model.forecaster(history)
                if self.device.type=='cuda': torch.cuda.synchronize(self.device)
            print(json.dumps({'event':'LSTM_MATCHED_FORECAST','service_count':len(states),
                              'duration_ms':(time.perf_counter()-started)*1000.,
                              'masked_http_fields':{name:sorted(fields) for name,fields in getattr(self,'masked_http_fields',{}).items() if fields},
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
