"""Transport-only probe on seed 711: add one auth replica, then restore it."""
import json
from pathlib import Path
import subprocess
import time

HERE=Path(__file__).resolve().parent
BASE=['kubectl','--kubeconfig','.kube/headlight-testbed.config']

def deployment(cluster):
    result=subprocess.run(BASE+['--context',cluster,'-n','trainticket','get','deploy/ts-auth','-o','json'],text=True,capture_output=True,check=True)
    return json.loads(result.stdout)

original={cluster:deployment(cluster)['spec']['replicas'] for cluster in ('cluster2','cluster3')}
assert original['cluster2']<6
increased={**original,'cluster2':original['cluster2']+1}
record={'kind':'transport-only diagnostic, not a model-selected scaling decision',
        'seed':711,'original':original,'increased':increased,'steps':[]}

def save(): (HERE/'actuation-transport.json').write_text(json.dumps(record,indent=2)+'\n')

def actuate(previous,desired):
    code='''import json,requests
from types import SimpleNamespace
from headlight.profile import load_service_profile
from headlight.runtime_lstm_matched import MatchedLSTMRuntime
r=object.__new__(MatchedLSTMRuntime)
r.profile=load_service_profile('/profiles/profile.json')
r.session=requests.Session();r.last_action_at={}
r.action_handler_url='http://172.18.0.2:32469/placements'
previous=PREVIOUS
desired=DESIRED
d=SimpleNamespace(service='ts-auth',previous_placement_dict=previous,desired_placement=desired)
r._actuate((d,))
print(json.dumps(r.last_actuator_acceptance))
'''.replace('PREVIOUS',repr(previous)).replace('DESIRED',repr(desired))
    result=subprocess.run(BASE+['--context','cluster3','-n','trainticket','exec','-i','deploy/lstm-matched-autoscaler','-c','autoscaler','--','python3','-'],input=code,text=True,capture_output=True,check=True,timeout=25)
    acceptance=json.loads(result.stdout)
    record['steps'].append({'desired':desired,'acceptance':acceptance});save()
    # This service deliberately waits 160 seconds before its first readiness probe.
    deadline=time.monotonic()+240
    while time.monotonic()<deadline:
        observed=deployment('cluster2')
        if observed['spec']['replicas']==desired['cluster2'] and observed['status'].get('readyReplicas',0)==desired['cluster2']:
            record['steps'][-1]['ready_replicas']=observed['status']['readyReplicas'];save()
            return
        time.sleep(3)
    raise RuntimeError('Requested placement did not reach Ready within 240 seconds')

save()
try:
    actuate(original,increased)
finally:
    actuate(increased,original)
record['status']='passed';save()
print(json.dumps(record,indent=2))
