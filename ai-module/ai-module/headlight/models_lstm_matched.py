"""Conventional per-service causal LSTM; no graph or action inputs."""
from typing import Mapping, Any
import torch
from torch import nn
from torch.nn import functional as F
from .models_v2 import HeadlightV2Model, LagPositionEncoding

class MatchedLSTMModel(nn.Module):
    model_type = 'lstm-matched-v2'
    # Reuse precisely the archived causal derivative definition, without
    # constructing a graph backbone or registering any graph parameters.
    _request_derivatives = HeadlightV2Model._request_derivatives

    def __init__(self, config: Mapping[str, Any]):
        super().__init__()
        self.config = dict(config)
        self.num_nodes = int(config['num_nodes'])
        self.node_feature_names = tuple(config['node_feature_names'])
        self.horizons_seconds = tuple(config['horizons_seconds'])
        self.sampling_interval_seconds = int(config['sampling_interval_seconds'])
        self.short_slope_window = int(config['short_slope_window'])
        self.long_slope_window = int(config['long_slope_window'])
        self.request_index = self.node_feature_names.index('request_rate')
        self.demand_output_scale_rps = float(config['demand_output_scale_rps'])
        if self.demand_output_scale_rps <= 0:
            raise ValueError('demand scale must be positive')
        self.service_embedding = nn.Embedding(self.num_nodes, int(config['service_embedding_dim']))
        self.service_type_embedding = nn.Embedding(int(config['num_service_types']), int(config['service_type_embedding_dim']))
        self.register_buffer('service_type_ids', torch.tensor(config['service_type_ids'], dtype=torch.long))
        self.position_encoding = LagPositionEncoding(int(config['position_encoding_dim']))
        width = len(self.node_feature_names) + 3 + int(config['service_embedding_dim']) + int(config['service_type_embedding_dim']) + int(config['position_encoding_dim'])
        self.input_projection = nn.Linear(width, 48)
        self.lstm = nn.LSTM(48, 48, num_layers=2, dropout=.05, batch_first=True)
        self.demand_head = nn.Linear(48, len(self.horizons_seconds) * 2)

    def forward(self, node_features: torch.Tensor) -> dict[str, torch.Tensor]:
        if node_features.ndim != 4 or node_features.shape[2:] != (self.num_nodes, len(self.node_feature_names)) or not torch.isfinite(node_features).all():
            raise ValueError('invalid node history')
        b, t, n, _ = node_features.shape
        ids = torch.arange(n, device=node_features.device)
        service = self.service_embedding(ids)[None, None].expand(b, t, -1, -1)
        types = self.service_type_embedding(self.service_type_ids)[None, None].expand(b, t, -1, -1)
        lag = self.position_encoding(t, device=node_features.device, dtype=node_features.dtype)[None, :, None].expand(b, -1, n, -1)
        features = torch.cat((node_features, self._request_derivatives(node_features), service, types, lag), dim=-1)
        projected = F.gelu(self.input_projection(features)).permute(0, 2, 1, 3).reshape(b*n, t, 48)
        encoded, _ = self.lstm(projected)
        raw = self.demand_head(encoded[:, -1]).reshape(b, n, len(self.horizons_seconds), 2)
        q50 = F.softplus(raw[..., 0]) * self.demand_output_scale_rps
        return {'demand_q50': q50, 'demand_q90': q50 + F.softplus(raw[..., 1]) * self.demand_output_scale_rps}
