import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from experiments.lib.matched_runtime_artifacts import capture_matched_artifacts
from experiments.lib.matched_baselines import sha256
from headlight.bundle_lstm_matched import MatchedLSTMBundle
from experiments.run_experiment import parse_inference_timings

class RuntimeArtifactTests(unittest.TestCase):
    def test_captures_provisional_static_amendment_without_full_freeze(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); raw=root/'raw';raw.mkdir()
            profile=ROOT/'ai-module/configs/service_profiles/advanced-ticket.json'
            amendment={'schema_version':'headlight.static-selection-amendment-artifact/v1',
                       'service_profile_sha256':sha256(profile)}
            plan={'replicas_per_application_service':14}
            with patch.dict(os.environ,{'HEADLIGHT_MATCHED_FREEZE_DIR':str(root),
                                        'HEADLIGHT_SERVICE_PROFILE_FILE':str(profile)}),\
                 patch('experiments.lib.matched_static_amendment.validate_static_amendment',return_value=amendment),\
                 patch('experiments.lib.static_plan_matched.validate_matched_static_plan',return_value=plan),\
                 patch('experiments.lib.matched_runtime_artifacts.expand_matrix',side_effect=AssertionError('full freeze path used')):
                (root/'static-amendment.json').write_text('{}')
                (root/'static-plan.json').write_text('{}')
                capture_matched_artifacts('static-matched',raw)
            self.assertEqual(json.loads((raw/'matched_static_amendment.json').read_text()),amendment)
            self.assertEqual(json.loads((raw/'static_plan.json').read_text()),plan)

    def test_captures_provisional_lstm_amendment_without_full_freeze(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);raw=root/'raw';raw.mkdir();bundle_dir=root/'bundle';bundle_dir.mkdir()
            (bundle_dir/'fixture').write_text('unit-test bundle fixture')
            profile=ROOT/'ai-module/configs/service_profiles/advanced-ticket.json'
            policy_path=ROOT/'experiments/configs/models/lstm-matched-live-policy.json'
            amendment={'amendment_id':'lstm-predictive-gates-waived-v1','service_profile_sha256':sha256(profile),
                       'live_policy_path':str(policy_path),'live_policy_sha256':sha256(policy_path),
                       'development_seeds':[711,712,713],'original_holdout_gates':{'latency':False,'boundary':False},
                       'waived_gates':['candidate_p95_normalized_mae','boundary_p95_mae_ms']}
            selection={'bundle_id':'fixture-bundle','selected':{'weights':{'resource':0.25,'sla_risk':1.0,'migration':0.1,'reliability':0.5}}}
            (root/'lstm-amendment.json').write_text('{}')
            (root/'lstm-selection.json').write_text(json.dumps(selection))
            bundle=SimpleNamespace(bundle_id='fixture-bundle',root=bundle_dir,metadata={'schema_version':'test'})
            with patch.dict(os.environ,{'HEADLIGHT_MATCHED_FREEZE_DIR':str(root),'HEADLIGHT_SERVICE_PROFILE_FILE':str(profile)}),\
                 patch('experiments.lib.matched_lstm_amendment.validate_lstm_amendment',return_value=amendment),\
                 patch('headlight.bundle_lstm_matched.MatchedLSTMBundle.load',return_value=bundle),\
                 patch('experiments.lib.matched_runtime_artifacts.expand_matrix',side_effect=AssertionError('full freeze path used')):
                capture_matched_artifacts('lstm-matched',raw)
            policy=json.loads((raw/'policy_config.json').read_text())
            self.assertEqual(policy['provenance']['development_seeds'],[711,712,713])
            self.assertEqual(policy['effective_live_settings']['resource_weight'],0.25)
            self.assertTrue(json.loads((raw/'model_bundle_provenance.json').read_text())['no_online_retraining'])
            self.assertEqual(json.loads((raw/'matched_lstm_amendment.json').read_text()),amendment)

    def test_forecaster_and_scorer_timings_are_both_preserved(self):
        logs='\n'.join([json.dumps({'event':'LSTM_MATCHED_FORECAST','service_count':18,'duration_ms':12.5},separators=(',',':')),
                         json.dumps({'event':'HEADLIGHT_V2_INFERENCE','duration_ms':2.5},separators=(',',':'))])
        rows=parse_inference_timings(logs,'lstm-matched','lstm-matched-v2')
        self.assertEqual([row['duration_ms'] for row in rows],['12.5','2.5'])
        self.assertEqual([row['service_count'] for row in rows],['18','1'])
        self.assertEqual([row['model_variant'] for row in rows],['lstm-matched-v2:forecaster','lstm-matched-v2:scorer'])
    def test_nonroot_deployment_can_write_action_artifacts(self):
        import yaml
        readiness_path=ROOT/'ai-module/deployments/lstm-matched-deployment.yaml'
        deployment=yaml.safe_load(readiness_path.read_text())
        pod=deployment['spec']['template']['spec']
        security=pod['securityContext']
        self.assertTrue(security['runAsNonRoot'])
        self.assertEqual(security['runAsUser'],security['fsGroup'])
        dockerfile=(ROOT/'ai-module/baselines/Dockerfile.lstm-matched').read_text()
        self.assertIn(f"useradd --uid {security['runAsUser']}",dockerfile)
        container=pod['containers'][0]
        artifacts=next(m for m in container['volumeMounts'] if m['mountPath']=='/artifacts')
        self.assertFalse(artifacts.get('readOnly',False))
        volume=next(v for v in pod['volumes'] if v['name']==artifacts['name'])
        self.assertIn('emptyDir',volume)
        evaluation=yaml.safe_load((ROOT/'ai-module/deployments/lstm-matched-evaluation-deployment.yaml').read_text())
        readiness_args=deployment['spec']['template']['spec']['containers'][0]['args']
        evaluation_args=evaluation['spec']['template']['spec']['containers'][0]['args']
        self.assertNotIn('--enable-actuation',readiness_args)
        self.assertIn('--enable-actuation',evaluation_args)
    def test_captures_effective_live_mapping_and_checks_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); raw=root/'raw';raw.mkdir();bundle_dir=root/'lstm-bundle';bundle_dir.mkdir()
            (bundle_dir/'fixture').write_text('unit-test fixture')
            profile=ROOT/'ai-module/configs/service_profiles/advanced-ticket.json'
            live=ROOT/'experiments/configs/models/lstm-matched-live-policy.json'
            (root/'freeze.json').write_text('{}')
            (root/'input-verification.json').write_text(json.dumps({'profile_file_hash':sha256(profile),'live_policy_hash':sha256(live)}))
            selection={'bundle_id':'fixture-bundle','selected':{'weights':{'resource':.25,'sla_risk':1.,'migration':.1,'reliability':.5}}}
            (root/'lstm-selection.json').write_text(json.dumps(selection))
            bundle=SimpleNamespace(bundle_id='fixture-bundle',root=bundle_dir,metadata={'training':{},'runtime_reload':False})
            with patch.dict(os.environ,{'HEADLIGHT_MATCHED_FREEZE_DIR':str(root),'HEADLIGHT_SERVICE_PROFILE_FILE':str(profile),'HEADLIGHT_MATCHED_LIVE_POLICY':str(live)}),patch('experiments.lib.matched_runtime_artifacts.expand_matrix'),patch.object(MatchedLSTMBundle,'load',return_value=bundle):
                capture_matched_artifacts('lstm-matched',raw)
                policy=json.loads((raw/'policy_config.json').read_text())
                self.assertEqual(policy['effective_live_settings']['resource_weight'],.25)
                self.assertEqual(policy['effective_live_settings']['reliability_weight'],.5)
                self.assertEqual(policy['provenance']['development_seeds'],[711,712,713])
                self.assertTrue(json.loads((raw/'model_bundle_provenance.json').read_text())['no_online_retraining'])
                selection['bundle_id']='different';(root/'lstm-selection.json').write_text(json.dumps(selection))
                with self.assertRaisesRegex(ValueError,'binding mismatch'):capture_matched_artifacts('lstm-matched',raw)
if __name__=='__main__': unittest.main()
