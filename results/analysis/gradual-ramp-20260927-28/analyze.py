"""Read retained September 27/28 runs; write derived analytics only."""
import csv, json, re, datetime, collections, hashlib, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'experiments'))
from lib.metrics import percentile, counter_seconds, pod_seconds
OUT = ROOT/'results/analysis/gradual-ramp-20260927-28'
RUNS = {
    'HeadLight-v2': ROOT/'results/headlight-v2-live/guarded-gradual-ramp-c4-seed-101-20260928/seed-101',
    'HPA': ROOT/'results/headlight-v2-live/paper-grid-candidate-gradual-ramp-seed-101-20260927/hpa/seed-101',
    'KEDA': ROOT/'results/headlight-v2-live/paper-grid-candidate-gradual-ramp-seed-101-20260927/keda/seed-101',
}
PAT = re.compile(r'\[(\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2}\.\d+)\]\s+\S+\s+(auth|route|travel)/(cluster[23])\s+(\S+)\s+(\d+)')
def stamp(s):
    return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def csvwrite(name, rows):
    with open(OUT/name, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n"); w.writeheader();w.writerows(rows)
hashes = {}
phase_rows, bins, slow_rows, summary_rows, ready_rows, action_rows, assoc_rows = [], [], [], [], [], [], []
all_data = {}
for controller, p in RUNS.items():
    sources = ['raw/measurement_window.json','raw/request_events_measurement.csv','raw/load_profile.csv',
               'raw/prometheus_range_data.json','raw/pods_before.json','raw/pods_after.json',
               'raw/workload_manifest_hashes.json','raw/controller_actions.jsonl','summaries/summary.csv',
               'logs/gateway-log-collection.log','logs/gateway-weights.jsonl','logs/controller.log']
    for f in sources:
        q=p/f
        if q.exists(): hashes[str(q.relative_to(ROOT))]=hashlib.sha256(q.read_bytes()).hexdigest()
    window=json.load(open(p/'raw/measurement_window.json')); start=window['started_at_unix'];finish=window['finished_at_unix']
    requests=list(csv.DictReader(open(p/'raw/request_events_measurement.csv')))
    original=next(csv.DictReader(open(p/'summaries/summary.csv')))
    values=[float(r['response_time_ms']) for r in requests]
    assert len(requests)==int(original['total_requests'])
    assert all(r['status']=='200' and not r['exception'] for r in requests)
    assert abs(percentile(values,.95)-float(original['p95_latency_ms']))<1e-6
    assert sum(v>1000 for v in values)/len(values)==float(original['sla_violation_rate'])
    load=list(csv.DictReader(open(p/'raw/load_profile.csv')))
    ready={}
    for f in ['pods_before.json','pods_after.json']:
        for cluster, payload in json.load(open(p/'raw'/f)).items():
            for pod in payload['items']:
                for cond in pod['status'].get('conditions',[]):
                    if cond['type']=='Ready' and cond['status']=='True':
                        ready[cluster,pod['metadata']['name']] = {
                            'time':stamp(cond['lastTransitionTime'])-start,
                            'service':pod['metadata']['labels'].get('app',''),
                        }
    for (cluster,pod),r in ready.items():
        if 0<=r['time']<1200:
            ready_rows.append(dict(controller=controller,cluster=cluster,service=r['service'],pod=pod,ready_seconds=r['time']))
    gateway=[]
    for line in open(p/'logs/gateway-log-collection.log'):
        m=PAT.search(line)
        if not m:continue
        ds,backend,cluster,timers,status=m.groups()
        ts=datetime.datetime.strptime(ds,'%d/%b/%Y:%H:%M:%S.%f').replace(tzinfo=datetime.timezone.utc).timestamp()-start
        if not 0<=ts<1200:continue
        tv=[int(v) for v in timers.split('/')]
        gateway.append(dict(time=ts,backend=backend,cluster=cluster,timers=tv,status=int(status)))
    assert len(gateway)==len(requests)
    assert sum(g['timers'][3]>1000 for g in gateway)==sum(v>1000 for v in values)
    for g in gateway:
        if g['timers'][3]<=1000:continue
        nearby=sorted([(g['time']-r['time'],r['service'],pod) for (cluster,pod),r in ready.items()
                      if cluster==g['cluster'] and 0<=g['time']-r['time']<=10])
        slow_rows.append(dict(controller=controller,start_seconds=round(g['time'],3),endpoint=g['backend'],cluster=g['cluster'],
                              backend_response_ms=g['timers'][3],gateway_queue_ms=g['timers'][1],connection_ms=g['timers'][2],
                              pods_ready_in_prior_10s=json.dumps([dict(age_seconds=round(a,3),service=s,pod=pod) for a,s,pod in nearby])))
    for seconds in (5,10,15,30):
        near=[g for g in gateway if any(cluster==g['cluster'] and 0<=g['time']-r['time']<=seconds for (cluster,pod),r in ready.items())]
        assoc_rows.append(dict(controller=controller,window_seconds=seconds,total_requests=len(gateway),near_ready_requests=len(near),
                               slow_near_ready=sum(g['timers'][3]>1000 for g in near),total_slow=sum(g['timers'][3]>1000 for g in gateway)))
    prom=json.load(open(p/'raw/prometheus_range_data.json'))
    app_prom={k:{'response':{'data':{'result':[s for s in prom[k]['response']['data']['result']
                         if not s['metric'].get('pod',s['metric'].get('deployment','')).startswith('ai-module')]}}} for k in ('cpu_seconds','pod_count')}
    for a,b,users in [(0,150,1),(150,465,2),(465,750,3),(750,1200,4)]:
        rr=[r for r in requests if a<=float(r['timestamp'])-start<b];vv=[float(r['response_time_ms']) for r in rr]
        phase_rows.append(dict(controller=controller,start_seconds=a,end_seconds=b,users=users,requests=len(rr),p95_ms=percentile(vv,.95),
                               slow_requests=sum(v>1000 for v in vv),sla_percent=100*sum(v>1000 for v in vv)/len(vv),requests_per_second=len(vv)/(b-a)))
    for a in range(0,1200,60):
        rr=[r for r in requests if a<=float(r['timestamp'])-start<a+60];vv=[float(r['response_time_ms']) for r in rr]
        bins.append(dict(controller=controller,start_seconds=a,end_seconds=a+60,requests=len(vv),p95_ms=percentile(vv,.95),
                         p99_ms=percentile(vv,.99),maximum_ms=max(vv),slow_requests=sum(v>1000 for v in vv),
                         sla_percent=100*sum(v>1000 for v in vv)/len(vv),requests_per_second=len(vv)/60,
                         workload_pod_seconds=pod_seconds(app_prom,started_at=start+a,finished_at=start+a+60),
                         workload_cpu_seconds=counter_seconds(app_prom,started_at=start+a,finished_at=start+a+60)))
    summary_rows.append(dict(controller=controller,requests=len(requests),p95_ms=percentile(values,.95),p99_ms=percentile(values,.99),
                             slow_requests=sum(v>1000 for v in values),sla_percent=100*sum(v>1000 for v in values)/len(values),
                             reported_mean_ready_pods=float(original['mean_pod_count']),
                             workload_pod_seconds=pod_seconds(app_prom,started_at=start,finished_at=finish),
                             workload_cpu_seconds=counter_seconds(app_prom,started_at=start,finished_at=finish),
                             retained_new_ready_pods=sum(0<=r['time']<1200 for r in ready.values())))
    if controller=='HeadLight-v2':
        actions=[json.loads(l) for l in open(p/'raw/controller_actions.jsonl') if l.strip()]
        for r in actions:
            if r['changed']:
                action_rows.append(dict(seconds=r['timestamp']-start,service=r['service'],reason=r['policy_reason'],
                                        previous=json.dumps(r['previous_replicas'],sort_keys=True),requested=json.dumps(r['desired_replicas'],sort_keys=True),
                                        batch_successful=r['batch_successful']))
    all_data[controller]=(load,requests)
assert all(all_data[n][0]==all_data['HeadLight-v2'][0] for n in RUNS)
for name,rows in [('phase_metrics.csv',phase_rows),('minute_metrics.csv',bins),('slow_requests.csv',slow_rows),('summary.csv',summary_rows),
                  ('pod_ready_events.csv',ready_rows),('headlight_requests.csv',action_rows),('readiness_association.csv',assoc_rows)]:csvwrite(name,rows)
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in hashes.items())
(OUT/'provenance.json').write_text(json.dumps(dict(analysis='retrospective-only; no replay, workload, actuation, policy, or model change',source_sha256=hashes,
    checks=['equal load profiles','request totals reproduce summaries','p95 reproduces summaries','SLA reproduces summaries','gateway counts reconcile','source hashes unchanged']),indent=2)+'\n')
print(json.dumps(dict(output=str(OUT),summaries=summary_rows),indent=2))
