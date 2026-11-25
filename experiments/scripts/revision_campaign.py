#!/usr/bin/env python3
"""Run the reduced manuscript campaign, with immutable attempts and safe resume."""
import argparse
import csv
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_CONFIG = ROOT / 'results/preflight-ai-restoration/proposed-capture-config.json'
SCENARIOS = ('normal', 'stale-status', 'insufficient-capacity', 'restart', 'partition')


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024*1024), b''):
            result.update(chunk)
    return result.hexdigest()


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    os.replace(temporary, path)


def make_plan(config, seed=101, fault_config=None, prepare=True):
    capture = json.loads(Path(config).read_text())
    ai=capture.get('components',{}).get('ai-module',{})
    if capture.get('namespace','trainticket')!='trainticket' or ai.get('context','cluster3')!='cluster3' or ai.get('namespace','trainticket')!='trainticket' or ai.get('labels',{}).get('app','ai-module-v2')!='ai-module-v2':
        raise ValueError('this campaign requires the frozen cluster3/trainticket/ai-module-v2 topology')
    scripts = ROOT / 'experiments/scripts' 
    def stage(name, script, options=(), result='summary.json', budget=1800):
        return {'name': name, 'command': [sys.executable, str(scripts/script), '--output', '{output}', *options],
                'result_file': result, 'timeout_seconds': budget}
    stages = []
    if prepare:
        stages.append(stage('startup', 'prepare_revision_testbed.py', ['--config', str(config), '--execute']))
    stages += [
        {'name': 'preflight', 'command': ['bash', str(scripts/'preflight_headlight_v2_vm.sh'),
         '--capture', '--output', '{output}', '--config', str(config)], 'result_file': 'summary.json', 'timeout_seconds': 900},
        stage('predictive-readiness', 'predictive_readiness.py', budget=120),
        stage('measured-pair', 'revision_measured_pair.py', ['--config', str(config), '--seed', str(seed), '--execute'],
              result='status.json', budget=7200)]
    for scenario in SCENARIOS:
        args = ['--scenario', scenario, '--execute']
        if fault_config:
            args += ['--config', str(fault_config)]
        stages.append(stage('crp-'+scenario, 'revision_crp_trials.py', args, budget=1800))
    return {'schema_version': 'headlight.revision-campaign/v1', 'seed': seed, 'stages': stages,
            'monitoring_config': str(config), 'monitoring_config_sha256': digest(config),
            'fault_config': str(fault_config) if fault_config else None,
            'fault_config_sha256': digest(fault_config) if fault_config else None,
            'scope': 'One descriptive flash-crowd Headlight/HPA pair plus five CRP scenarios; no new 60-run matrix.',
            'configured_workload_seconds': 2*(480+1200),
            'acceptance': 'Verified collection and cleanup; poor performance, client errors and observed stalls are results.'}


class InputContractError(ValueError):
    pass


class RealRunner:
    def prepare(self, env):
        import yaml, numpy, torch  # Use the same installed interpreter for child runners.
        from experiments.scripts.frozen_headlight_v2_source import verify_assets
        verify_assets(ROOT)
        env = inherited_environment(env)
        kube=env.get('HEADLIGHT_KUBECONFIG') or env.get('KUBECONFIG') or str(ROOT/'.kube/headlight-testbed.config')
        if not Path(kube).is_file():
            raise InputContractError('missing-kubeconfig')
        env['HEADLIGHT_KUBECONFIG']=str(Path(kube).resolve())
        env['KUBECONFIG']=env['HEADLIGHT_KUBECONFIG']
        canary=env.get('HEADLIGHT_V2_SHADOW_EVIDENCE')
        if not canary or not Path(canary).is_file():
            raise InputContractError('missing-shadow-evidence-see-runbook')
        return env

    def run(self, stage, output, env):
        command = [str(output) if a == '{output}' else a for a in stage['command']]
        # Child scripts require their output directory not to exist.
        log = output.parent / (stage['name']+'.log')
        with log.open('wb') as handle:
            process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT,
                                       start_new_session=os.name == 'posix')
            try:
                return process.wait(timeout=stage['timeout_seconds'])
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                if os.name == 'posix':
                    os.killpg(process.pid, signal.SIGINT)
                else:
                    process.terminate()
                try:
                    process.wait(timeout=180)
                except subprocess.TimeoutExpired:
                    if os.name == 'posix':
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                    process.wait()
                return 124


