import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'ai-module/ai-module'))

from experiments.lib.matched_baselines import load_comparison_inputs, read_json, sha256
from experiments.lib.matched_lstm_amendment import EXPECTED_CASES, EXPECTED_SEEDS, SCHEMA, WAIVED_GATES, lstm_amendment_cells, validate_lstm_amendment
from headlight.bundle_lstm_matched import MatchedLSTMBundle


class MatchedLSTMAmendmentTests(unittest.TestCase):
    def test_versioned_inputs_recreate_static_selection(self):
        from experiments.prepare_static_three_case_amendment import build
        from experiments.lib.matched_static_amendment import static_amendment_cells
        source=ROOT/'experiments/assets/matched-baselines-v2'
        archive=read_json(source/'archive-manifest.json')
        self.assertEqual(len(archive['files']),8)
        for name,digest in archive['files'].items():
            self.assertEqual(sha256(source/name),digest,name)
        bundle=MatchedLSTMBundle.load(source/'lstm-bundle')
        self.assertEqual(bundle.bundle_id,archive['lstm_bundle_id'])
        self.assertFalse(read_json(source/'holdout-report.json')['qualified'])
        with tempfile.TemporaryDirectory() as temporary:
            output=Path(temporary)/'static-amendment'
            record=build(source/'static-episodes.jsonl',output,
                         ROOT/'experiments/configs/protocols/matched-baselines-v2-static-3case-amendment.json')
            self.assertEqual(record['selected_candidate_id'],'static-14')
            self.assertEqual(len(static_amendment_cells(output)),15)

    def test_validates_preserved_holdout_and_provisional_selection(self):
        source=ROOT/'experiments/assets/matched-baselines-v2'
        protocol=ROOT/'experiments/configs/protocols/matched-baselines-v2-lstm-amendment.json'
        parent=ROOT/'experiments/configs/protocols/matched-baselines-v2.json'
        comparison=load_comparison_inputs(parent)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            shutil.copytree(source/'lstm-bundle',root/'lstm-bundle')
            shutil.copy2(source/'holdout-report.json',root/'holdout-report.json')
            bundle=MatchedLSTMBundle.load(root/'lstm-bundle')
            weights={'resource':0.25,'sla_risk':1.0,'migration':0.1,'reliability':0.25}
            candidates=[{'candidate_id':f'weights-{i:02d}','episodes':9} for i in range(8)]
            selection={'status':'provisional','protocol_amendment_id':'lstm-predictive-gates-waived-v1',
                       'bundle_id':bundle.bundle_id,'selected':{'candidate_id':'weights-00','weights':weights},
                       'candidate_ids':[f'weights-{i:02d}' for i in range(8)],'candidates':candidates,
                       'development_cases':EXPECTED_CASES,'development_seeds':[711,712,713],
                       'episodes_per_candidate':9,'episode_count':72}
            selection_path=root/'lstm-selection.json'
            selection_path.write_text(json.dumps(selection))
            episodes=root/'lstm-episodes.jsonl';episodes.write_text('{}\n')
            report_path=source/'holdout-report.json'
            record={'schema_version':SCHEMA,'status':'provisionally-selected',
                    'amendment_id':'lstm-predictive-gates-waived-v1',
                    'amendment_config_path':str(protocol),'amendment_config_sha256':sha256(protocol),
                    'parent_protocol_path':str(parent),'parent_protocol_sha256':sha256(parent),
                    'source_holdout_report_path':str(report_path),'source_holdout_report_sha256':sha256(report_path),
                    'original_holdout_gates':read_json(report_path)['gates'],
                    'original_holdout_metrics':read_json(report_path)['metrics'],'waived_gates':WAIVED_GATES,
                    'retained_holdout_gates':['demand_q50_normalized_mae','q90_coverage','sla_brier_score'],
                    'bundle_id':bundle.bundle_id,'service_profile_path':comparison['service_profile'],
                    'service_profile_sha256':sha256(Path(comparison['service_profile'])),
                    'live_policy_path':comparison['live_policy'],'live_policy_sha256':sha256(Path(comparison['live_policy'])),
                    'development_cases':EXPECTED_CASES,'development_seeds':[711,712,713],
                    'evaluation_workloads':EXPECTED_CASES,'evaluation_seeds':EXPECTED_SEEDS,
                    'claim_scope':'provisional test scope','artifacts':{'holdout-report.json':sha256(root/'holdout-report.json'),
                        'lstm-selection.json':sha256(selection_path),'lstm-episodes.jsonl':sha256(episodes)}}
            (root/'lstm-amendment.json').write_text(json.dumps(record))
            validated=validate_lstm_amendment(root)
            self.assertEqual(validated['waived_gates'],WAIVED_GATES)
            self.assertEqual(len(lstm_amendment_cells(root)),15)


if __name__=='__main__':
    unittest.main()
