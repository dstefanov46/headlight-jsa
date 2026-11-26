"""Offline startup repair safety checks."""
import json
from pathlib import Path
import tempfile
import unittest

from experiments.scripts import prepare_revision_testbed as startup


def gateway():
    return '\n'.join(f'backend {backend}\n  server {member} 172.18.0.9:30080 check port 30021 weight 17'
                     for backend in ('auth', 'route', 'travel') for member in ('cluster2', 'cluster3'))


class FakeIO:
    def __init__(self):
        self.calls = []
        self.config = gateway()
        self.replicas = 0
        self.env = []
        self.args = []

    def run(self, argv, timeout=30):
        self.calls.append(argv)
        if argv[:2] == ['docker', 'inspect']:
            return 'true'
        if 'get' in argv and 'nodes' in argv:
            context = argv[argv.index('--context') + 1]
            return json.dumps({'items': [{'status': {'addresses': [{'type': 'InternalIP', 'address':
                {'karmada-host': '172.19.0.2', 'cluster2': '172.19.0.4', 'cluster3': '172.19.0.5'}[context]}]}}]})
        if 'get' in argv and 'service' in argv:
            return json.dumps({'spec': {'ports': [{'port': p, 'nodePort': n} for p, n in
                [(80, 31080), (15021, 31021), (8080, 31081), (9090, 31090)]]}})
        if 'get' in argv and 'configmap' in argv:
            return json.dumps({'kind': 'ConfigMap', 'metadata': {'name': 'trainticket-gateway-config'},
                               'data': {'haproxy.cfg': self.config, 'sensitive-other-key': 'do-not-save'}})
        if 'get' in argv and 'deployments' in argv:
            if argv[argv.index('--context') + 1] != 'cluster3':
                return json.dumps({"items": [{"metadata": {"name": "ts-route"}}, {"metadata": {"name": "unrelated"}}]})
            return json.dumps({'items': [{'metadata': {'name': 'ts-route'}}, {'kind': 'Deployment', 'metadata': {'name': 'ai-module-v2',
                'namespace': 'trainticket'}, 'spec': {'replicas': self.replicas, 'template': {'spec': {
                'containers': [{'name': 'ai-module-v2', 'image': 'local:existing',
                    'env': self.env + [{'name': 'SECRET', 'value': 'do-not-save'}], 'args': self.args}]}}}}]})
        return ''


