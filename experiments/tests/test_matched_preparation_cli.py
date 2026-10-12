import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from experiments.run_matched_baseline_matrix import expand_matrix,matrix_cells
from experiments.lib.matched_baselines import sha256
from experiments.lib.matched_cli import main
from experiments.lib.matched_preparation import publish_freeze

def fixture_inputs(comparison, output):
    (output/'input-verification.json').write_text(json.dumps({'historical_files':{}}))

class PreparationCLITests(unittest.TestCase):
    def test_completed_stage_logs_are_immutable_on_resume(self):
        with tempfile.TemporaryDirectory() as directory, patch('experiments.lib.matched_preparation.audit_inputs', fixture_inputs):
            root=Path(directory); args=['--output-dir',directory]
            self.assertEqual(main('inputs',args),0)
            (root/'logs/001-inputs.json').write_text('changed successful-stage evidence')
            self.assertEqual(main('inputs',args+['--resume']),1)
    def test_failed_final_validation_does_not_publish_qualified_freeze(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); artifact=root/'static-plan.json'; artifact.write_text('fixture')
            candidate={'qualified_offline':True,'artifacts':{'static-plan.json':sha256(artifact)}}
            cells=matrix_cells(root)
            artifact.write_text('changed after snapshot')
            with self.assertRaisesRegex(ValueError,'mismatch'):
                publish_freeze(root,candidate,cells)
            self.assertFalse((root/'freeze.json').exists())
    def test_individual_stage_rejects_changed_prerequisite(self):
        with tempfile.TemporaryDirectory() as directory, patch('experiments.lib.matched_preparation.audit_inputs', fixture_inputs):
            root=Path(directory); args=['--output-dir',directory]
            self.assertEqual(main('inputs',args),0)
            (root/'input-verification.json').write_text('{"historical_files":{},"changed":true}')
            with patch('experiments.lib.matched_preparation.train') as train:
                self.assertEqual(main('train',args+['--resume']),1)
                train.assert_not_called()
            status=json.loads((root/'status.json').read_text())
            self.assertIn('artifact mismatch',status['attempts'][-1]['error'])
    def test_completed_stage_hash_failure_preserves_original_error(self):
        with tempfile.TemporaryDirectory() as directory, patch('experiments.lib.matched_preparation.audit_inputs', fixture_inputs):
            root=Path(directory); args=['--output-dir',directory]
            self.assertEqual(main('inputs',args),0)
            (root/'input-verification.json').write_text('changed')
            self.assertEqual(main('inputs',args+['--resume']),1)
            status=json.loads((root/'status.json').read_text())
            self.assertEqual(status['state'],'blocked/unqualified')
            self.assertIn('artifact mismatch',status['attempts'][-1]['error'])
    def test_successful_independent_stage_does_not_hide_unresolved_gate(self):
        with tempfile.TemporaryDirectory() as directory, patch('experiments.lib.matched_preparation.audit_inputs', fixture_inputs), patch('experiments.lib.matched_cli.validate_comparison_inputs'):
            root=Path(directory); args=['--output-dir',directory]
            self.assertEqual(main('inputs',args),0)
            with patch('experiments.lib.matched_preparation.search',side_effect=ValueError('empty joint eligibility set')):
                self.assertEqual(main('static',args+['--resume']),1)
            with patch('experiments.lib.matched_preparation.train'):
                self.assertEqual(main('train',args+['--resume']),0)
            status=json.loads((root/'status.json').read_text())
            self.assertIn('train',status['completed'])
            self.assertNotIn('static',status['completed'])
            self.assertEqual(status['state'],'blocked/unqualified')
            self.assertIn('State: blocked/unqualified',(root/'completion-report.md').read_text())
    def test_recovered_episodes_are_part_of_completed_stage_hashes(self):
        with tempfile.TemporaryDirectory() as directory, patch('experiments.lib.matched_preparation.audit_inputs', fixture_inputs), patch('experiments.lib.matched_cli.validate_comparison_inputs'):
            root=Path(directory); args=['--output-dir',directory]
            self.assertEqual(main('inputs',args),0)
            episode=root/'static-episode-records/recovered.json'; episode.parent.mkdir(); episode.write_text('previous successful episode')
            def finish_search(*_): (root/'static-selection.json').write_text('{}')
            with patch('experiments.lib.matched_preparation.search',finish_search):
                self.assertEqual(main('static',args+['--resume']),0)
            status=json.loads((root/'status.json').read_text())
            self.assertIn('static-episode-records/recovered.json',status['completed']['static'])
            episode.write_text('changed')
            self.assertEqual(main('static',args+['--resume']),1)
    def test_dry_run_does_not_write_or_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'not-created'
            result=subprocess.run([sys.executable,str(ROOT/'experiments/run_matched_baseline_preparation.py'),'--output-dir',str(output),'--dry-run'],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            payload=json.loads(result.stdout)
            self.assertFalse(payload['execution'])
            self.assertEqual(payload['stages'],['inputs','static','train','calibrate','lstm','reference','verify','freeze'])
            self.assertFalse(output.exists())
    def test_training_requires_frozen_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,str(ROOT/'experiments/train_matched_lstm.py'),'--output-dir',directory],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            self.assertIn('prerequisites incomplete',result.stderr)
            self.assertFalse((Path(directory)/'lstm-training').exists())
            self.assertEqual(json.loads((Path(directory)/'status.json').read_text())['state'],'blocked/unqualified')
    def test_matrix_reads_hashes_and_has_exactly_thirty_cells(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); artifact=root/'static-plan.json'; artifact.write_text('fixture')
            (root/'freeze.json').write_text(json.dumps({'qualified_offline':True,'artifacts':{'static-plan.json':sha256(artifact)}}))
            rows=expand_matrix(root)
            self.assertEqual(len(rows),30)
            self.assertEqual(len({(r['controller'],r['workload'],r['seed']) for r in rows}),30)
            artifact.write_text('changed')
            with self.assertRaisesRegex(ValueError,'mismatch'): expand_matrix(root)
if __name__=='__main__': unittest.main()
