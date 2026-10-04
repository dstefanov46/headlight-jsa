"""Compare the October 4 emergency-disabled cell with retained September runs."""
import csv, json, re, datetime, collections, hashlib, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'experiments'))
from lib.metrics import percentile, counter_seconds, pod_seconds
OUT = ROOT/'results/analysis/emergency-disabled-20261004'
OUT.mkdir(parents=True, exist_ok=True)
RUNS = {
    'HeadLight-v2 emergency-disabled': ROOT/'results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/seed-101',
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
gateway_coverage = []
client_slow_rows = []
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
    success = sum(r['status'].isdigit() and 200 <= int(r['status']) < 400 and not r['exception'] for r in requests)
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
    gateway_coverage.append(dict(controller=controller,client_requests=len(requests),gateway_requests=len(gateway),
                                 client_slow=sum(v>1000 for v in values),gateway_slow=sum(g['timers'][3]>1000 for g in gateway)))
    used_gateway=set()
    for request in sorted(requests,key=lambda r:float(r['timestamp'])):
        at=float(request['timestamp'])-start; endpoint=request['endpoint'].split('.')[0]
        latency=float(request['response_time_ms'])
        candidates=[(i,g) for i,g in enumerate(gateway) if i not in used_gateway and g['backend']==endpoint
                    and -.002<=g['time']-at<=.1 and abs(g['time']+g['timers'][4]/1000-at-latency/1000)<=.05]
        matched=min(candidates,key=lambda item:abs(item[1]['time']+item[1]['timers'][4]/1000-at-latency/1000),default=None)
        if matched: used_gateway.add(matched[0])
        if latency>1000:
            g=matched[1] if matched else None
            near=[dict(service=r['service'],pod=pod,age_seconds=round(g['time']-r['time'],3)) for (cluster,pod),r in ready.items()
                  if g and cluster==g['cluster'] and 0<=g['time']-r['time']<=10]
            client_slow_rows.append(dict(controller=controller,start_seconds=at,endpoint=request['endpoint'],response_time_ms=latency,
                                        gateway_cluster=g['cluster'] if g else '',gateway_matched=bool(g),pods_ready_in_prior_10s=json.dumps(near)))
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
    summary_rows.append(dict(controller=controller,requests=len(requests),success_percent=100*success/len(requests),requests_per_second=len(requests)/(finish-start),p95_ms=percentile(values,.95),p99_ms=percentile(values,.99),
                             slow_requests=sum(v>1000 for v in values),sla_percent=100*sum(v>1000 for v in values)/len(values),
                             reported_mean_ready_pods=float(original['mean_pod_count']),
                             workload_pod_seconds=pod_seconds(app_prom,started_at=start,finished_at=finish),
                             workload_cpu_seconds=counter_seconds(app_prom,started_at=start,finished_at=finish),
                             namespace_cpu_seconds=counter_seconds(prom,started_at=start,finished_at=finish),namespace_pod_seconds=pod_seconds(prom,started_at=start,finished_at=finish),controller_cpu_seconds=counter_seconds(prom,started_at=start,finished_at=finish)-counter_seconds(app_prom,started_at=start,finished_at=finish),controller_pod_seconds=pod_seconds(prom,started_at=start,finished_at=finish)-pod_seconds(app_prom,started_at=start,finished_at=finish),retained_new_ready_pods=sum(0<=r['time']<1200 for r in ready.values())))
    if controller.startswith('HeadLight-v2'):
        actions=[json.loads(l) for l in open(p/'raw/controller_actions.jsonl') if l.strip()]
        for r in actions:
            if r['changed']:
                action_rows.append(dict(controller=controller,seconds=r['timestamp']-start,service=r['service'],reason=r['policy_reason'],
                                        previous=json.dumps(r['previous_replicas'],sort_keys=True),requested=json.dumps(r['desired_replicas'],sort_keys=True),
                                        batch_successful=r['batch_successful']))
    all_data[controller]=(load,requests)
assert all(all_data[n][0]==all_data['HeadLight-v2'][0] for n in RUNS)
for name,rows in [('phase_metrics.csv',phase_rows),('minute_metrics.csv',bins),('slow_requests.csv',slow_rows),('summary.csv',summary_rows),
                  ('pod_ready_events.csv',ready_rows),('headlight_requests.csv',action_rows),('readiness_association.csv',assoc_rows),('gateway_coverage.csv',gateway_coverage),('client_slow_requests.csv',client_slow_rows)]:csvwrite(name,rows)
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in hashes.items())
(OUT/'provenance.json').write_text(json.dumps(dict(analysis='request-level comparison of one emergency-disabled seed-101 cell with historical September hybrid/HPA/KEDA; no SLA exclusions',source_sha256=hashes,
    checks=['equal load profiles','request totals reproduce summaries','p95 reproduces summaries','SLA reproduces summaries','gateway coverage reported with unmatched requests retained','source hashes unchanged']),indent=2)+'\n')
