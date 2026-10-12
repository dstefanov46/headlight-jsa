"""Telemetry capacity estimates and separately calibrated analytic risk."""
from typing import Iterable, Mapping, Any
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from .synthetic_v2 import ENDPOINT_PATHS

def capacity_coverage(fitting_runs, schema):
    names = schema['node_feature_names']
    scales = np.asarray(schema['node_feature_scales'])
    samples = None
    for run in fitting_runs:
        raw = np.asarray(run['node_features']) * scales
        if samples is None:
            samples = [[] for _ in range(raw.shape[1])]
        at = lambda name: raw[..., names.index(name)]
        valid = (at('request_rate') > 0) & (at('ready_replicas') > 0) & (at('pending_replicas') == 0) & (at('cpu_utilization') <= .8) & (at('p95_latency_ms') <= 1000) & (at('error_rate') <= .01)
        for metric in ('request_rate', 'cpu', 'latency', 'error'):
            valid &= (at(metric + '_missing') == 0) & (at(metric + '_stale') == 0)
        valid &= np.isfinite(raw).all(-1)
        ratio = at('request_rate') / np.maximum(at('ready_replicas'), 1e-9)
        for n in range(raw.shape[1]):
            samples[n].extend(ratio[:, n][valid[:, n]].tolist())
    counts = [len(values) for values in (samples or [])]
    capacities = [float(np.percentile(values, 10)) if values else None for values in (samples or [])]
    return {'eligible_samples': counts, 'service_capacity_rps': capacities, 'percentile': 10, 'complete': bool(counts) and all(counts)}

def estimate_service_capacities(fitting_runs: Iterable[Mapping[str, np.ndarray]], schema: Mapping[str, Any]) -> np.ndarray:
    report = capacity_coverage(fitting_runs, schema)
    if not report['complete']:
        raise ValueError(f'capacity coverage failure: {report}')
    return np.asarray(report['service_capacity_rps'], dtype=np.float32)

class LSTMCapacityRiskScorer(nn.Module):
    def __init__(self, config, capacities, cluster_weights=(1., 1.)):
        super().__init__()
        self.num_nodes = int(config['num_nodes'])
        self.num_horizons = len(config['horizons_seconds'])
        capacities = torch.as_tensor(capacities, dtype=torch.float32)
        weights = torch.as_tensor(cluster_weights, dtype=torch.float32)
        if capacities.shape != (self.num_nodes,) or weights.shape != (int(config['num_clusters']),) or not torch.isfinite(capacities).all() or not torch.isfinite(weights).all() or not (capacities > 0).all() or not (weights > 0).all():
            raise ValueError('invalid capacities/weights')
        self.register_buffer('capacities', capacities)
        self.register_buffer('cluster_weights', weights)
        membership = [[name in ENDPOINT_PATHS[endpoint] for name in config['node_order']] for endpoint in config['endpoint_names']]
        self.register_buffer('endpoint_membership', torch.tensor(membership, dtype=torch.bool))
        # softplus parameterization: all scales/temperatures/penalties positive.
        self.positive_raw = nn.Parameter(torch.tensor([100., 300., 2., 2., 2., 2.]))
        self.sla_bias = nn.Parameter(torch.tensor(-1.))
        self.success_bias = nn.Parameter(torch.tensor(4.))
        self.endpoint_offsets = nn.Parameter(torch.zeros(len(membership)))
        self.success_offsets = nn.Parameter(torch.zeros(len(membership)))

    def forward(self, demand_q90, candidate_replicas, candidate_placement, readiness):
        if candidate_replicas.ndim == 4 and candidate_replicas.shape[-1] == 1:
            candidate_replicas = candidate_replicas[..., 0]
        if candidate_replicas.ndim != 3 or candidate_placement.shape != (*candidate_replicas.shape, len(self.cluster_weights)) or readiness.shape[:3] != candidate_replicas.shape or readiness.ndim != 4 or readiness.shape[-1] < 1:
            raise ValueError('incomplete candidate tensors')
        if candidate_replicas.shape[2] != self.num_nodes or demand_q90.shape != (candidate_replicas.shape[0], self.num_nodes, self.num_horizons):
            raise ValueError('demand/candidate dimensions differ')
        if any(not torch.isfinite(v).all() for v in (demand_q90, candidate_replicas, candidate_placement, readiness)) or (candidate_placement < 0).any() or (demand_q90 < 0).any() or (readiness < 0).any() or (readiness[..., 0] > 1).any():
            raise ValueError('invalid scorer input')
        if not torch.allclose(candidate_placement.sum(-1), candidate_replicas, atol=1e-5):
            raise ValueError('placement/replicas mismatch')
        floor, scale, temperature, penalty, success_temperature, success_penalty = F.softplus(self.positive_raw) + 1e-6
        capacity = (candidate_placement * self.cluster_weights).sum(-1).clamp_min(1e-6) * self.capacities
        ratio = demand_q90[:, None] / capacity[..., None]
        unavailable = 1 - readiness[..., 0]
        # Fixed endpoint paths aggregate service bottlenecks; no learned graph.
        endpoint_ratio = torch.stack([ratio[:, :, mask].amax(2) for mask in self.endpoint_membership], 2)
        endpoint_unavailable = torch.stack([unavailable[:, :, mask].amax(2) for mask in self.endpoint_membership], 2)[..., None]
        risk = (endpoint_ratio - 1) * temperature + self.sla_bias + penalty * endpoint_unavailable + self.endpoint_offsets[None, None, :, None]
        success = self.success_bias - success_temperature * endpoint_ratio - success_penalty * endpoint_unavailable + self.success_offsets[None, None, :, None]
        return {'predicted_p95_latency_ms': floor + scale * F.softplus(risk), 'sla_violation_probability': torch.sigmoid(risk), 'success_probability': torch.sigmoid(success), 'source': 'lstm-matched-analytic-v2'}

