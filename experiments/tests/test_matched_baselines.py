import copy
import json
import sys
import tempfile
import unittest
import zipfile
import shutil
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from experiments.lib.matched_baselines import implementation_hashes, load_comparison_inputs, resolve_artifact_path, select_development_candidate, prepare_inputs, validate_comparison_inputs
MATCHED_ARTIFACTS = ROOT/'results/synthetic-headlight-v2'
MATCHED_INPUTS_AVAILABLE = all((MATCHED_ARTIFACTS/path).is_file() for path in (
    'large-v2-policy/manifest.json',
    'training-v2-policy-accepted/training-report.json',
    'policy-tuning-v2/selection.json',
))
MISSING_MATCHED_ARTIFACTS = 'requires locally generated, ignored results/synthetic-headlight-v2 artifacts'

class MatchedInputTests(unittest.TestCase):
    def test_source_identity_includes_live_deployment_contract(self):
        source=implementation_hashes()
        for name in ('ai-module/deployments/lstm-matched-deployment.yaml',
                     'ai-module/baselines/Dockerfile.lstm-matched',
                     'experiments/configs/baselines/static-matched.yaml',
                     'experiments/configs/baselines/lstm-matched.yaml'):
            self.assertIn(name,source)
    def test_relocation_and_traversal(self):
        self.assertEqual(resolve_artifact_path('/old/repo/results/a.pt',Path('/new'),{'/old/repo':'/new'}),Path('/new/results/a.pt'))
        self.assertEqual(resolve_artifact_path('results/a.pt',Path('/new'),{}),Path('/new/results/a.pt'))
        for path in ('../a','/unmapped/a','results/../../a'):
            with self.assertRaises(ValueError): resolve_artifact_path(path,Path('/new'),{})

    def test_unsafe_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive=Path(directory)/'input.zip'
            with zipfile.ZipFile(archive,'w') as source: source.writestr('headlight-jsa/../escape','bad')
            with self.assertRaisesRegex(ValueError,'unsafe'): prepare_inputs(archive,Path(directory)/'out')
            self.assertFalse((Path(directory)/'escape').exists())

    def test_selective_recovery_follows_only_required_training_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            archive=Path(directory)/'input.zip';output=Path(directory)/'out'
            prefix='headlight-jsa/results/synthetic-headlight-v2/'
            with zipfile.ZipFile(archive,'w') as source:
                for name,parent in [('training-v2-policy-accepted','training-v2-policy-final'),('training-v2-policy-final','training-ancestor'),('training-ancestor',None),('training-unrelated',None)]:
                    report={'runs':[{'initialized_from_report':f'/old/repo/results/synthetic-headlight-v2/{parent}/training-report.json'}] if parent else []}
                    source.writestr(prefix+name+'/training-report.json',json.dumps(report))
                source.writestr(prefix+'large-v2-policy/fixture','unit fixture')
                source.writestr('headlight-jsa/.git/config','must not extract')
            with patch('experiments.lib.matched_baselines.EXPECTED',{}),patch('headlight.synthetic_v2.validate_dataset_files',return_value={'unit_fixture':True}):
                prepare_inputs(archive,output)
                self.assertTrue((output/'results/synthetic-headlight-v2/training-ancestor/training-report.json').exists())
                self.assertFalse((output/'results/synthetic-headlight-v2/training-unrelated').exists())
                self.assertFalse((output/'.git').exists())
                existing=output/'results/synthetic-headlight-v2/large-v2-policy/fixture';existing.write_text('mismatch')
                with self.assertRaisesRegex(ValueError,'overwrite'):prepare_inputs(archive,output)

    @unittest.skipUnless(MATCHED_INPUTS_AVAILABLE, MISSING_MATCHED_ARTIFACTS)
    def test_exact_local_inputs_and_seed_leakage(self):
        comparison=load_comparison_inputs(ROOT/'experiments/configs/protocols/matched-baselines-v2.json')
        validate_comparison_inputs(comparison)
        comparison['development_seeds']=[101,712,713]
        with self.assertRaisesRegex(ValueError,'leakage'): validate_comparison_inputs(comparison)

    def test_corrupt_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)/'results/synthetic-headlight-v2/large-v2-policy'; base.mkdir(parents=True)
            (base/'manifest.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'hash mismatch'): validate_comparison_inputs({'artifact_root':directory})

    @unittest.skipUnless(MATCHED_INPUTS_AVAILABLE, MISSING_MATCHED_ARTIFACTS)
    def test_changed_feature_order_is_rejected_before_data_loading(self):
        comparison=load_comparison_inputs(ROOT/'experiments/configs/protocols/matched-baselines-v2.json')
        with tempfile.TemporaryDirectory() as directory:
            destination=Path(directory)
            for name in ['large-v2-policy/manifest.json','large-v2-policy/feature-schema.json','training-v2-policy-accepted/training-report.json','policy-tuning-v2/selection.json']:
                relative=Path('results/synthetic-headlight-v2')/name
                (destination/relative).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/relative,destination/relative)
            path=destination/'results/synthetic-headlight-v2/large-v2-policy/feature-schema.json'
            schema=json.loads(path.read_text()); schema['node_feature_names'].reverse(); path.write_text(json.dumps(schema))
            comparison['artifact_root']=str(destination)
            with self.assertRaisesRegex(ValueError,'schema/config'): validate_comparison_inputs(comparison)

    def test_selection_eligibility_and_stable_tie(self):
        row={'success_rate':.99,'request_sla_violation_rate':.02,'mean_pod_count':10.,'migration_proxy':0.}
        self.assertEqual(select_development_candidate([{**row,'candidate_id':'b'},{**row,'candidate_id':'a'}])['candidate_id'],'a')
        with self.assertRaisesRegex(ValueError,'empty joint'): select_development_candidate([{**row,'candidate_id':'a','success_rate':1.,'request_sla_violation_rate':.2},{**row,'candidate_id':'b','success_rate':.9}])
        with self.assertRaises(ValueError): select_development_candidate([])

if __name__=='__main__': unittest.main()
