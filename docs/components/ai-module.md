# AI Module

![Metrics collection pipeline](../assets/metrics-collection-pipeline.png)

The AI Module collects Prometheus metrics, converts them to the service-profile
feature schema, loads one immutable hash-verified model bundle, and emits
placement actions. Training and live inference are separate processes. The
active Headlight bundle contains a checkpoint, scaler, feature schema, service
profile, adjacency, capacity, model config, learned edges, and metadata hashes.

The active forecaster uses seven metrics plus missing-value masks, leak-free
training scaling, traffic adjacency, temporal scoring, graph message passing,
and multitask demand, CPU, latency, and SLA-risk outputs. Legacy model modules
are retained for provenance and comparison only.

Train and run the runtime with the package entry points:

```bash
cd ai-module/ai-module
python train_model.py --once --controller headlight --help
python live_inference.py --help
```

Deployment setup and baseline scripts are in `ai-module/`. The dry-run path
checks configuration and bundle contracts; it does not measure model quality or
autoscaling performance. A dry-run is not measured evidence.