print(json.dumps(dict(output=str(OUT),summaries=summary_rows),indent=2))

# Diagnostic forecasts are compared with future collected 90-second rate
# telemetry. These are overlapping estimates, not independent ground truth.
p = RUNS['HeadLight-v2 emergency-disabled']
window = json.loads((p/'raw/measurement_window.json').read_text())
start, finish = window['started_at_unix'], window['finished_at_unix']
records_path = p/'raw/diagnostics/decisions.jsonl'
records = [json.loads(line) for line in records_path.read_text().splitlines()]
measured = [r for r in records if start <= r['decision']['timestamp'] < finish]
by_service = collections.defaultdict(list)
for r in records:
    by_service[r['decision']['service']].append(r)
forecast_rows = []
def mask_is_set(masks, field):
    values = masks or {}
    if isinstance(values, dict):
        return bool(values.get(field))
    return field in values

for r in measured:
    d = r['decision']
    if mask_is_set(d['masks'].get('missing'), 'demand_rps') or mask_is_set(d['masks'].get('stale'), 'demand_rps'):
        continue
    for horizon, quantiles in d['forecast_quantiles_by_horizon'].items():
        target = d['timestamp'] + int(horizon)
        if target >= finish:
            continue
        future = min(by_service[d['service']], key=lambda x: abs(x['decision']['timestamp']-target))
        fd = future['decision']
        if abs(fd['timestamp']-target) > 8 or mask_is_set(fd['masks'].get('missing'), 'demand_rps') or mask_is_set(fd['masks'].get('stale'), 'demand_rps'):
            continue
        observed = fd['observed_state']['demand_rps']
        if observed is None:
            continue
        forecast_rows.append(dict(service=d['service'],timestamp=d['timestamp'],horizon_seconds=int(horizon),
            observed_at=fd['timestamp'],future_observed_90s_rate_rps=observed,q50_rps=quantiles['q50'],q90_rps=quantiles['q90'],
            q50_error_rps=quantiles['q50']-observed,q90_covers=observed<=quantiles['q90']))
if forecast_rows:
    csvwrite('forecast_vs_future_rate.csv', forecast_rows)
    forecast_summary = []
    for key in sorted({(r['service'],r['horizon_seconds']) for r in forecast_rows}):
        rows=[r for r in forecast_rows if (r['service'],r['horizon_seconds'])==key]
        forecast_summary.append(dict(service=key[0],horizon_seconds=key[1],samples=len(rows),
            mean_observed_rps=sum(r['future_observed_90s_rate_rps'] for r in rows)/len(rows),
            q50_mean_error_rps=sum(r['q50_error_rps'] for r in rows)/len(rows),
            q50_mae_rps=sum(abs(r['q50_error_rps']) for r in rows)/len(rows),
            q90_coverage_percent=100*sum(r['q90_covers'] for r in rows)/len(rows)))
    csvwrite('forecast_summary.csv',forecast_summary)

