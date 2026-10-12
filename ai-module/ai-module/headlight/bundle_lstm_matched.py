"""Strict standalone LSTM/scorer packaging and compatibility boundary."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import torch
from torch import nn
from .models_lstm_matched import MatchedLSTMModel
from .lstm_capacity_risk import LSTMCapacityRiskScorer

def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

class MatchedLSTMWithScorer(nn.Module):
    def __init__(self, forecaster, scorer):
        super().__init__()
        self.forecaster, self.scorer = forecaster, scorer
        self.horizons_seconds = forecaster.horizons_seconds
        self.config = forecaster.config
        self.cached_demand = None
    def forward(self, node_features, edge_features, candidate_replicas, candidate_placement, readiness):
        # Edge tensors are accepted only for existing runtime compatibility.
        output = self.forecaster(node_features) if self.cached_demand is None else dict(self.cached_demand)
        output['candidate_performance'] = self.scorer(output['demand_q90'], candidate_replicas, candidate_placement, readiness)
        return output

@dataclass
class MatchedLSTMBundle:
    root: Path
    model_config: dict
    feature_schema: dict
    metadata: dict
    calibration: dict

    @property
    def bundle_id(self):
        return self.metadata['bundle_id']

    @property
    def adjacency(self):
        # Observation assembly uses the archived fixed topology for edge
        # diagnostics only. The LSTM never consumes these tensors.
        from .synthetic_v2 import build_adjacency
        return build_adjacency()

    @classmethod
    def load(cls, path: Path):
        path = Path(path)
        metadata = json.loads((path / 'metadata.json').read_text())
        if metadata['schema_version'] != 'headlight.lstm-bundle/matched-v2':
            raise ValueError('unsupported LSTM bundle')
        required = {'model-config.json', 'feature-schema.json', 'forecaster.pt', 'scorer.pt', 'scorer-config.json'}
        if set(metadata['component_hashes']) != required:
            raise ValueError('incomplete LSTM bundle')
        for name, expected in metadata['component_hashes'].items():
            if file_hash(path / name) != expected:
                raise ValueError(f'LSTM component hash mismatch: {name}')
        core = {k:v for k,v in metadata.items() if k != 'bundle_id'}
        expected_id = hashlib.sha256(json.dumps(core,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if expected_id != metadata['bundle_id']:
            raise ValueError('LSTM bundle identity mismatch')
        config = json.loads((path/'model-config.json').read_text())
        schema = json.loads((path/'feature-schema.json').read_text())
        if schema['node_feature_names'] != config['node_feature_names'] or config['model_type'] != 'lstm-matched-v2':
            raise ValueError('LSTM schema/config mismatch')
        if config.get('lookback_steps')!=24 or config['horizons_seconds']!=[30,60,180] or config['sampling_interval_seconds']!=15:
            raise ValueError('LSTM timing contract mismatch')
        training=metadata.get('training',{})
        for key,start,count in [('fitting_seeds',10000,128),('calibration_seeds',10128,32),('holdout_seeds',10160,32)]:
            if training.get(key)!=list(range(start,start+count)):
                raise ValueError('LSTM training ownership mismatch')
        if metadata.get('runtime_reload') is not False or training.get('created_before_evaluation') is not True:
            raise ValueError('LSTM runtime/training provenance incomplete')
        scorer_config = json.loads((path/'scorer-config.json').read_text())
        if scorer_config['checkpoint_hash'] != metadata['component_hashes']['forecaster.pt'] or scorer_config['schema_hash'] != metadata['component_hashes']['feature-schema.json']:
            raise ValueError('scorer binding mismatch')
        return cls(path, config, schema, metadata, {'schema_version':'headlight.calibration/identity-v1','calibrated':True})

    def build_model(self, device):
        config = json.loads((self.root/'scorer-config.json').read_text())
        model = MatchedLSTMModel(self.model_config).to(device)
        scorer = LSTMCapacityRiskScorer(self.model_config, config['service_capacity_rps'], config['cluster_capacity_weights']).to(device)
        model.load_state_dict(torch.load(self.root/'forecaster.pt', map_location=device, weights_only=True), strict=True)
        scorer.load_state_dict(torch.load(self.root/'scorer.pt', map_location=device, weights_only=True), strict=True)
        if not all(torch.isfinite(value).all() for value in model.state_dict().values()):
            raise ValueError('nonfinite forecaster state')
        # Registered structure/capacity buffers must agree with the bound config.
        expected = LSTMCapacityRiskScorer(self.model_config, config['service_capacity_rps'], config['cluster_capacity_weights']).to(device)
        for key in ('capacities', 'cluster_weights', 'endpoint_membership'):
            if not torch.equal(getattr(scorer,key), getattr(expected,key)):
                raise ValueError(f'scorer buffer mismatch: {key}')
        if not all(torch.isfinite(value).all() for value in scorer.state_dict().values()):
            raise ValueError('nonfinite scorer state')
        if not torch.equal(model.service_type_ids,torch.tensor(self.model_config['service_type_ids'],device=device)):
            raise ValueError('forecaster service type order mismatch')
        return MatchedLSTMWithScorer(model, scorer).eval()
