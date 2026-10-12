import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.scripts.prepare_matched_evaluation_testbed import mounted_kind_config, preparation_plan, prepare
from experiments import run_experiment as runner
from experiments.scripts import prepare_matched_evaluation_testbed as preparation


class MatchedTestbedPreparationTests(unittest.TestCase):
    def test_kind_nodes_mount_the_checkout_read_only(self):
        config = mounted_kind_config()
        self.assertIn('max-pods: "250"', config['kubeadmConfigPatches'][0])
        for node in config['nodes']:
            self.assertIn({'hostPath': str(ROOT), 'containerPath': str(ROOT), 'readOnly': True}, node['extraMounts'])

    def test_plan_never_launches_experiments(self):
        state = ROOT / 'results/matched-baselines-v2/testbeds/test-plan-only'
        for controller in ('static', 'lstm'):
            plan = preparation_plan(controller, state)
            self.assertFalse(plan['launches_evaluation'])
            self.assertFalse(plan['launches_policy_search'])
            self.assertEqual(plan['workload_capacity'], 4)
            self.assertEqual(plan['creates_lstm_kubeconfig_secret'], controller == 'lstm')

    def test_invalid_state_directory_does_not_contact_testbed(self):
        with patch('subprocess.run') as run:
            with self.assertRaises(ValueError):
                prepare('static', ROOT / 'experiments')
            run.assert_not_called()

    def test_missing_tools_do_not_create_state_or_contact_testbed(self):
        state = ROOT / 'results/matched-baselines-v2/testbeds/test-no-tools'
        with patch('shutil.which', return_value=None), patch('subprocess.run') as run:
            with self.assertRaisesRegex(RuntimeError, 'install these host tools'):
                prepare('static', state)
            run.assert_not_called()
            self.assertFalse(state.exists())

    def test_lstm_preparation_discovers_endpoints_and_writes_clean_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            assets = root / 'experiments/assets/matched-baselines-v2'
            shutil.copytree(ROOT / 'experiments/assets/matched-baselines-v2', assets)
            kind_config = root / 'experiments/testbed/kind/single-node.yaml'
            kind_config.parent.mkdir(parents=True)
            shutil.copy2(ROOT / 'experiments/testbed/kind/single-node.yaml', kind_config)
            python = root / '.venv/bin/python'
            python.parent.mkdir(parents=True)
            python.touch()
            state = root / 'results/matched-baselines-v2/testbeds/lstm-test'
            calls = []
            def command(command, **kwargs):
                calls.append(command)
                response = ''
                if 'nodes' in command:
                    response = json.dumps({'items': [{'status': {'addresses': [{'type': 'InternalIP', 'address': '172.18.0.3'}]}}]})
                elif 'get' in command and 'service' in command:
                    response = json.dumps({'spec': {'ports': [{'port': 9090, 'nodePort': 30090}, {'port': 8080, 'nodePort': 30080}]}})
                elif 'secret' in command:
                    response = 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: test\n'
                elif '%{http_code}' in command:
                    response = '404'
                return SimpleNamespace(stdout=response, returncode=0)
            with patch.object(preparation, 'ROOT', root), patch('shutil.which', return_value='/bin/tool'), \
                 patch.object(preparation.subprocess, 'run', side_effect=command):
                prepare('lstm', state)
            self.assertTrue(any(c[:4] == ['kind', 'load', 'docker-image', 'headlight-lstm-matched:preparation'] for c in calls))
            self.assertTrue(any('pod-kubeconfig-trainticket' in c for c in calls))
            environment = state / 'campaign-env.sh'
            subprocess.run(['bash', '-n', str(environment)], check=True)
            subprocess.run(['bash', '-c', 'set -euo pipefail; source "$1"; test -z "${HEADLIGHT_EXPERIMENT_OUTPUT_DIR+x}"; '
                            'test "$HEADLIGHT_ACTION_HANDLER_URL" = http://172.18.0.3:30080/placements; '
                            'test "$HEADLIGHT_EVALUATION_CAPACITY" = 4', 'test-env', str(environment)],
                           env={**os.environ, 'HEADLIGHT_EXPERIMENT_OUTPUT_DIR': 'stale-output'}, check=True)
            record = json.loads((state / 'preparation.json').read_text())
            self.assertEqual(record['status'], 'infrastructure-prepared')
            self.assertTrue(record['policy_selection_and_live_controller_validation_pending'])

    def test_runner_binds_amendment_before_seed_preflight(self):
        for family in ('static', 'lstm'):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as temporary:
                artifact_dir = ROOT / 'results/matched-baselines-v2' / (
                    'static-14-three-case-amendment-001' if family == 'static' else 'lstm-provisional-three-case-001')
                protocol = ROOT / 'experiments/configs/protocols' / (
                    'matched-baselines-v2-static-3case-amendment.json' if family == 'static' else 'matched-baselines-v2-lstm-amendment.json')
                validator = 'experiments.lib.matched_' + family + '_amendment.validate_' + family + '_amendment'
                observed = []
                def seed_preflight(*args):
                    observed.append(os.environ.get('HEADLIGHT_MATCHED_FREEZE_DIR'))
                argv = ['run_experiment.py', '--run', f'experiments/configs/runs/{family}-matched__gradual-ramp__multi-cluster-static.yaml',
                        '--seeds', '101', '--allow-provisional-' + family + '-amendment']
                with patch.dict(os.environ, {'HEADLIGHT_EXPERIMENT_OUTPUT_DIR': temporary}), \
                     patch.object(sys, 'argv', argv), \
                     patch(validator, return_value={'amendment_config_path': str(protocol)}), \
                     patch.object(runner, 'environment', return_value={}), \
                     patch.object(runner, 'run_one_seed', side_effect=seed_preflight):
                    os.environ.pop('HEADLIGHT_MATCHED_FREEZE_DIR', None)
                    self.assertEqual(runner.main(), 0)
                self.assertEqual(observed, [str(artifact_dir)])


if __name__ == '__main__':
    unittest.main()