def classify(stage, code, evidence):
    status = evidence.get('status')
    if stage['name'] in ('preflight', 'predictive-readiness') and status is None:
        status = 'complete' if evidence.get('passed') is True else 'incomplete'
        if stage['name'] == 'predictive-readiness' and status == 'incomplete':
            # An idle application can legitimately lack request metrics. Endpoint
            # failures block the measured arm; input freshness remains reported.
            pods = evidence.get('pods', [])
            endpoints = [e for p in pods for e in p.get('endpoints', [])]
            allowed_models={'ok','predictive-input-stale'}
            def idle_gap(p):
                runtime=p.get('runtime',{})
                services=runtime.get('services',[])
                deps=p.get('endpoints',[])
                return (runtime.get('fresh_decision') is True and runtime.get('bundle_matches') is True
                    and bool(services) and {e.get('kind') for e in deps}=={'prometheus','actions-handler-tcp'}
                    and all(e.get('passed') for e in deps)
                    and all(s.get('status') in ('fresh','masked-inputs','predictive-input-stale')
                        and s.get('model_status') in allowed_models and not s.get('capture_error')
                        and not s.get('inference_error') for s in services))
            if evidence.get('instance_stable') is True and pods and all(idle_gap(p) for p in pods):
                status = 'observed-input-gap'
    if status == 'restoration-unconfirmed' or evidence.get('cleanup_verified') is False:
        return 'restoration-unconfirmed'
    if code == 0 and status == 'complete':
        return 'complete'
    if status == 'observed-input-gap':
        return status
    if stage['name'] == 'measured-pair' or stage['name'].startswith('crp-'):
        if not evidence or code == 124:
            return 'restoration-unconfirmed'
    return 'incomplete'


def inherited_environment(env):
    env = dict(env)
    if env.get('HEADLIGHT_KUBECONFIG'):
        env['KUBECONFIG'] = env['HEADLIGHT_KUBECONFIG']
    if env.get('HEADLIGHT_PROMETHEUS_URL'):
        env['HEADLIGHT_CONTROLLER_PROMETHEUS_URL'] = env['HEADLIGHT_PROMETHEUS_URL']
    # Reuse real pre-existing canary evidence, never manufacture a passed file.
    if not env.get('HEADLIGHT_V2_SHADOW_EVIDENCE'):
        lock = json.loads((ROOT/'experiments/configs/live-v2/runtime-lock.json').read_text())
        bundle = lock['bundle']['bundle_id']
        candidates = sorted((ROOT/'results/headlight-v2-live').rglob('shadow-smoke.ok'))
        for path in candidates:
            text = path.read_text(encoding='utf-8')
            if 'bundle_id='+bundle in text and 'status=passed' in text:
                env['HEADLIGHT_V2_SHADOW_EVIDENCE'] = str(path)
                break
    return env


def load_resume(path, plan, seen=None, recovery_receipt=None):
    if not path:
        return {}
    resume_root = Path(path).resolve()
    seen = set() if seen is None else seen
    if resume_root in seen:
        raise ValueError('cyclic resume ancestry')
    seen.add(resume_root)
    source = json.loads((resume_root/'summary.json').read_text())
    verified=set()
    for line in (resume_root/'SHA256SUMS').read_text().splitlines():
        sha, relative = line.split(None, 1)
        artifact = (resume_root/relative.strip()).resolve()
        if not artifact.is_relative_to(resume_root) or digest(artifact) != sha:
            raise ValueError('resume artifact changed')
        verified.add(artifact)
    recovery = None
    if recovery_receipt:
        recovery=json.loads(Path(recovery_receipt).read_text())
        journal=Path(recovery.get('source_journal','')).resolve()
        unsafe=source.get('active_stage') or next((a['stage'] for a in reversed(source['attempts']) if a['status']=='restoration-unconfirmed'),None)
        if (recovery.get('status')!='complete' or recovery.get('restoration_errors')
                or journal not in verified or not unsafe or not unsafe.startswith('crp-') or not journal.is_relative_to(resume_root/unsafe) or not journal.is_file()
                or digest(journal)!=recovery.get('source_journal_sha256')):
            raise ValueError('invalid or unrelated recovery receipt')
    if source.get('active_stage') and recovery is None:
        raise ValueError('previous campaign has an unfinished stage; inspect cleanup before resume')
    old = source['plan']
    for name in ('seed', 'monitoring_config_sha256', 'fault_config_sha256'):
        if old[name] != plan[name]:
            raise ValueError('resume configuration differs: '+name)
    if source['status'] == 'restoration-unconfirmed' and recovery is None:
        raise ValueError('restore the unresolved child first; do not resume an unsafe campaign')
    if source.get('resume_from'):
        load_resume(source['resume_from'], plan, seen, source.get('recovery_receipt'))
    success = {}
    for attempt in source['attempts']:
        if attempt['status'] not in ('complete', 'reused'):
            continue
        receipt = Path(attempt['result_path'])
        if not receipt.is_file() or digest(receipt) != attempt['result_sha256']:
            raise ValueError('resume evidence changed: '+attempt['stage'])
        success[attempt['stage']] = attempt
    return success


