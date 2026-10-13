import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from experiments.lib.matched_baselines import load_comparison_inputs, read_json
from experiments.lib.matched_preparation import batches, train
MATCHED_DATASET = ROOT/'results/synthetic-headlight-v2/large-v2-policy'

class TrainingOwnershipTests(unittest.TestCase):
    @unittest.skipUnless((MATCHED_DATASET/'model-config.json').is_file(), 'requires locally generated, ignored synthetic-v2 model config')
    def test_registered_training_never_reads_holdout(self):
        torch.set_num_threads(1)
        comparison=load_comparison_inputs(ROOT/'experiments/configs/protocols/matched-baselines-v2.json')
        calls=[]
        sample={'node_features':np.zeros((1,24,18,19),dtype=np.float32),'demand_target':np.ones((1,18,3),dtype=np.float32)}
        def tiny(comparison,split,**kwargs):
            calls.append(split)
            if split=='holdout': raise AssertionError('holdout accessed during selection')
            yield sample
        with tempfile.TemporaryDirectory() as directory,patch('experiments.lib.matched_preparation.batches',tiny):
            selected=train(comparison,Path(directory),torch.device('cpu'))
            self.assertIn(selected['seed'],[601,602,603])
            report=read_json(Path(directory)/'lstm-training/selection.json')
            self.assertFalse(report['holdout_assessed'])
            for seed in [601,602,603]:
                history=read_json(Path(directory)/f'lstm-training/seed-{seed}-history.json')
                self.assertLessEqual(history['epochs'],12)
                self.assertEqual(history['updates'],history['epochs'])
        self.assertEqual(set(calls),{'fitting','calibration'})
    @unittest.skipUnless((MATCHED_DATASET/'manifest.json').is_file(), 'requires locally generated, ignored synthetic-v2 dataset')
    def test_window_membership_is_run_local(self):
        comparison=load_comparison_inputs(ROOT/'experiments/configs/protocols/matched-baselines-v2.json')
        from headlight.synthetic_v2 import load_manifest,split_records,iter_window_batches
        root=ROOT/'results/synthetic-headlight-v2/large-v2-policy'
        record=split_records(load_manifest(root/'manifest.json'),'fitting')[0]
        with np.load(root/record['path']) as run:
            sample=next(iter_window_batches(run,lookback_steps=24,batch_size=64,rng=np.random.default_rng(601),shuffle=False))
            index=int(run['sample_indices'][0])
            np.testing.assert_array_equal(sample['node_features'][0],run['node_features'][index-23:index+1])
if __name__=='__main__': unittest.main()
