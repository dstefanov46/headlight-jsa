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
from headlight.runtime_lstm_matched import MatchedLSTMRuntime, MatchedLSTMPolicy
from headlight.models_lstm_matched import MatchedLSTMModel
from headlight.lstm_capacity_risk import LSTMCapacityRiskScorer
from headlight.bundle_lstm_matched import MatchedLSTMWithScorer
from headlight.synthetic_v2 import build_adjacency

class RuntimeMatchedTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)
        self.profile=load_service_profile(ROOT/'ai-module/configs/service_profiles/advanced-ticket.json')
        data=ROOT/'results/synthetic-headlight-v2/large-v2-policy'
        self.config=json.loads((data/'model-config.json').read_text())
        self.config['lookback_steps']=24
        self.schema=json.loads((data/'feature-schema.json').read_text())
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
    def test_live_policy_owns_matched_development_seeds(self):
        config=PolicyV2Config(tuning_seeds=(711,712,713))
        config.validate(self.profile,controller_id='lstm-matched')
        with self.assertRaises(ValueError): config.validate(self.profile)
        with self.assertRaises(ValueError): PolicyV2Config().validate(self.profile,controller_id='lstm-matched')

if __name__=='__main__': unittest.main()