def write_analysis(output, campaign):
    analysis = {"scope": campaign["plan"]["scope"], "resource_rows": [], "fault_trials": [],
                "limitations": ["Shared control-plane costs are not causally isolated incremental overhead.",
                                "A single seed supplies descriptive evidence only.",
                                "Historical unknown attempts and outcomes remain unknown.",
                                "Forecast and action lifecycle evidence require assessment of retained child artifacts; acknowledgements are not convergence."]}
    for attempt in campaign["attempts"]:
        evidence = attempt.get("evidence", {})
        if attempt["stage"] == "measured-pair":
            arms=evidence.get("arms", [])
            if not arms:
                arms=[{"arm":p.parent.parent.name,"observation_summary":str(p)}
                      for p in Path(attempt["result_path"]).parent.glob("*/revision-observation/summary.json")]
            for arm in arms:
                observation = Path(arm["observation_summary"])
                if observation.is_file():
                    observed = json.loads(observation.read_text())
                    for row in observed.get("resources", {}).get("components", []):
                        analysis["resource_rows"].append({"arm": arm["arm"], **row})
        if attempt["stage"].startswith("crp-"):
            analysis["fault_trials"].extend(evidence.get("trials", []))
    save(output/'analysis.json', analysis)
    with (output/'resource-comparison.csv').open('w',newline='',encoding='utf-8') as handle:
        fields=['arm','component','cpu_seconds','mean_working_set_bytes']
        writer=csv.DictWriter(handle,fieldnames=fields)
        writer.writeheader()
        for row in analysis['resource_rows']:
            writer.writerow({key:row.get(key) for key in fields})
    return analysis