report = dict(service_records=len(measured),intervals=len({r['decision']['timestamp'] for r in measured}),
    model_status=dict(collections.Counter(r['model_status'] for r in measured)),
    final_reasons=dict(collections.Counter(r['final_action']['reason'] for r in measured if r.get('final_action'))),
    local_model_proposals=sum((r.get('model_permitted_action') or {}).get('changed',False) for r in measured),
    final_changed_records=sum((r.get('final_action') or {}).get('changed',False) for r in measured),
    services_with_threshold_breaches=dict(collections.Counter(r['decision']['service'] for r in measured if r.get('reactive_triggers'))),
    threshold_breach_names=dict(collections.Counter(t['name'] for r in measured for t in r.get('reactive_triggers',[]))),
    emergency_interventions=sum(bool(r.get('local_override') or r.get('interval_override')) for r in measured),
    actuator_status=dict(collections.Counter(r['actuator']['lifecycle']['status'] for r in measured if r.get('actuator'))),
    replayable_records=sum(bool(r.get('replay')) for r in measured),
    capture_errors=sum(bool(r.get('capture_error') or r.get('record_storage_error') or r.get('inference_error')) for r in measured),
    diagnostic_bytes=sum(f.stat().st_size for f in records_path.parent.iterdir() if f.is_file()),
    forecast_comparison_scope='future collected overlapping 90-second rate; single correlated trace, not independent quantile calibration',
    policy=measured[0]['effective_policy'])
assert not report['emergency_interventions']
assert not report['policy']['reactive_emergency_enabled']
(OUT/'diagnostic_summary.json').write_text(json.dumps(report,indent=2)+'\n')

watch_dir = p.parent/'readiness-watch'
watch_ready, deployment_changes = {}, []
for cluster in ('cluster2','cluster3'):
    for resource in ('pods','deployments'):
        previous = {}
        for line in (watch_dir/f'{cluster}-{resource}.jsonl').read_text().splitlines():
            item=json.loads(line)
            if 'event' not in item:
                continue
            obj=item['event']['object']
            meta=obj['metadata']
            if resource=='pods':
                for condition in obj.get('status',{}).get('conditions',[]):
                    if condition['type']=='Ready' and condition['status']=='True':
                        at=stamp(condition['lastTransitionTime'])
                        if start<=at<finish and not meta.get('name','').startswith('ai-module'):
                            watch_ready[cluster,meta['uid'],at]=dict(cluster=cluster,pod=meta['name'],service=meta.get('labels',{}).get('app'),ready_seconds=at-start,created_seconds=stamp(meta['creationTimestamp'])-start,creation_to_ready_seconds=at-stamp(meta['creationTimestamp']))
            else:
                count=obj['spec']['replicas']
                if meta['uid'] in previous and previous[meta['uid']]!=count and start<=item['received_at_unix']<finish:
                    deployment_changes.append(dict(cluster=cluster,deployment=meta['name'],observed_seconds=item['received_at_unix']-start,previous=previous[meta['uid']],desired=count))
                previous[meta['uid']]=count
if watch_ready:
    csvwrite('watched_pod_readiness.csv',list(watch_ready.values()))
if deployment_changes:
    csvwrite('watched_deployment_changes.csv',deployment_changes)

# Freeze every diagnostic/watch source as well as the request/telemetry inputs.
provenance=json.loads((OUT/'provenance.json').read_text())
for directory in (records_path.parent, watch_dir):
    for file in directory.iterdir():
        if file.is_file():
            provenance['source_sha256'][str(file.relative_to(ROOT))]=hashlib.sha256(file.read_bytes()).hexdigest()