def fit_lstm_risk_calibration(model, calibration_runs, config):
    """Fit scorer only using a restartable deterministic calibration iterator."""
    from .synthetic_v2 import iter_window_batches
    device = next(model.parameters()).device
    scorer = LSTMCapacityRiskScorer(config, config['service_capacity_rps'], config['cluster_capacity_weights']).to(device)
    optimizer = torch.optim.Adam(scorer.parameters(), lr=.01)
    model.eval()
    def batches():
        for run in calibration_runs():
            yield from iter_window_batches(run, lookback_steps=24, batch_size=64, rng=np.random.default_rng(601), shuffle=False)
    iterator = iter(batches())
    history = []
    for step in range(300):
        try:
            batch = next(iterator)
        except StopIteration:
            iterator = iter(batches())
            batch = next(iterator)
        tensors = {k: torch.as_tensor(v, device=device, dtype=torch.bool if k == 'boundary_mask' else torch.float32) for k, v in batch.items()}
        with torch.no_grad():
            demand = model(tensors['node_features'])['demand_q90']
        output = scorer(demand, tensors['candidate_replicas'], tensors['candidate_placement'], tensors['readiness'])
        prediction = output['predicted_p95_latency_ms']
        valid = torch.isfinite(tensors['latency_target'])
        weights = 1 + 64 * tensors['boundary_mask'].float()
        # Historical training_v2 experiment loss normalizes latency by 1000
        # ms; the model's 300 ms output scale is a different quantity.
        loss = (F.smooth_l1_loss(prediction[valid] / 1000., tensors['latency_target'][valid] / 1000., reduction='none') * weights[valid]).sum() / weights[valid].sum().clamp_min(1)
        for key, target in [('sla_violation_probability', 'sla_target'), ('success_probability', 'reliability_target')]:
            mask = torch.isfinite(tensors[target])
            loss = loss + .5 * F.binary_cross_entropy(output[key][mask].clamp(1e-6, 1-1e-6), tensors[target][mask])
        if not torch.isfinite(loss):
            raise ValueError('nonfinite calibration loss')
        optimizer.zero_grad(); loss.backward(); optimizer.step()
        history.append({'step': step + 1, 'loss': float(loss.detach())})
    return {'scorer': scorer, 'history': history, 'optimizer_steps': 300, 'learning_rate': .01, 'seed': 601}
