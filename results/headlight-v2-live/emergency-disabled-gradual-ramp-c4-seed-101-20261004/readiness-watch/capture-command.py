"""Run the one authorized cell while retaining Kubernetes watch events."""
import json, os, subprocess, sys, threading, time
from pathlib import Path

root = Path.cwd()
output = root / 'results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004'
if output.exists():
    raise RuntimeError('refusing to overwrite an existing full cell')
watch_dir = output / 'readiness-watch'
watch_dir.mkdir(parents=True)
(watch_dir / 'capture-command.py').write_text(Path(__file__).read_text())
watchers = []
threads = []

def capture(process, destination):
    decoder = json.JSONDecoder()
    pending = ''
    with destination.open('w') as stream:
        for line in process.stdout:
            pending += line
            try:
                event, end = decoder.raw_decode(pending.lstrip())
            except json.JSONDecodeError:
                continue
            pending = pending.lstrip()[end:].lstrip()
            stream.write(json.dumps({'received_at_unix': time.time(), 'event': event}) + '\n')
            stream.flush()
        if pending.strip():
            stream.write(json.dumps({'capture_error': 'incomplete JSON at watcher shutdown', 'bytes': len(pending)}) + '\n')

try:
    for cluster in ('cluster2', 'cluster3'):
        for resource in ('pods', 'deployments'):
            errors = (watch_dir / f'{cluster}-{resource}.stderr.log').open('w')
            process = subprocess.Popen(['kubectl', '--context', cluster, '-n', 'trainticket',
                'get', resource, '--watch', '--output-watch-events', '-o', 'json'],
                stdout=subprocess.PIPE, stderr=errors, text=True)
            watchers.append((cluster, resource, process, errors))
            thread = threading.Thread(target=capture, args=(process, watch_dir / f'{cluster}-{resource}.jsonl'))
            thread.start()
            threads.append(thread)
    command = [str(root / '.venv/bin/python'), 'experiments/run_headlight_v2_live.py', '--run',
        'experiments/configs/qualification/headlight-v2-emergency-disabled-gradual-ramp-seed-101-20261004.yaml',
        '--output-dir', str(output)]
    (output / 'command.json').write_text(json.dumps(command, indent=2) + '\n')
    code = subprocess.call(command)
    early = [{'cluster': c, 'resource': r, 'exit_code': p.poll()} for c,r,p,_ in watchers if p.poll() is not None]
finally:
    for _,_,process,errors in watchers:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
        errors.close()
    for thread in threads:
        thread.join(timeout=10)
(watch_dir / 'capture-status.json').write_text(json.dumps({'runner_exit_code': code, 'watchers_exited_during_run': early}, indent=2) + '\n')
raise SystemExit(code)
