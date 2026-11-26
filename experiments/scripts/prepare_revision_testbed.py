#!/usr/bin/env python3
"""Restart and repair the existing revision VM testbed. Offline plan by default.

This does not create clusters, rebuild images, or install components. Run on the
Ubuntu VM with passwordless sudo (or as root), and a unique evidence directory.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from urllib.parse import urlsplit

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.scripts import preflight_capture as preflight

ROOT = Path(__file__).resolve().parents[2]
PHYSICAL = ('karmada-host', 'cluster1', 'cluster2', 'cluster3')


class StartupError(Exception):
    """Public classification only. Never include subprocess output."""


class LiveIO:
    def run(self, argv, timeout=30):
        try:
            process = subprocess.Popen(argv, cwd=ROOT, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, start_new_session=os.name == 'posix')
            try:
                stdout, stderr = process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                # Endpoint repair starts bounded background port-forward helpers.
                # Kill the owned process group as well as its shell on timeout.
                if os.name == 'posix':
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.communicate()
                raise
        except subprocess.TimeoutExpired as exc:
            raise StartupError('command-timeout') from exc
        except OSError as exc:
            raise StartupError('command-unavailable') from exc
        if process.returncode:
            raise StartupError(preflight.classify_error(stderr))
        return stdout.strip()


def repair_gateway_config(config, endpoints):
    """Replace only server address/check port, preserving weights and policy."""
    for member, (address, http, health) in endpoints.items():
        pattern = re.compile(r'^(\s*server\s+' + re.escape(member)
                             + r'\s+)(\S+)(\s+check\s+port\s+)(\d+)([^\r\n]*)$', re.M)
        all_entries = re.findall(r'^\s*server\s+' + re.escape(member) + r'\s+', config, re.M)
        if len(all_entries) != 3 or len(pattern.findall(config)) != 3:
            raise StartupError('gateway-must-have-exactly-three-valid-entries-per-member')
        host = f'[{address}]' if ':' in address else address
        config = pattern.sub(lambda m: f'{m[1]}{host}:{http}{m[3]}{health}{m[5]}', config)
    return config


class Preparation:
    def __init__(self, output, config, io):
        self.output, self.config, self.io = output, config, io
        self.kubeconfig = str(Path(os.environ.get('HEADLIGHT_KUBECONFIG',
                                      ROOT / '.kube/headlight-testbed.config')).resolve())
        self.summary = {'status': 'incomplete', 'live_success': False, 'completed_steps': [],
                        'dependency_env': {'HEADLIGHT_KUBECONFIG': self.kubeconfig}}

    def save(self, name, item):
        path = self.output / (name + '.json')
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(item, handle, indent=2)
            handle.write('\n')

    def kubectl(self, context, *args, timeout=30):
        return self.io.run(['kubectl', '--kubeconfig', self.kubeconfig,
                            '--context', context, '--request-timeout=10s', *args], timeout=timeout)

    def get(self, context, *args):
        try:
            return json.loads(self.kubectl(context, 'get', *args, '-o', 'json'))
        except (ValueError, KeyError, TypeError) as exc:
            raise StartupError('invalid-kubernetes-json') from exc

    def node_ip(self, context):
        nodes = self.get(context, 'nodes').get('items', [])
        if len(nodes) != 1:
            raise StartupError('expected-one-existing-kind-node')
        addresses = [a['address'] for a in nodes[0]['status']['addresses'] if a['type'] == 'InternalIP']
        if len(addresses) != 1:
            raise StartupError('ambiguous-node-internal-ip')
        try:
            return str(ipaddress.ip_address(addresses[0]))
        except ValueError as exc:
            raise StartupError('invalid-node-internal-ip') from exc

    def node_port(self, context, namespace, service, port):
        item = self.get(context, 'service', service, '-n', namespace)
        ports = [p.get('nodePort') for p in item['spec']['ports'] if p.get('port') == port]
        if len(ports) != 1 or type(ports[0]) is not int or not 1 <= ports[0] <= 65535:
            raise StartupError('missing-nodeport-use-existing-explicit-nodeport-service')
        return ports[0]

    def service_url(self, ref):
        if 'url' in ref:
            raise StartupError('startup-requires-explicit-monitoring-service-references')
        ip = self.node_ip(ref['context'])
        port = self.node_port(ref['context'], ref['namespace'], ref['service'], ref['port'])
        return f'http://{("[" + ip + "]") if ":" in ip else ip}:{port}'

    def wait(self, context, *args):
        self.kubectl(context, *args, '--timeout=180s', timeout=190)

    def execute(self):
        # Noninteractive privilege escalation. Inherited private umask also protects
        # the older endpoint-repair script's own credential-bearing backups.
        privileged = [] if hasattr(os, 'geteuid') and os.geteuid() == 0 else ['sudo', '-n']
        self.io.run(privileged + ['systemctl', 'start', 'docker'], timeout=60)
        self.io.run(privileged + ['sysctl', '-w', 'fs.inotify.max_user_instances=8192',
                                 'fs.inotify.max_user_watches=1048576'])
        names = [c + '-control-plane' for c in PHYSICAL] + ['headlight-karmada-api-proxy']
        # Inspect all prerequisites first. Never recreate a missing node or proxy.
        states = {}
        for name in names:
            try:
                states[name] = self.io.run(['docker', 'inspect', '-f', '{{.State.Running}}', name])
            except StartupError as exc:
                raise StartupError('existing-container-missing-or-unavailable-restore-existing-testbed') from exc
        for name, state in states.items():
            if state not in ('true', 'false'):
                raise StartupError('invalid-container-state')
            if state == 'false':
                self.io.run(['docker', 'start', name], timeout=60)
        Path(self.kubeconfig).parent.mkdir(parents=True, exist_ok=True)
        for context in PHYSICAL:
            self.io.run(['kind', 'export', 'kubeconfig', '--name', context,
                         '--kubeconfig', self.kubeconfig])
            # set-context refreshes an existing alias safely, with the identities
            # exported by Kind, including on repeat invocations.
            self.io.run(['kubectl', '--kubeconfig', self.kubeconfig, 'config', 'set-context', context,
                         '--cluster=kind-' + context, '--user=kind-' + context])
            self.kubectl(context, 'wait', 'node/' + context + '-control-plane',
                         '--for=condition=Ready', '--timeout=300s', timeout=310)
        self.summary['completed_steps'].append('existing-containers-and-physical-apis')
        self.wait('karmada-host', '-n', 'karmada-system', 'rollout', 'status', 'deployment/karmada-apiserver')
        self.io.run(['bash', str(ROOT / 'experiments/repair_local_testbed_endpoints.sh')], timeout=300)
        self.summary['completed_steps'].append('karmada-endpoints')
        self.repair_gateway()
        self.repair_ai()
        self.wait_applications()
        self.summary.update(status='complete', live_success=True)

    def wait_applications(self):
        namespace = self.config['namespace']
        for context in ('cluster2', 'cluster3'):
            deployments = self.get(context, 'deployments', '-n', namespace)
            names = sorted(item['metadata']['name'] for item in deployments['items']
                           if item['metadata']['name'].startswith('ts-'))
            if not names:
                raise StartupError('application-deployments-missing-' + context)
            for name in names:
                self.wait(context, '-n', namespace, 'rollout', 'status', 'deployment/' + name)
        self.summary['completed_steps'].append('application-deployments-ready')

    def repair_gateway(self):
        endpoints = {c: (self.node_ip(c),
            self.node_port(c, 'istio-system', 'istio-ingressgateway', 80),
            self.node_port(c, 'istio-system', 'istio-ingressgateway', 15021)) for c in ('cluster2', 'cluster3')}
        ns = self.config['namespace']
        item = self.get('cluster1', 'configmap', 'trainticket-gateway-config', '-n', ns)
        config = item.get('data', {}).get('haproxy.cfg')
        if not isinstance(config, str):
            raise StartupError('missing-haproxy-config')
        repaired = repair_gateway_config(config, endpoints)
        if repaired != config:
            snapshot = preflight.safe_item(item)
            snapshot['data'] = {'haproxy.cfg': config}
            self.save('gateway-before', snapshot)
            self.kubectl('cluster1', '-n', ns, 'patch', 'configmap', 'trainticket-gateway-config',
                         '--type=merge', '-p', json.dumps({'data': {'haproxy.cfg': repaired}}))
            self.kubectl('cluster1', '-n', ns, 'rollout', 'restart', 'deployment/trainticket-gateway')
        self.wait('cluster1', '-n', ns, 'rollout', 'status', 'deployment/trainticket-gateway')
        self.summary['gateway_changed'] = repaired != config
        self.summary['completed_steps'].append('gateway-endpoints')

    def repair_ai(self):
        monitor_refs = self.config.get('prometheus') or [dict(context=c, namespace='monitoring',
            service='prometheus-kube-prometheus-prometheus', port=9090) for c in ('cluster2', 'cluster3')]
        # Controller metrics cover members only. Host monitoring remains available
        # to preflight without being added to the controller's metric aggregation.
        refs = [r for r in monitor_refs if r['context'] in ('cluster2', 'cluster3')]
        if {r['context'] for r in refs} != {'cluster2', 'cluster3'} or len(refs) != 2:
            raise StartupError('require-one-monitoring-service-per-member')
        urls = {r['context']: self.service_url(r) for r in refs}
        handler_ref = dict(context='karmada-host', namespace='actions-handler-system', port=8080)
        try:
            handler = self.service_url(dict(handler_ref, service='actions-handler-nodeport'))
        except StartupError as exc:
            if str(exc) not in ('absent', 'missing-nodeport-use-existing-explicit-nodeport-service'):
                raise
            handler = self.service_url(dict(handler_ref, service='actions-handler'))
        desired = {'HEADLIGHT_ACTION_HANDLER_URL': handler + '/placements',
                   'HEADLIGHT_PROMETHEUS_URL': ','.join(urls[c] for c in ('cluster2', 'cluster3'))}
        self.summary['dependency_env'].update(desired)
        self.summary['dependency_env']['HEADLIGHT_PREFLIGHT_PROMETHEUS_URL'] = urls['cluster3']
        selector = self.config['components'].get('ai-module', {})
        contexts = [selector['context']] if selector else list(PHYSICAL)
        found = []
        for context in contexts:
            namespace = selector.get('namespace', self.config['namespace'])
            for item in self.get(context, 'deployments', '-n', namespace).get('items', []):
                if selector:
                    match = preflight.matches(item.get('metadata', {}).get('labels', {}), selector['labels'])
                else:
                    match = item.get('metadata', {}).get('name') in ('ai-module-v2', 'ai-module')
                if match:
                    found.append((context, namespace, item))
        if len(found) != 1:
            raise StartupError('require-exactly-one-existing-ai-deployment-use-component-selector')
        context, namespace, item = found[0]
        containers = item['spec']['template']['spec']['containers']
        containers = [c for c in containers if c['name'] == selector.get('container', item['metadata']['name'])]
        if len(containers) != 1:
            raise StartupError('ambiguous-ai-container-use-component-selector')
        container = containers[0]
        argv = container.get('command', []) + container.get('args', [])
        for flag, env in (('--action-handler-url', 'HEADLIGHT_ACTION_HANDLER_URL'),
                          ('--prometheus-url', 'HEADLIGHT_PROMETHEUS_URL')):
            for index, arg in enumerate(argv):
                if arg == flag or arg.startswith(flag + '='):
                    value = arg.split('=', 1)[1] if '=' in arg else (argv[index + 1] if index + 1 < len(argv) else None)
                    if value != desired[env]:
                        raise StartupError('conflicting-cli-url-override')
        actual = {e['name']: e.get('value') for e in container.get('env', [])}
        changes = {name: value for name, value in desired.items() if actual.get(name) != value}
        scale = item['spec'].get('replicas', 1) != 1
        if changes or scale:
            old_env = [e for e in container.get('env', []) if e['name'] in desired]
            for entry in old_env:
                if 'value' not in entry:
                    continue  # A Secret reference does not disclose its value.
                for endpoint in entry['value'].split(','):
                    url = urlsplit(endpoint)
                    if (url.scheme not in ('http', 'https') or not url.hostname
                            or url.username or url.password or url.query or url.fragment):
                        raise StartupError('unsafe-prior-dependency-url-cannot-snapshot')
            snapshot = preflight.safe_item(item)
            # Exact prior values of only fields this helper can modify. Unknown
            # environment values, args, annotations and Secret references stay out.
            snapshot['modified_fields'] = {'replicas': item['spec'].get('replicas', 1),
                'container': container['name'], 'env': old_env}
            self.save('ai-before', snapshot)
            target = 'deployment/' + item['metadata']['name']
            if changes:
                self.kubectl(context, '-n', namespace, 'set', 'env', target, '--containers=' + container['name'],
                             *[f'{name}={value}' for name, value in changes.items()])
            if scale:
                self.kubectl(context, '-n', namespace, 'scale', target, '--replicas=1')
        self.wait(context, '-n', namespace, 'rollout', 'status', 'deployment/' + item['metadata']['name'])
        self.summary.update(ai_env_changed=bool(changes), ai_replicas_changed=scale)
        self.summary['completed_steps'].append('ai-dependencies-and-one-replica')


def main(argv=None, io=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    try:
        config = preflight.load_config(args.config)
        args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    except (ValueError, OSError):
        print('STARTUP_INCOMPLETE invalid-config-or-output-not-unique', file=sys.stderr)
        return 1
    preparation = Preparation(args.output, config, io or LiveIO())
    old_umask = os.umask(0o077)
    try:
        if args.execute:
            preparation.execute()
        else:
            preparation.summary.update(status='planned', plan=[
                'Start Docker and set host inotify limits using noninteractive sudo.',
                'Start existing Kind nodes and existing Karmada proxy only.',
                'Export physical kubeconfigs and refresh named contexts, wait up to 300s per node.',
                'Wait for host Karmada API deployment before existing endpoint repair.',
                'Discover current node addresses and NodePorts, repair gateway only if changed.',
                'Refresh only two AI dependency env values and restore one replica, wait up to 180s.',
                'Wait up to 180s per ts- application Deployment in both member clusters before preflight.',
                'Fail on conflicting CLI URL overrides. Save private safe snapshots before changes.'])
    except StartupError as exc:
        preparation.summary.update(error=str(exc), action='Restore the named existing prerequisites or correct explicit component/service configuration, then use a new output directory. For conflicting CLI URLs, explicitly correct the deployment URL arguments before retrying.')
    except (KeyError, TypeError, ValueError, OSError):
        preparation.summary['error'] = 'invalid-or-unavailable-testbed-state'
    finally:
        preparation.save('summary', preparation.summary)
        preparation.save('report', preparation.summary)
        os.umask(old_umask)
    print('STARTUP_' + preparation.summary['status'].upper() + ' ' + str(args.output))
    return 0 if preparation.summary['status'] in ('planned', 'complete') else 1


if __name__ == '__main__':
    raise SystemExit(main())
