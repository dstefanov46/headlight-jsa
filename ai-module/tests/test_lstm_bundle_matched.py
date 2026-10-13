import json
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from headlight.bundle_lstm_matched import MatchedLSTMBundle,file_hash
from headlight.models_lstm_matched import MatchedLSTMModel
from headlight.lstm_capacity_risk import LSTMCapacityRiskScorer,fit_lstm_risk_calibration

def json_file(path,value): path.write_text(json.dumps(value))
def metadata_hash(value): return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

@unittest.skipUnless(
    (ROOT/'results/synthetic-headlight-v2/large-v2-policy/model-config.json').is_file()
    and (ROOT/'results/synthetic-headlight-v2/large-v2-policy/feature-schema.json').is_file(),
    'requires locally generated, ignored synthetic-v2 model config and feature schema',
)
class BundleMatchedTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)
        data=ROOT/'results/synthetic-headlight-v2/large-v2-policy'
        self.config=json.loads((data/'model-config.json').read_text()); self.config.update(model_type='lstm-matched-v2',lookback_steps=24)
        self.schema=json.loads((data/'feature-schema.json').read_text())
    def bundle(self,root):
        json_file(root/'model-config.json',self.config); json_file(root/'feature-schema.json',self.schema)
        torch.save(MatchedLSTMModel(self.config).state_dict(),root/'forecaster.pt')
        torch.save(LSTMCapacityRiskScorer(self.config,[1.]*18).state_dict(),root/'scorer.pt')
        json_file(root/'scorer-config.json',{'service_capacity_rps':[1.]*18,'cluster_capacity_weights':[1.,1.],'checkpoint_hash':file_hash(root/'forecaster.pt'),'schema_hash':file_hash(root/'feature-schema.json')})
        metadata={'schema_version':'headlight.lstm-bundle/matched-v2','component_hashes':{name:file_hash(root/name) for name in ['model-config.json','feature-schema.json','forecaster.pt','scorer.pt','scorer-config.json']},'runtime_reload':False,'training':{'fitting_seeds':list(range(10000,10128)),'calibration_seeds':list(range(10128,10160)),'holdout_seeds':list(range(10160,10192)),'created_before_evaluation':True}}
        metadata['bundle_id']=metadata_hash(metadata); json_file(root/'metadata.json',metadata)
    def test_hash_rejection_and_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); self.bundle(root)
            first=MatchedLSTMBundle.load(root).build_model(torch.device('cpu'))
            second=MatchedLSTMBundle.load(root).build_model(torch.device('cpu'))
            node=torch.zeros(1,24,18,19)
            self.assertTrue(torch.equal(first.forecaster(node)['demand_q50'],second.forecaster(node)['demand_q50']))
            with (root/'scorer.pt').open('ab') as stream: stream.write(b'corruption')
            with self.assertRaisesRegex(ValueError,'hash mismatch'): MatchedLSTMBundle.load(root)
    def test_bound_nonfinite_forecaster_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); self.bundle(root)
            state=torch.load(root/'forecaster.pt',weights_only=True)
            state['demand_head.bias'][0]=float('nan')
            torch.save(state,root/'forecaster.pt')
            scorer_config=json.loads((root/'scorer-config.json').read_text())
            scorer_config['checkpoint_hash']=file_hash(root/'forecaster.pt'); json_file(root/'scorer-config.json',scorer_config)
            metadata=json.loads((root/'metadata.json').read_text())
            metadata['component_hashes']['forecaster.pt']=file_hash(root/'forecaster.pt')
            metadata['component_hashes']['scorer-config.json']=file_hash(root/'scorer-config.json')
            metadata.pop('bundle_id');metadata['bundle_id']=metadata_hash(metadata);json_file(root/'metadata.json',metadata)
            with self.assertRaisesRegex(ValueError,'nonfinite forecaster'):
                MatchedLSTMBundle.load(root).build_model(torch.device('cpu'))
    def test_scorer_fit_freezes_lstm_and_uses_separate_labels(self):
        import numpy as np
        model=MatchedLSTMModel(self.config)
        before={k:v.clone() for k,v in model.state_dict().items()}
        # Three valid causal windows, with differing SLA and success labels.
        n=26; run={'sample_indices':np.array([23,24,25]),'node_features':np.zeros((n,18,19),np.float32),'edge_features':np.zeros((n,1,7),np.float32),'edge_source':np.array([0]),'edge_destination':np.array([1]),'candidate_replicas':np.ones((n,8,18),np.float32)*2,'candidate_placement':np.ones((n,8,18,2),np.float32),'readiness':np.ones((n,8,18,2),np.float32),'demand_target':np.ones((n,18,3),np.float32),'latency_target':np.ones((n,8,3,3),np.float32)*100,'sla_target':np.zeros((n,8,3,3),np.float32),'reliability_target':np.zeros((n,8,3,3),np.float32),'boundary_mask':np.ones((n,8,3,3),bool)}
        config={**self.config,'service_capacity_rps':[1.]*18,'cluster_capacity_weights':[1.,1.]}
        fitted=fit_lstm_risk_calibration(model,lambda:iter([run]),config)
        self.assertEqual(len(fitted['history']),300)
        for key,value in model.state_dict().items(): self.assertTrue(torch.equal(value,before[key]))
        self.assertTrue(all(parameter.grad is None for parameter in model.parameters()))
if __name__=='__main__': unittest.main()
