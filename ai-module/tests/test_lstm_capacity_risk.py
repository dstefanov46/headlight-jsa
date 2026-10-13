import json
import sys
import unittest
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from headlight.lstm_capacity_risk import estimate_service_capacities, LSTMCapacityRiskScorer

@unittest.skipUnless(
    (ROOT/'results/synthetic-headlight-v2/large-v2-policy/model-config.json').is_file()
    and (ROOT/'results/synthetic-headlight-v2/large-v2-policy/feature-schema.json').is_file(),
    'requires locally generated, ignored synthetic-v2 model config and feature schema',
)
class CapacityRiskTests(unittest.TestCase):
    def setUp(self):
        root=ROOT/'results/synthetic-headlight-v2/large-v2-policy'
        self.schema=json.loads((root/'feature-schema.json').read_text())
        self.config=json.loads((root/'model-config.json').read_text())
    def test_units_and_missing_coverage(self):
        raw=np.zeros((4,18,19)); names=self.schema['node_feature_names']
        for name,value in [('request_rate',8.),('ready_replicas',2.),('cpu_utilization',.5),('p95_latency_ms',100.)]: raw[...,names.index(name)]=value
        normalized=raw/np.array(self.schema['node_feature_scales'])
        np.testing.assert_allclose(estimate_service_capacities([{'node_features':normalized}],self.schema),4.)
        normalized[...,names.index('request_rate_missing')]=1
        with self.assertRaisesRegex(ValueError,'coverage'): estimate_service_capacities([{'node_features':normalized}],self.schema)
    def test_probabilities_positive_and_separate_success(self):
        scorer=LSTMCapacityRiskScorer(self.config,[1.]*18)
        demand=torch.ones(1,18,3); placement=torch.ones(1,8,18,2); ready=torch.ones(1,8,18,2)
        output=scorer(demand,placement.sum(-1),placement,ready)
        for key in ('sla_violation_probability','success_probability'):
            self.assertTrue(torch.all((output[key]>=0)&(output[key]<=1)))
        self.assertFalse(torch.allclose(output['success_probability'],1-output['sla_violation_probability']))
        self.assertTrue(torch.all(output['predicted_p95_latency_ms']>0))
        with self.assertRaises(ValueError): scorer(demand,placement.sum(-1)*2,placement,ready)
    def test_incomplete_capacity_and_invalid_candidate_inputs_are_rejected(self):
        for capacities,weights in [([1.],[1.,1.]),([1.]*18,[float('inf'),1.]),([1.]*18,[1.])]:
            with self.subTest(capacities=len(capacities),weights=weights),self.assertRaises(ValueError):
                LSTMCapacityRiskScorer(self.config,capacities,weights)
        scorer=LSTMCapacityRiskScorer(self.config,[1.]*18)
        placement=torch.ones(1,8,18,2); ready=torch.ones(1,8,18,2)
        with self.assertRaises(ValueError): scorer(torch.ones(1,18,1),placement.sum(-1),placement,ready)
        ready[...,0]=2.
        with self.assertRaises(ValueError): scorer(torch.ones(1,18,3),placement.sum(-1),placement,ready)
if __name__=='__main__': unittest.main()
