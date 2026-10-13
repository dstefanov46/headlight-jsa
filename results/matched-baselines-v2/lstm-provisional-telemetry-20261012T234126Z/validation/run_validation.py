"""Non-evaluation seed 711 live validation; preserve every generated artifact."""
import collections
import fcntl
import hashlib
import json
import os
from pathlib import Path
import string
import subprocess
import sys
import time

import yaml

ROOT=Path('/home/stefanovaleksandar130/headlight-jsa')
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'ai-module/ai-module'))
from experiments.run_experiment import resolve_run, run_locust, write_inference_timings
from experiments.lib.workloads import generate_shape, write_shape_csv
from experiments.lib.quality import inference_timing_issues

RELEASE=Path(__file__).resolve().parents[1]
HERE=Path(__file__).resolve().parent
record=json.loads((RELEASE/'runtime-correction.json').read_text())
lock=(ROOT/'results/headlight-v2-live/qualification-seed102-103-20261004/campaign.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)

def run(args,**kwargs):
    result=subprocess.run(args,text=True,capture_output=True,check=True,**kwargs)
    with (HERE/'operations.log').open('a') as stream:
        stream.write(json.dumps(args)+'\n'+result.stdout+result.stderr)
    return result.stdout

def kube(context,*args):
    return run(['kubectl','--context',context,*args])

for folder in ('raw','logs'): (HERE/folder).mkdir(exist_ok=True)
for context in ('cluster2','cluster3'):
    original=kube(context,'-n','monitoring','get','podmonitor','trainticket-istio-sidecars','-o','json')
    (HERE/f'monitor-before-{context}.json').write_text(original)
    script=(ROOT/'experiments/install_prometheus_monitoring.sh').read_text()
    monitor=yaml.safe_load(script.split('<<YAML\n',1)[1].split('\nYAML',1)[0])
    selector=monitor['spec']['selector']
    kube(context,'-n','monitoring','patch','podmonitor','trainticket-istio-sidecars','--type=merge','-p',json.dumps({'spec':{'selector':selector}}))
run(['kind','load','docker-image',record['image'],'--name','cluster3'])
env=dict(os.environ)
env.update(HEADLIGHT_MATCHED_NAMESPACE='trainticket',HEADLIGHT_MATCHED_LSTM_IMAGE=record['image'],
           HEADLIGHT_MATCHED_LSTM_BUNDLE_DIR=str(RELEASE/'lstm-bundle'),
           HEADLIGHT_MATCHED_SERVICE_PROFILE=str(ROOT/'ai-module/configs/service_profiles/advanced-ticket.json'),
           HEADLIGHT_MATCHED_LIVE_POLICY=str(ROOT/'experiments/configs/models/lstm-matched-live-policy.json'),
           HEADLIGHT_MATCHED_SELECTION=str(RELEASE/'lstm-selection.json'),
           HEADLIGHT_MATCHED_CLUSTERS='cluster2,cluster3',HEADLIGHT_MATCHED_ACTIONS_URL=os.environ['HEADLIGHT_ACTION_HANDLER_URL'],
           HEADLIGHT_MATCHED_RUN_ID='lstm-telemetry-validation-seed-711',HEADLIGHT_MATCHED_SEED='711')
template=(ROOT/'ai-module/deployments/lstm-matched-evaluation-deployment.yaml').read_text()
deployment=string.Template(template).substitute(env)
(HERE/'controller-deployment.yaml').write_text(deployment)
kube('cluster3','apply','-f',str(HERE/'controller-deployment.yaml'))
kube('cluster3','-n','trainticket','rollout','status','deployment/lstm-matched-autoscaler','--timeout=180s')
manifest=resolve_run(ROOT/'experiments/configs/runs/lstm-matched__gradual-ramp__multi-cluster-static.yaml')
manifest['spec']['run'].update(seeds=[711],duration_seconds=540,warmup_seconds=0)
manifest['spec']['workload']['locust'].update(ramp_seconds=180,hold_seconds=360)
manifest['metadata']['name']='lstm-telemetry-validation-seed-711'
(HERE/'manifest.yaml').write_text(yaml.safe_dump(manifest,sort_keys=False))
points=generate_shape(manifest['spec']['workload'],711,15,warmup_seconds=0,duration_seconds=540,capacity_users=4)
write_shape_csv(HERE/'raw/load_profile.csv',points)
watcher=subprocess.Popen([str(ROOT/'.venv/bin/python'),str(ROOT/'experiments/scripts/gateway_weights.py'),'--interval','10'],stdout=(HERE/'gateway-watcher.log').open('w'),stderr=subprocess.STDOUT,start_new_session=True)
started=time.time()
print(f'Live seed 711 validation started: 9 minutes, capacity 4; controller lookback 6 minutes.',flush=True)
try:
    run_locust(manifest,HERE,540)
finally:
    watcher.terminate()
    watcher.wait(timeout=15)
    log=kube('cluster3','-n','trainticket','logs','deployment/lstm-matched-autoscaler','-c','autoscaler','--tail=-1')
    (HERE/'controller.jsonl').write_text(log)
    kube('cluster3','-n','trainticket','scale','deployment/lstm-matched-autoscaler','--replicas=0')
events=[json.loads(line) for line in log.splitlines() if line.startswith('{')]
counts=dict(collections.Counter(event.get('event') for event in events))
decisions=[event for event in events if event.get('event')=='HEADLIGHT_V2_DECISION_INTERVAL']
write_inference_timings(HERE/'inference-times.csv',log,'lstm-matched','lstm-matched-v2')
issues=[vars(issue) for issue in inference_timing_issues(HERE/'inference-times.csv','lstm-matched')]
result={'seed':711,'evaluation_seed':False,'started_at_unix':started,'finished_at_unix':time.time(),
        'event_counts':counts,'timing_quality_issues':issues,
        'actuator_calls':sum(bool(event.get('actuator_called')) for event in decisions),
        'latest_reasons':dict(collections.Counter(d['reason'] for d in decisions[-1]['decisions'])) if decisions else {},
        'status':'passed' if counts.get('LSTM_MATCHED_FORECAST',0)>=3 and counts.get('HEADLIGHT_V2_INFERENCE',0)>=3 and not issues else 'failed'}
(HERE/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2),flush=True)
if result['status']!='passed': raise RuntimeError('Live model/scorer validation failed; evaluation was not launched.')
