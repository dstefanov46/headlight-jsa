#!/usr/bin/env python3
"""Validate frozen artifacts and expand future cells; never execute evaluation."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experiments.lib.matched_baselines import read_json, sha256

def matrix_cells(root):
    return [{'controller':family,'workload':case,'seed':seed,'artifact':str(root/('static-plan.json' if family=='static-matched' else 'lstm-bundle'))} for family in ['static-matched','lstm-matched'] for case in ['gradual-ramp','flash-crowd','diurnal'] for seed in range(101,106)]

def expand_matrix(root, *, freeze=None):
    freeze=read_json(root/'freeze.json') if freeze is None else freeze
    if not freeze.get('qualified_offline'): raise ValueError('unqualified freeze')
    for name,digest in freeze['artifacts'].items():
        path=(root/name).resolve()
        if not path.is_relative_to(root.resolve()) or sha256(path)!=digest:
            raise ValueError(f'frozen artifact mismatch: {name}')
    return matrix_cells(root)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--freeze-dir',type=Path,help='full qualified matched static/LSTM freeze')
    group.add_argument('--static-amendment-dir',type=Path,help='provisional static-only amendment release')
    group.add_argument('--lstm-amendment-dir',type=Path,help='provisional LSTM-only amendment release')
    parser.add_argument('--dry-run',required=True,action='store_true')
    args=parser.parse_args(argv)
    if args.static_amendment_dir:
        from experiments.lib.matched_static_amendment import static_amendment_cells
        cells=static_amendment_cells(args.static_amendment_dir)
        print(json.dumps({'execution':False,'claim_scope':'provisional static-only evaluation under amended three-case protocol','cells':cells},indent=2))
    elif args.lstm_amendment_dir:
        from experiments.lib.matched_lstm_amendment import lstm_amendment_cells
        cells=lstm_amendment_cells(args.lstm_amendment_dir)
        print(json.dumps({'execution':False,'claim_scope':'provisional LSTM-only evaluation; original holdout prediction gates remain reported as failed and waived post hoc','cells':cells},indent=2))
    else:
        print(json.dumps({'execution':False,'cells':expand_matrix(args.freeze_dir)},indent=2))
    return 0
if __name__=='__main__': raise SystemExit(main())
