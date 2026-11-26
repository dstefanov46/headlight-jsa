import json,collections,hashlib
from pathlib import Path
from experiments.scripts.revision_observation import summarize_resources
from experiments.scripts.preflight_capture import scrape_interval
from experiments.scripts.predictive_readiness import timestamp
base=Path('results/revision-campaign/readiness-retry-20261125-05/measured-pair')
out=Path(__file__).parent
report={}
for arm in ['headlight-v2','hpa']:
 p=base/arm/'revision-observation';window=json.load(open(base/arm/'seed-101/raw/measurement_window.json'));start=window['started_at_unix'];end=window['finished_at_unix']
 component_map={}
 for line in (p/'components.jsonl').open():
  for i in json.loads(line)['instances']:component_map[(i['context'],i['uid'],i['container'])]=i['components']
 instances={}
 for line in (p/'inventory.jsonl').open():
  row=json.loads(line)
  if row['resource']!='pods':continue
  context=row['context'];now=row['timestamp'];alive=set()
  for pod in row['items']:
   for c in pod.get('status',{}).get('containerStatuses',[]):
    key=(context,pod['metadata']['uid'],c['name'],c.get('containerID'));components=component_map.get(key[:3]);birth=timestamp(c.get('state',{}).get('running',{}).get('startedAt'))
    if not components or birth is None:continue
    alive.add(key)
    instances.setdefault(key,dict(context=context,namespace=pod['metadata'].get('namespace','default'),pod=pod['metadata']['name'],container=c['name'],uid=key[1],container_id=key[3],birth=birth,end=None,components=components))
  for k,i in instances.items():
   if k[0]==context and k not in alive and i['end'] is None:i['end']=now
 targets={}
 for line in (p/'prometheus.jsonl').open():
  row=json.loads(line)
  if row.get('kind')=='targets':targets[row['source_context']]=row['data']['activeTargets']
 series=[]
 for signal in ['cpu','memory']:
  data=json.load(open(out/f'{arm}-karmada-host-{signal}.json'))
  for s in data['data']['result']:series.append(dict(s,source_context='karmada-host',signal=signal,scrape_interval_seconds=scrape_interval(s['metric'],targets.get('karmada-host',[]))))
 host=summarize_resources(series,[i for i in instances.values() if i['context']=='karmada-host'],start,end)
 (out/f'{arm}-host-reconstruction.json').write_text(json.dumps(host,indent=2))
 report[arm]={'window':[start,end],'historical_instances_reconstructed':len(instances),'host_instances':len(host['instances']),'host_strict_coverage_complete':host['complete'],'member_range_data_note':'Archived query_range series retain evaluated timestamps and aggregate labels, not original scrape timestamps or full container identity. Preserve for workload-level analysis; do not substitute as per-instance raw coverage.'}
 (out/f'{arm}-instances.json').write_text(json.dumps(list(instances.values()),indent=2))
 if arm=='headlight-v2':
  expected=json.load(open(base/arm/'seed-101/raw/model_bundle_provenance.json'))
  q=base/arm/'seed-101/raw/diagnostics/decisions.jsonl'
  audit=collections.Counter();ids=set();times=set()
  if q.exists():
   for line in q.open():
    r=json.loads(line);d=r.get('decision',{});t=d.get('timestamp',r.get('timestamp'))
    if not isinstance(t,(float,int)) or not start<=t<=end:continue
    ids.add(d.get('bundle_id'));times.add(t);audit[(r.get('model_status'),r.get('input_status'))]+=1
  report[arm]['archived_diagnostics']={'file_exists':q.exists(),'bundle_ids':list(ids),'decision_timestamps':len(times),'model_and_input_counts':[{'model_status':k[0],'input_status':k[1],'count':v} for k,v in audit.items()],'note':'Independent archive audit; does not rewrite the original 69 failed predictive snapshots or establish freshness from formatted log timestamps.'}
(out/'reconstruction-summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