class StartupTests(unittest.TestCase):
    def test_explicit_monitoring_namespaces_and_host_monitor_not_in_controller(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            config = Path(directory) / 'config.json'
            config.write_text(json.dumps({'prometheus': [
                {'context': c, 'namespace': 'custom-monitoring', 'service': 'member-prometheus', 'port': 9090}
                for c in ('cluster2', 'cluster3')] + [{'context': 'karmada-host',
                    'namespace': 'headlight-monitoring', 'service': 'host-prometheus', 'port': 9090}]}))
            output = Path(directory) / 'run'
            self.assertEqual(startup.main(['--output', str(output), '--config', str(config), '--execute'], io=io), 0)
            self.assertTrue(any('custom-monitoring' in c and 'member-prometheus' in c for c in io.calls))
            self.assertFalse(any('host-prometheus' in c for c in io.calls))
            env = json.loads((output / 'summary.json').read_text())['dependency_env']
            self.assertEqual(set(env), {'HEADLIGHT_KUBECONFIG', 'HEADLIGHT_ACTION_HANDLER_URL',
                                        'HEADLIGHT_PROMETHEUS_URL', 'HEADLIGHT_PREFLIGHT_PROMETHEUS_URL'})
            self.assertEqual(env['HEADLIGHT_PREFLIGHT_PROMETHEUS_URL'], 'http://172.19.0.5:31090')

    def test_application_readiness_waits_in_both_members(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            output = Path(directory) / 'run'
            self.assertEqual(startup.main(['--output', str(output), '--execute'], io=io), 0)
            waits = [c for c in io.calls if 'deployment/ts-route' in c and 'rollout' in c]
            self.assertEqual({c[c.index('--context') + 1] for c in waits}, {'cluster2', 'cluster3'})
            self.assertTrue(all('--timeout=180s' in c for c in waits))
            self.assertFalse(any('deployment/unrelated' in c for c in io.calls))
            self.assertIn('application-deployments-ready', json.loads((output / 'summary.json').read_text())['completed_steps'])

    def test_application_readiness_timeout_leaves_startup_incomplete(self):
        class Unready(FakeIO):
            def run(self, argv, timeout=30):
                if 'rollout' in argv and 'deployment/ts-route' in argv:
                    raise startup.StartupError('application-rollout-timeout')
                return super().run(argv, timeout)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'run'
            self.assertEqual(startup.main(['--output', str(output), '--execute'], io=Unready()), 1)
            report = json.loads((output / 'summary.json').read_text())
            self.assertFalse(report['live_success'])
            self.assertEqual(report['error'], 'application-rollout-timeout')

    def test_invalid_gateway_stops_before_patch(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            io.config = 'server cluster2 1.2.3.4:80 check port 81 weight 0'
            self.assertEqual(startup.main(['--output', str(Path(directory) / 'run'), '--execute'], io=io), 1)
            self.assertFalse(any('patch' in c or 'restart' in c for c in io.calls))

    def test_missing_container_never_recreated_or_started(self):
        class Missing(FakeIO):
            def run(self, argv, timeout=30):
                if argv[:2] == ['docker', 'inspect']:
                    self.calls.append(argv)
                    raise startup.StartupError('absent')
                return super().run(argv, timeout)
        with tempfile.TemporaryDirectory() as directory:
            io = Missing()
            self.assertEqual(startup.main(['--output', str(Path(directory) / 'run'), '--execute'], io=io), 1)
            self.assertFalse(any(c[:2] == ['docker', 'start'] for c in io.calls))

    def test_sensitive_prior_url_is_not_saved_or_modified(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            io.env = [{'name': 'HEADLIGHT_ACTION_HANDLER_URL', 'value': 'http://user:private-password@old/placements'}]
            output = Path(directory) / 'run'
            self.assertEqual(startup.main(['--output', str(output), '--execute'], io=io), 1)
            self.assertFalse(any('set' in c or 'scale' in c for c in io.calls))
            self.assertNotIn('private-password', ''.join(p.read_text() for p in output.glob('*.json')))

    def test_default_is_offline_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            self.assertEqual(startup.main(['--output', str(Path(directory) / 'run')], io=io), 0)
            self.assertEqual(io.calls, [])
            report = json.loads((Path(directory) / 'run/report.json').read_text())
            self.assertEqual(report['status'], 'planned')
            self.assertFalse(report['live_success'])

    def test_gateway_preserves_weights_and_validates_count(self):
        endpoints = {'cluster2': ('172.19.0.4', 31080, 31021), 'cluster3': ('172.19.0.5', 32080, 32021)}
        repaired = startup.repair_gateway_config(gateway(), endpoints)
        self.assertIn('server cluster3 172.19.0.5:32080 check port 32021 weight 17', repaired)
        self.assertEqual(repaired.count('weight 17'), 6)
        self.assertEqual(startup.repair_gateway_config(repaired, endpoints), repaired)
        with self.assertRaises(startup.StartupError):
            startup.repair_gateway_config(gateway() + '\nserver cluster2 1.2.3.4:80 check port 81 weight 0', endpoints)

    def test_execute_existing_only_and_sanitized_snapshots(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            output = Path(directory) / 'run'
            self.assertEqual(startup.main(['--output', str(output), '--execute'], io=io), 0)
            serialized = '\n'.join(json.dumps(call) for call in io.calls)
            self.assertNotIn('delete', serialized)
            self.assertNotIn('create', serialized)
            self.assertNotIn('build', serialized)
            self.assertIn('172.19.0.5:31090', serialized)
            self.assertIn('172.19.0.2:31081/placements', serialized)
            self.assertIn('replicas=1', serialized)
            self.assertNotIn('do-not-save', ''.join(p.read_text() for p in output.glob('*.json')))
            rollout = next(i for i, c in enumerate(io.calls) if 'deployment/karmada-apiserver' in c)
            repair = next(i for i, c in enumerate(io.calls) if str(startup.ROOT / 'experiments/repair_local_testbed_endpoints.sh') in c)
            self.assertLess(rollout, repair)

    def test_noop_skips_workload_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            io.replicas = 1
            io.config = startup.repair_gateway_config(gateway(), {
                'cluster2': ('172.19.0.4', 31080, 31021), 'cluster3': ('172.19.0.5', 31080, 31021)})
            io.env = [{'name': 'HEADLIGHT_ACTION_HANDLER_URL', 'value': 'http://172.19.0.2:31081/placements'},
                      {'name': 'HEADLIGHT_PROMETHEUS_URL', 'value': 'http://172.19.0.4:31090,http://172.19.0.5:31090'}]
            self.assertEqual(startup.main(['--output', str(Path(directory) / 'run'), '--execute'], io=io), 0)
            self.assertFalse(any('restart' in c or 'set' in c or 'scale' in c or 'patch' in c for c in io.calls))

    def test_conflicting_cli_urls_fail_safely(self):
        with tempfile.TemporaryDirectory() as directory:
            io = FakeIO()
            io.args = ['--action-handler-url=http://stale:8080/placements']
            output = Path(directory) / 'run'
            self.assertEqual(startup.main(['--output', str(output), '--execute'], io=io), 1)
            self.assertFalse(any('set' in c or 'scale' in c for c in io.calls))
            self.assertEqual(json.loads((output / 'report.json').read_text())['error'], 'conflicting-cli-url-override')


if __name__ == '__main__':
    unittest.main()