(OUT/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
print(json.dumps({'diagnostic_summary':report,'watched_ready_events':len(watch_ready),'deployment_changes':len(deployment_changes)},indent=2))

# Join accepted requests to observed replica targets and subsequent pod readiness.
# The join is by service, cluster, target and time, not a propagated request ID.
watch_deployments = collections.defaultdict(list)
watch_pods = {}
for cluster in ('cluster2','cluster3'):
    for line in (watch_dir/f'{cluster}-deployments.jsonl').read_text().splitlines():
        item=json.loads(line)
        if 'event' not in item: continue
        obj=item['event']['object'];meta=obj['metadata']
        watch_deployments[cluster,meta['name']].append((item['received_at_unix'],obj['spec']['replicas']))
    for line in (watch_dir/f'{cluster}-pods.jsonl').read_text().splitlines():
        item=json.loads(line)
        if 'event' not in item: continue
        obj=item['event']['object'];meta=obj['metadata']
        entry=watch_pods.setdefault((cluster,meta['uid']),{'cluster':cluster,'name':meta['name'],
            'service':meta.get('labels',{}).get('app'), 'created_at':stamp(meta['creationTimestamp']), 'ready_at':None})
        for condition in obj.get('status',{}).get('conditions',[]):
            if condition['type']=='Ready' and condition['status']=='True':
                at=stamp(condition['lastTransitionTime'])
                entry['ready_at']=min(at,entry['ready_at']) if entry['ready_at'] is not None else at
lifecycle_rows=[]
for r in measured:
    if not (r.get('final_action') or {}).get('changed'): continue
    d=r['decision'];lifecycle=r['actuator']['lifecycle'];requested=lifecycle['requested_at']
    if requested is None: continue
    for cluster,target in r['final_action']['placement'].items():
        previous=d['replicas_by_cluster']['desired'][cluster]
        if previous==target: continue
        observations=[(at,count) for at,count in watch_deployments[cluster,d['service']] if requested<=at<=finish and count==target]
        changed_at=min((at for at,_ in observations),default=None)
        associated=sorted([pod for pod in watch_pods.values() if pod['cluster']==cluster and pod['service']==d['service'] and requested-1<=pod['created_at']<=requested+300],key=lambda pod:pod['created_at'])[:max(0,target-previous)]
        ready_at=max((pod['ready_at'] for pod in associated if pod['ready_at'] is not None),default=None)
        if len(associated)!=max(0,target-previous) or any(pod['ready_at'] is None for pod in associated): ready_at=None
        lifecycle_rows.append(dict(service=d['service'],cluster=cluster,decision_seconds=d['timestamp']-start,
            requested_seconds=requested-start,acknowledged_seconds=lifecycle['acknowledged_at']-start if lifecycle['acknowledged_at'] else None,
            previous=previous,requested=target,observed_target_seconds=changed_at-start if changed_at else None,
            request_to_target_seconds=changed_at-requested if changed_at else None,
            associated_pods=json.dumps([pod['name'] for pod in associated]),
            associated_ready_seconds=ready_at-start if ready_at else None,
            request_to_associated_ready_seconds=ready_at-requested if ready_at else None,
            join_method='service/cluster/target/time association; no propagated request ID'))
if lifecycle_rows: csvwrite('action_deployment_readiness.csv',lifecycle_rows)

# Retain workload mix and runtime timing, including the distinction between the
# main decision path and subsequent diagnostic proposal/record processing.
mix_rows=[]
for controller,run in RUNS.items():
    rr=list(csv.DictReader((run/'raw/request_events_measurement.csv').open()))
    for endpoint,count in sorted(collections.Counter(r['endpoint'] for r in rr).items()):
        mix_rows.append(dict(controller=controller,endpoint=endpoint,requests=count,share_percent=100*count/len(rr)))
csvwrite('request_mix.csv',mix_rows)
timing_rows=[]
controller_log=p.parent/'provenance/controller-log-recovery/controller-complete.log'
if not controller_log.exists(): controller_log=p.parent/'provenance/controller-stream.log'
if not controller_log.exists(): controller_log=p/'logs/controller.log'
for line in controller_log.read_text().splitlines():
    try: r=json.loads(line)
    except ValueError: continue
    if not start<=r.get('timestamp',0)<finish: continue
    if r.get('event')=='HEADLIGHT_V2_DECISION_INTERVAL':
        timing_rows.append(dict(timestamp=r['timestamp'],event=r['event'],duration_ms=r['inference_duration_ms']))
    elif r.get('event')=='HEADLIGHT_V2_DIAGNOSTIC_TIMING':
        timing_rows.append(dict(timestamp=r['timestamp'],event=r['event'],duration_ms=r['duration_ms']))
if timing_rows: csvwrite('runtime_timings.csv',timing_rows)

by_interval=collections.defaultdict(list)
for r in measured: by_interval[r['decision']['timestamp']].append(r)
interval_errors=[]
expected_services=set(json.loads((ROOT/'results/headlight-v2-live/bundle-full-seed-601/model_config.json').read_text())['node_order'])
for at,rows in by_interval.items():
    services=[r['decision']['service'] for r in rows]
    if set(services)!=expected_services or len(services)!=len(expected_services):
        interval_errors.append({'timestamp':at,'record_count':len(services),'missing':sorted(expected_services-set(services))})
timestamps=sorted(by_interval)
report['interval_record_completeness_errors']=interval_errors
report['interval_gaps_seconds']=[b-a for a,b in zip(timestamps,timestamps[1:]) if b-a>20]
report['diagnostic_error_events']=[]
controller_log=p.parent/'provenance/controller-log-recovery/controller-complete.log'
if not controller_log.exists(): controller_log=p.parent/'provenance/controller-stream.log'
if not controller_log.exists(): controller_log=p/'logs/controller.log'
for line in controller_log.read_text().splitlines():
    try: r=json.loads(line)
    except ValueError: continue
    if r.get('event')=='HEADLIGHT_V2_DIAGNOSTIC_ERROR': report['diagnostic_error_events'].append(r)
(OUT/'diagnostic_summary.json').write_text(json.dumps(report,indent=2)+'\n')
if interval_errors or report['interval_gaps_seconds'] or report['diagnostic_error_events']:
    raise ValueError('diagnostic interval completeness failed; inspect diagnostic_summary.json')

hybrid=RUNS['HeadLight-v2']
hw=json.loads((hybrid/'raw/measurement_window.json').read_text())
ha=[json.loads(line) for line in (hybrid/'raw/controller_actions.jsonl').read_text().splitlines()]
ha=[r for r in ha if hw['started_at_unix']<=r['timestamp']<hw['finished_at_unix']]
guard_comparison={
    'historical_hybrid':{
        'intervals':len({r['timestamp'] for r in ha}),
        'reactive_branch_service_records':sum(r['policy_reason'].startswith('reactive-emergency:') for r in ha),
        'reactive_branch_intervals':len({r['timestamp'] for r in ha if r['policy_reason'].startswith('reactive-emergency:')}),
        'changed_reactive_requests':sum(r['changed'] and r['policy_reason'].startswith('reactive-emergency:') for r in ha),
        'predictive_proposals_suppressed_by_emergency':sum(r['policy_reason']=='emergency-priority' for r in ha),
        'intervals_with_suppressed_predictive_proposals':len({r['timestamp'] for r in ha if r['policy_reason']=='emergency-priority'}),
        'changed_predictive_requests':sum(r['changed'] and r['policy_reason']=='predictive-scale-out' for r in ha),
        'scope':'original action reasons identify emergency-priority suppression; local emergency model scores were not retained'},
    'emergency_disabled':{
        'intervals':report['intervals'], 'emergency_interventions':report['emergency_interventions'],
        'threshold_breach_service_records':sum(bool(r.get('reactive_triggers')) for r in measured),
        'threshold_breach_intervals':len({r['decision']['timestamp'] for r in measured if r.get('reactive_triggers')}),
        'model_proposals_permitted_locally':report['local_model_proposals'],
        'changed_predictive_requests':report['final_changed_records'],
        'predictive_proposals_suppressed_by_serialization':sum((r.get('final_action') or {}).get('reason','').startswith('serialized-behind:') for r in measured)},
    'interpretation':'different observed trajectories; threshold breaches are not a reconstructed hybrid counterfactual'}
(OUT/'guard_comparison.json').write_text(json.dumps(guard_comparison,indent=2)+'\n')