def run_campaign(output, execute=False, seed=101, config=DEFAULT_CONFIG, fault_config=None,
                 prepare=True, resume_from=None, runner=None, recovery_receipt=None):
    if seed not in range(101,106):
        raise ValueError('seed must be 101 through 105')
    config = Path(config).resolve()
    plan = make_plan(config, seed, fault_config, prepare)
    reused = load_resume(resume_from, plan, recovery_receipt=recovery_receipt)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    save(output/'plan.json', plan)
    result = {'status': 'planned' if not execute else 'running', 'plan': plan, 'attempts': [],
              'resume_from': str(Path(resume_from).resolve()) if resume_from else None, 'active_stage': None, 'recovery_receipt': str(Path(recovery_receipt).resolve()) if recovery_receipt else None}
    def event(kind, **fields):
        with (output/'attempts.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps({'event': kind, 'timestamp': time.time(), **fields})+'\n')
            handle.flush()
            os.fsync(handle.fileno())
    event('campaign-started', execute=execute)
    runner = runner or RealRunner()
    env = dict(os.environ)
    try:
        if execute:
            if hasattr(runner,'prepare'):
                env=runner.prepare(env)
            for stage in plan['stages']:
                name = stage['name']
                # Testbed conditions must be rechecked even when completed
                # scientific cells are reused after a VM shutdown.
                if name in reused and (name == 'measured-pair' or name.startswith('crp-')):
                    result['attempts'].append({**reused[name], 'status': 'reused'})
                    event('stage-reused', stage=name)
                    continue
                destination = output/name
                event('stage-started', stage=name, output=str(destination))
                result['active_stage'] = name
                save(output/'summary.json', result)
                code = runner.run(stage, destination, env)
                receipt = destination/stage['result_file']
                evidence = json.loads(receipt.read_text()) if receipt.is_file() else {}
                status = classify(stage, code, evidence)
                attempt = {'stage': name, 'status': status, 'returncode': code,
                           'result_path': str(receipt), 'result_sha256': digest(receipt) if receipt.is_file() else None,
                           'evidence': evidence}
                result['attempts'].append(attempt)
                result['active_stage'] = None
                event('stage-finished', stage=name, status=status, returncode=code)
                save(output/'summary.json', result)
                if name == 'startup' and status == 'complete':
                    allowed = {'HEADLIGHT_ACTION_HANDLER_URL', 'HEADLIGHT_PROMETHEUS_URL',
                               'HEADLIGHT_PREFLIGHT_PROMETHEUS_URL', 'HEADLIGHT_KUBECONFIG'}
                    env.update({k:v for k,v in evidence.get('dependency_env',{}).items() if k in allowed})
                if status == 'restoration-unconfirmed':
                    result['status'] = status
                    break
                if name in ('startup', 'preflight', 'predictive-readiness', 'crp-normal') and status == 'incomplete':
                    result['status'] = 'incomplete'
                    break
                env = inherited_environment(env)
            else:
                result['status'] = 'complete' if all(a['status'] in ('complete','reused','observed-input-gap') for a in result['attempts']) else 'incomplete'
    except BaseException as exc:
        result['error_type'] = type(exc).__name__
        if isinstance(exc,InputContractError):
            result['error_code'] = str(exc)
        # If a live mutating child failed without a receipt, its terminal state
        # is unknown. Preserve the ledger and require explicit inspection.
        if execute and (result.get('active_stage') == 'measured-pair' or str(result.get('active_stage','')).startswith('crp-') or (result['attempts'] and result['attempts'][-1]['status'] == 'restoration-unconfirmed')):
            result['status'] = 'restoration-unconfirmed'
        elif execute:
            result['status'] = 'incomplete'
        if isinstance(exc, KeyboardInterrupt):
            result['interrupted'] = True
    finally:
        save(output/'summary.json', result)
        analysis=write_analysis(output,result)
        lines = ['# Manuscript revision campaign', '', 'Status: '+result['status'], '', plan['scope'], '',
                 '| Stage | Outcome |', '|---|---|']
        lines += ['| '+a['stage']+' | '+a['status']+' |' for a in result['attempts']]
        lines += ['', '| CRP scenario | Observed outcome | Minimum available | Sampled seconds below 10 | Client failures (all observed phases) |', '|---|---|---:|---:|---:|']
        lines += [f"| {t.get('scenario')} | {t.get('outcome')} | {t.get('minimum_available')} | {t.get('sampled_seconds_below_10')} | {t.get('client_failures')} |" for t in analysis['fault_trials']]
        lines += ['', 'Resource values and missing coverage: resource-comparison.csv and child revision-observation/summary.json.', '', 'Input error: '+result.get('error_code','none'), '', 'A dry-run is a plan, not measured evidence. Scientific outcomes may include stalls or client failures.',
                  'Read child reports and resource coverage before making claims. Shared control-plane CPU is not solely attributable to one controller.',
                  'Normal operation must be collected before interpreting fault trials. Fault injection or collection failures remain incomplete.',
                  'See plan.json, attempts.jsonl and summary.json. Never delete an unresolved fault journal.', '']
        (output/'report.md').write_text('\n'.join(lines),encoding='utf-8')
        event('campaign-finished', status=result['status'])
        paths = sorted(p for p in output.rglob('*') if p.is_file() and p.name != 'SHA256SUMS' and not p.is_symlink())
        (output/'SHA256SUMS').write_text(''.join(digest(p)+'  '+p.relative_to(output).as_posix()+'\n' for p in paths),encoding='utf-8')
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--config',type=Path,default=DEFAULT_CONFIG)
    parser.add_argument('--fault-config',type=Path)
    parser.add_argument('--seed',type=int,choices=range(101,106),default=101)
    parser.add_argument('--skip-startup',action='store_true')
    parser.add_argument('--resume-from',type=Path)
    parser.add_argument('--recovery-receipt',type=Path)
    args=parser.parse_args(argv)
    previous = signal.getsignal(signal.SIGTERM)
    def interrupted(signum, frame):
        raise KeyboardInterrupt()
    if args.execute:
        signal.signal(signal.SIGTERM, interrupted)
    from experiments.scripts.ai_module_recovery_state import TargetLock, SafetyError
    lock=(TargetLock(ROOT/'.cache/revision-campaign/locks','revision-testbed',str(args.output.resolve()),
                     recover_run=str(args.resume_from.resolve()) if args.resume_from else None) if args.execute else nullcontext())
    try:
        with lock:
            result=run_campaign(args.output,args.execute,args.seed,args.config,args.fault_config,
                                not args.skip_startup,args.resume_from,recovery_receipt=args.recovery_receipt)
    except (ValueError,OSError,KeyError,SafetyError) as exc:
        print('REVISION_CAMPAIGN invalid-input '+type(exc).__name__,file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGTERM, previous)
    print('REVISION_CAMPAIGN status='+result['status']+' output='+str(args.output))
    return 3 if result['status']=='restoration-unconfirmed' else 0 if result['status'] in ('planned','complete') else 1


if __name__=='__main__':
    raise SystemExit(main())
