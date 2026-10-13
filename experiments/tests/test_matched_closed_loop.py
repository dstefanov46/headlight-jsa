import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from experiments.run_headlight_v2_closed_loop import _build_neural_controllers
from experiments.lib.matched_baselines import read_json
MATCHED_REPORT = ROOT/'results/synthetic-headlight-v2/training-v2-policy-accepted/training-report.json'
MATCHED_MODEL_CONFIG = ROOT/'results/synthetic-headlight-v2/large-v2-policy/model-config.json'
MATCHED_CHECKPOINT = ROOT/'results/synthetic-headlight-v2/training-v2-policy-accepted/full-seed-601.pt'

@unittest.skipUnless(
    MATCHED_REPORT.is_file() and MATCHED_MODEL_CONFIG.is_file() and MATCHED_CHECKPOINT.is_file(),
    'requires locally generated, ignored synthetic-v2 model and checkpoint artifacts',
)
class RelocatedControllerTests(unittest.TestCase):
    def test_accepted_checkpoint_loads_from_relocated_root(self):
        torch.set_num_threads(1)
        original=ROOT/'results/synthetic-headlight-v2/training-v2-policy-accepted/training-report.json'
        report=read_json(original)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            target=root/original.relative_to(ROOT); target.parent.mkdir(parents=True)
            shutil.copyfile(original,target)
            data=root/'results/synthetic-headlight-v2/large-v2-policy'; data.mkdir(parents=True)
            shutil.copyfile(ROOT/'results/synthetic-headlight-v2/large-v2-policy/model-config.json',data/'model-config.json')
            for value in report['selected'].values():
                checkpoint=Path(value['checkpoint']); (root/checkpoint).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/checkpoint,root/checkpoint)
            factories=_build_neural_controllers(target,torch.device('cpu'),artifact_root=root,relocation_map={str(ROOT):str(root)})
            controller=factories['headlight-v2'](); controller.reset()
            self.assertEqual(controller.horizon_steps,(2,4,12))
            controller.healthy_windows[:]=99
            controller.reset()
            self.assertEqual(controller.healthy_windows.sum(),0)
            self.assertIsNotNone(controller.shadow_model)
if __name__=='__main__': unittest.main()
