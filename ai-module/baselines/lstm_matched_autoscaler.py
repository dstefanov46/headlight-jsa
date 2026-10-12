#!/usr/bin/env python3
"""Explicit live adapter; starts in shadow unless actuation is requested."""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ai-module'))
from headlight.profile import load_service_profile
from headlight.policy_v2 import PolicyV2Config
from headlight.runtime_lstm_matched import MatchedLSTMRuntime
from headlight.bundle_lstm_matched import MatchedLSTMBundle

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('bundle','service-profile','policy-config','selection','prometheus-url','prometheus-clusters','action-handler-url','run-id'):
        parser.add_argument('--'+name,required=True)
    parser.add_argument('--seed',required=True,type=int)
    parser.add_argument('--enable-actuation',action='store_true')
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--action-log')
    args=parser.parse_args()
    profile=load_service_profile(args.service_profile)
    fixed=json.loads(Path(args.policy_config).read_text())
    # Fixed live settings must be explicitly recorded rather than silently
    # inherited from an offline controller/default policy.
    required=set(PolicyV2Config.__dataclass_fields__)
    if set(fixed)!=required: parser.error('live policy must explicitly specify every PolicyV2Config field')
    selection_record=json.loads(Path(args.selection).read_text())
    if selection_record.get('bundle_id')!=MatchedLSTMBundle.load(Path(args.bundle)).bundle_id:
        parser.error('policy selection does not belong to this LSTM bundle')
    selection=selection_record['selected']['weights']
    fixed.update(resource_weight=selection['resource'],sla_risk_weight=selection['sla_risk'],churn_weight=selection['migration'],reliability_weight=selection['reliability'])
    policy=PolicyV2Config(**fixed); policy.validate(profile,controller_id='lstm-matched')
    runtime=MatchedLSTMRuntime.from_bundle(args.bundle,runtime_profile=profile,prometheus_url=args.prometheus_url,prometheus_clusters=tuple(args.prometheus_clusters.split(',')),action_handler_url=args.action_handler_url,policy_config=policy,run_id=args.run_id,seed=args.seed,shadow_mode=not args.enable_actuation,action_log=args.action_log)
    print(json.dumps({'event':'LSTM_MATCHED_RUNTIME_READY','bundle_id':runtime.bundle.bundle_id,'effective_live_policy':asdict(policy),'shadow_mode':runtime.shadow_mode}),flush=True)
    runtime.run_once() if args.once else runtime.run_forever()
    return 0
if __name__=='__main__': raise SystemExit(main())
