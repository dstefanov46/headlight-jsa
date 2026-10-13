"""Run the fresh 15-cell LSTM evaluation after live readiness validation."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT=Path('/home/stefanovaleksandar130/headlight-jsa')
RELEASE=Path(__file__).resolve().parent

def now(): return datetime.now(timezone.utc).isoformat()

def save(value):
    value['updated_at']=now()
    temporary=RELEASE/'campaign-status.tmp'
    temporary.write_text(json.dumps(value,indent=2)+'\n')
    temporary.replace(RELEASE/'campaign-status.json')

validation=json.loads((RELEASE/'validation/result.json').read_text())
if validation['status']!='passed' or validation['seed']!=711 or validation['evaluation_seed']:
    raise RuntimeError('The non-evaluation readiness validation has not passed.')
transport=json.loads((RELEASE/'validation/actuation-transport.json').read_text())
if transport.get('status')!='passed':
    raise RuntimeError('Actuation transport and placement restoration have not passed.')
lock=(ROOT/'results/headlight-v2-live/qualification-seed102-103-20261004/campaign.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
cells=[{'controller':'lstm-matched','workload':workload,'seed':seed,'status':'pending'}
       for workload in ('gradual-ramp','flash-crowd','diurnal') for seed in range(101,106)]
status={'schema_version':'headlight.telemetry-corrected-campaign/v1','status':'running','started_at':now(),
        'pid':os.getpid(),'expected_cell_count':15,'valid_cell_count':0,'remaining_cell_count':15,
        'validation':'validation/result.json','cells':cells}
save(status)
try:
    for cell in cells:
        destination=RELEASE/'evaluation'/cell['workload']/f"seed-{cell['seed']}"
        if destination.exists(): raise RuntimeError(f'Fresh attempt would overwrite {destination}')
        cell.update(status='running',started_at=now(),output_dir=str(destination.relative_to(ROOT)))
        status['current_cell']={'workload':cell['workload'],'seed':cell['seed']}
        save(status)
        env=dict(os.environ)
        env['HEADLIGHT_EXPERIMENT_OUTPUT_DIR']=str(RELEASE/'evaluation'/cell['workload'])
        # The runner accepts registered configs only. Keep their original
        # frozen selection binding and place this fresh attempt separately.
        env.pop('HEADLIGHT_MATCHED_FREEZE_DIR',None)
        manifest=ROOT/'experiments/configs/runs'/f"lstm-matched__{cell['workload']}__multi-cluster-static.yaml"
        args=[str(ROOT/'.venv/bin/python'),'-u',str(ROOT/'experiments/run_experiment.py'),
              '--run',str(manifest.relative_to(ROOT)),'--seeds',str(cell['seed']),
              '--allow-provisional-lstm-amendment']
        print(f"Starting {cell['workload']} seed {cell['seed']}",flush=True)
        process=subprocess.Popen(args,cwd=ROOT,env=env,pass_fds=(lock.fileno(),))
        cell['runner_pid']=process.pid
        while process.poll() is None:
            cell['heartbeat_at']=now()
            save(status)
            time.sleep(30)
        cell.update(exit_code=process.returncode,finished_at=now())
        attempt=destination/'raw/attempt_status.json'
        if process.returncode!=0:
            cell['status']='failed'
            if attempt.exists(): cell['attempt_status']=json.loads(attempt.read_text())
            raise RuntimeError(f"Trial failed: {cell['workload']} seed {cell['seed']}")
        if not attempt.exists() or json.loads(attempt.read_text()).get('technical_validity')!='valid':
            cell['status']='failed'
            raise RuntimeError('Runner exited without a valid result bundle.')
        cell['status']='valid'
        status['valid_cell_count']+=1
        status['remaining_cell_count']-=1
        save(status)
    status.update(status='complete',finished_at=now())
    status.pop('current_cell',None)
    save(status)
    print('All 15 LSTM evaluation cells completed with valid result bundles.',flush=True)
except BaseException as exc:
    status.update(status='failed',finished_at=now(),reason=f'{type(exc).__name__}: {exc}')
    save(status)
    raise
