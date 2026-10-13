import json
import sys
import unittest
from pathlib import Path
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from headlight.models_lstm_matched import MatchedLSTMModel
from headlight.bundle_lstm_matched import MatchedLSTMWithScorer
from headlight.lstm_capacity_risk import LSTMCapacityRiskScorer

@unittest.skipUnless(
    (ROOT/'results/synthetic-headlight-v2/large-v2-policy/model-config.json').is_file(),
    'requires locally generated, ignored synthetic-v2 model config',
)
class LSTMModelTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1); torch.manual_seed(601)
        self.config=json.loads((ROOT/'results/synthetic-headlight-v2/large-v2-policy/model-config.json').read_text())
        self.model=MatchedLSTMModel(self.config).eval()
    def test_shapes_quantiles_reload(self):
        node=torch.rand(2,24,18,19); output=self.model(node)
        self.assertEqual(output['demand_q50'].shape,(2,18,3))
        self.assertTrue(torch.all(output['demand_q90']>=output['demand_q50']))
        self.assertTrue(torch.all(output['demand_q50']>=0))
        other=MatchedLSTMModel(self.config).eval(); other.load_state_dict(self.model.state_dict())
        self.assertTrue(torch.equal(output['demand_q90'],other(node)['demand_q90']))
    def test_edges_actions_independent_demand(self):
        model=MatchedLSTMWithScorer(self.model,LSTMCapacityRiskScorer(self.config,[1.]*18)).eval()
        node=torch.rand(1,24,18,19); edges=torch.rand(1,24,18,18,7)
        placement=torch.ones(1,8,18,2); ready=torch.ones(1,8,18,2)
        first=model(node,edges,placement.sum(-1),placement,ready)
        second=model(node,edges*100,(placement*2).sum(-1),placement*2,ready*.5)
        self.assertTrue(torch.equal(first['demand_q90'],second['demand_q90']))
        self.assertFalse(torch.equal(first['candidate_performance']['sla_violation_probability'],second['candidate_performance']['sla_violation_probability']))
        self.assertFalse(any('adjacency' in k or 'graph' in k for k in self.model.state_dict()))
    def test_services_do_not_propagate(self):
        node=torch.rand(1,24,18,19); changed=node.clone(); changed[:,:,0]*=10
        self.assertTrue(torch.equal(self.model(node)['demand_q50'][:,1:],self.model(changed)['demand_q50'][:,1:]))
    def test_invalid_history(self):
        with self.assertRaises(ValueError): self.model(torch.rand(1,24,17,19))
if __name__=='__main__': unittest.main()
