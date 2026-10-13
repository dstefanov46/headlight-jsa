import contextlib
import io
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from headlight.profile import load_service_profile
from headlight.policy_v2 import PolicyV2Config, ServiceRuntimeStateV2
from headlight.runtime_lstm_matched import MatchedLSTMRuntime, MatchedLSTMPolicy, MatchedLSTMMetricCollector
from headlight.models_lstm_matched import MatchedLSTMModel
from headlight.lstm_capacity_risk import LSTMCapacityRiskScorer
from headlight.bundle_lstm_matched import MatchedLSTMWithScorer
from headlight.synthetic_v2 import build_adjacency, SyntheticConfig, model_config, feature_schema
from headlight.features import BASE_FEATURES, MetricSample

class RuntimeMatchedTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)
        self.profile=load_service_profile(ROOT/'ai-module/configs/service_profiles/advanced-ticket.json')
        self.config=model_config(SyntheticConfig())
        self.schema=feature_schema()
        self.model=MatchedLSTMWithScorer(MatchedLSTMModel(self.config),LSTMCapacityRiskScorer(self.config,[1.]*18)).eval()
        self.policy=MatchedLSTMPolicy(self.profile,controller_id='lstm-matched',config=PolicyV2Config(reactive_emergency_enabled=True,tuning_seeds=(711,712,713)))
        self.states={name:ServiceRuntimeStateV2(desired_replicas={'cluster2':1,'cluster3':1},ready_replicas={'cluster2':1,'cluster3':1},pending_replicas={'cluster2':0,'cluster3':0},pending_age_seconds={'cluster2':0.,'cluster3':0.},demand_rps=1.,cpu_utilization=.2,queue_depth=0.,p95_latency_ms=100.,error_rate=0.,predictive_fresh=True) for name in self.profile.node_order}
    def runtime(self,shadow=True):
        bundle=SimpleNamespace(model_config=self.config,feature_schema=self.schema,adjacency=build_adjacency(),calibration={'schema_version':'headlight.calibration/identity-v1','calibrated':True},bundle_id='test-bundle')
        runtime=MatchedLSTMRuntime(bundle=bundle,profile=self.profile,model=self.model,device=torch.device('cpu'),collector=Mock(),state_reader=Mock(),policy=self.policy,action_handler_url='http://unused.invalid',run_id='test',seed=711,shadow_mode=shadow,session=Mock())
        runtime.prime(np.zeros((24,18,19),dtype=np.float32),np.zeros((24,18,18,7),dtype=np.float32))
        runtime._actuate=Mock()
        return runtime
    def test_one_forecast_per_interval_and_shadow_zero_calls(self):
        runtime=self.runtime()
        self.model.forecaster.forward=Mock(wraps=self.model.forecaster.forward)
        with contextlib.redirect_stdout(io.StringIO()): result=runtime.infer_states(self.states)
        self.assertEqual(self.model.forecaster.forward.call_count,1)
        runtime._actuate.assert_not_called()
        self.assertFalse(result['actuator_called'])
        self.assertIsNone(self.model.cached_demand)
    def test_forecast_timing_is_logged_once_separately_from_scorer(self):
        runtime=self.runtime(); captured=io.StringIO()
        with contextlib.redirect_stdout(captured): runtime.infer_states(self.states)
        events=[json.loads(line) for line in captured.getvalue().splitlines()]
        forecasts=[event for event in events if event.get('event')=='LSTM_MATCHED_FORECAST']
        self.assertEqual(len(forecasts),1)
        self.assertEqual(forecasts[0]['service_count'],18)
        self.assertGreater(forecasts[0]['duration_ms'],0.)
    def test_failure_and_stale_hold_even_with_emergency(self):
        hot=replace(self.states['ts-auth'],cpu_utilization=.99,p95_latency_ms=2000.)
        for state,scorer in [(hot,lambda *_:{}),(replace(hot,predictive_fresh=False),None),(replace(hot,missing_fields=frozenset({'cpu_utilization'})),None),(hot,Mock(side_effect=ValueError('scorer hash mismatch')))]:
            decision=self.policy.decide('ts-auth',state,scorer)
            self.assertFalse(decision.changed)
            self.assertIn('hold',decision.reason)
    def test_nonfinite_history_is_safe_hold_without_actuation(self):
        runtime=self.runtime(shadow=False)
        runtime.node_frames[-1][0,0]=np.nan
        with contextlib.redirect_stdout(io.StringIO()): result=runtime.infer_states(self.states)
        runtime._actuate.assert_not_called()
        self.assertFalse(result['actuator_called'])
    def test_stale_dependency_holds_all_candidate_scores(self):
        runtime=self.runtime(shadow=False)
        dependency=next(node.name for node in self.profile.nodes if not node.scalable)
        states={**self.states,dependency:replace(self.states[dependency],stale_fields=frozenset({'demand_rps'}))}
        self.model.forecaster.forward=Mock(wraps=self.model.forecaster.forward)
        with contextlib.redirect_stdout(io.StringIO()): result=runtime.infer_states(states)
        self.model.forecaster.forward.assert_not_called()
        runtime._actuate.assert_not_called()
        self.assertFalse(result['actuator_called'])
    def test_observation_assembly_uses_same_v2_method(self):
        from headlight.runtime_v2 import HeadlightV2Runtime
        self.assertIs(MatchedLSTMRuntime._assemble_frames,HeadlightV2Runtime._assemble_frames)
    def live_sample(self):
        values=np.ones((18,len(BASE_FEATURES)),dtype=np.float32)
        missing=np.zeros_like(values,dtype=bool)
        ages=np.zeros_like(values,dtype=np.int64)
        stale=np.zeros(18,dtype=bool)
        for i,node in enumerate(self.profile.nodes):
            if not node.scalable or node.name=='ts-price':
                for field in ('request_rate','mean_latency_ms','p95_latency_ms','error_rate'):
                    j=BASE_FEATURES.index(field)
                    values[i,j]=np.nan; missing[i,j]=True; ages[i,j]=np.iinfo(np.int32).max
                stale[i]=True
        return MetricSample(timestamp=100,values=values,missing=missing,ages_seconds=ages,stale_nodes=stale)
    def observe(self,runtime,sample):
        runtime.collector=SimpleNamespace(http_scrape_counts={node.name:{'cluster2':1,'cluster3':1} for node in self.profile.scalable_nodes})
        raw={name:SimpleNamespace(placements={'cluster2':1,'cluster3':1},ready_replicas={'cluster2':1,'cluster3':1},exists=True) for name in self.profile.node_order}
        states=runtime.append_observation(sample,raw)
        runtime.model.forecaster.forward=Mock(wraps=runtime.model.forecaster.forward)
        return states
    def test_unobserved_http_is_masked_and_does_not_block_active_services(self):
        runtime=self.runtime(); states=self.observe(runtime,self.live_sample())
        frame=runtime.node_frames[-1]
        i=self.profile.node_order.index('ts-price')
        self.assertEqual(frame[i,self.config['node_feature_names'].index('request_rate_missing')],1.)
        self.assertTrue(np.isfinite(frame).all())
        with contextlib.redirect_stdout(io.StringIO()): result=runtime.infer_states(states)
        self.assertEqual(runtime.model.forecaster.forward.call_count,1)
        reasons={d['service']:d['reason'] for d in result['decisions']}
        self.assertEqual(reasons['ts-price'],'lstm-matched-input-unavailable-hold')
        self.assertNotIn('unavailable',reasons['ts-auth'])
        runtime._actuate.assert_not_called()
    def test_known_stale_http_still_blocks_shared_forecast(self):
        runtime=self.runtime(); sample=self.live_sample()
        i=self.profile.node_order.index('ts-route'); j=BASE_FEATURES.index('request_rate')
        sample.values[i,j]=np.nan; sample.missing[i,j]=True; sample.ages_seconds[i,j]=45; sample.stale_nodes[i]=True
        states=self.observe(runtime,sample)
        with contextlib.redirect_stdout(io.StringIO()): runtime.infer_states(states)
        runtime.model.forecaster.forward.assert_not_called()
    def test_missing_database_cpu_still_blocks_shared_forecast(self):
        runtime=self.runtime(); sample=self.live_sample()
        i=self.profile.node_order.index('ts-auth-mongo'); j=BASE_FEATURES.index('cpu_utilization')
        sample.values[i,j]=np.nan; sample.missing[i,j]=True; sample.ages_seconds[i,j]=45
        states=self.observe(runtime,sample)
        with contextlib.redirect_stdout(io.StringIO()): runtime.infer_states(states)
        runtime.model.forecaster.forward.assert_not_called()
    def test_unobserved_application_with_missing_scrape_is_not_exempt(self):
        runtime=self.runtime(); sample=self.live_sample()
        states=self.observe(runtime,sample)
        runtime.collector.http_scrape_counts['ts-price']['cluster3']=0
        raw={name:SimpleNamespace(placements=s.desired_replicas,ready_replicas=s.ready_replicas,exists=True) for name,s in states.items()}
        states=runtime._states(sample,raw)
        with contextlib.redirect_stdout(io.StringIO()): runtime.infer_states(states)
        runtime.model.forecaster.forward.assert_not_called()
    def test_zero_traffic_missing_latency_does_not_block_active_services(self):
        runtime=self.runtime(); sample=self.live_sample()
        i=self.profile.node_order.index('ts-route')
        sample.values[i,BASE_FEATURES.index('request_rate')]=0.
        j=BASE_FEATURES.index('p95_latency_ms')
        sample.values[i,j]=np.nan; sample.missing[i,j]=True; sample.ages_seconds[i,j]=45; sample.stale_nodes[i]=True
        states=self.observe(runtime,sample)
        with contextlib.redirect_stdout(io.StringIO()): runtime.infer_states(states)
        self.assertEqual(runtime.model.forecaster.forward.call_count,1)
    def test_absent_deployment_still_blocks_shared_forecast(self):
        runtime=self.runtime(); states=self.observe(runtime,self.live_sample())
        states['ts-auth-mongo']=replace(states['ts-auth-mongo'],exists=False)
        with contextlib.redirect_stdout(io.StringIO()): runtime.infer_states(states)
        runtime.model.forecaster.forward.assert_not_called()
    def test_sidecar_counts_require_successful_scrapes_in_each_cluster(self):
        from urllib.parse import urlparse, parse_qs
        collector=MatchedLSTMMetricCollector('http://cluster2.invalid,http://cluster3.invalid',self.profile,cluster_names=('cluster2','cluster3'),capture_observations=True)
        def response(url,**kwargs):
            query=parse_qs(urlparse(url).query)['query'][0]
            rows=[]
            if query.startswith('up{'):
                rows=[{'metric':{'pod':'ts-price-pod-a'},'value':[100,'1']},
                      {'metric':{'pod':'ts-price-pod-b'},'value':[100,'1' if 'cluster2' in url else '0']}]
            result=Mock(); result.json.return_value={'status':'success','data':{'result':rows}}
            return result
        collector.session.get=Mock(side_effect=response)
        collector.collect(100)
        self.assertEqual(collector.http_scrape_counts['ts-price'],{'cluster2':2,'cluster3':0})
        collector.session.get=Mock(side_effect=OSError('endpoint unavailable'))
        collector.collect(115)
        self.assertEqual(collector.http_scrape_counts,{})
    def test_live_policy_owns_matched_development_seeds(self):
        config=PolicyV2Config(tuning_seeds=(711,712,713))
        config.validate(self.profile,controller_id='lstm-matched')
        with self.assertRaises(ValueError): config.validate(self.profile)
        with self.assertRaises(ValueError): PolicyV2Config().validate(self.profile,controller_id='lstm-matched')

if __name__=='__main__': unittest.main()
