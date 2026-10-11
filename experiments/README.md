# Experiments

This directory contains experiment configs, runners, workload/testbed helpers,
and artifact validators. The canonical contract is in
[docs/experiments.md](../docs/experiments.md); the configuration schema is in
[configs/schema.md](configs/schema.md), and reproduction procedures are in
[docs/reproduction.md](../docs/reproduction.md).

Dry-run commands validate configuration and execution planning only. Measured
evidence requires a complete validated artifact bundle.

## HeadLight v2 seeds 104 and 105

The v2 extension runs **six HeadLight v2 cells only**: gradual-ramp, diurnal and
flash-crowd for each seed. It preserves the seed-101–103 v2 bundle, policy,
reactive-emergency-disabled mode, C=4 gateway workload, 480-second warmup,
1200/2400/1200-second measurement windows, 15-second sampling and 60-second
cooldown. It does not rerun HPA or KEDA. Outputs use a fresh campaign directory;
historical result directories are rejected. These are separately identified
follow-up cells: identical inputs do not establish VM, storage or image
equivalence for a matched comparison.

Verify all six configurations and workload trace hashes without contacting the
testbed or starting experiments:

```bash
bash experiments/scripts/run_headlight_v2_seed104_105.sh \
  "results/headlight-v2-extension/check-$(date -u +%Y%m%dT%H%M%SZ)" --dry-run
```

Live runs require a prepared, idle testbed and a campaign environment generated
for that testbed. Git includes the frozen bundle's checkpoint, JSON metadata,
`SHA256SUMS`, and the retained `provenance/execution-env.json` and
`provenance/source-provenance.json` from
`results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/`.
The original six model files total 405,404 bytes. No model or source files
need a separate transfer after pulling the preparation changes.

The [frozen source capsule](assets/headlight-v2/README.md) supplies all 66
historical hashed image inputs, including changes from the original dirty
worktree. The image helper verifies them and the model/policy, then builds in
an isolated temporary context; it does not revert current source files or copy
untracked files into the image. For an offline check without Docker or testbed
access:

```bash
bash experiments/scripts/verify_and_build_headlight_v2_image.sh --verify-only
```

On the **destination VM**, install the repository's Python environment and
testbed tools (Docker, kind, kubectl, karmadactl, Helm and istioctl) first.
Then prepare a fresh campaign with one command. It holds the shared testbed
lock, verifies frozen inputs before rebuilding, recreates Kind/Karmada and
advanced-ticket with `capacity-vm` resources and `image-defined` MongoDB
storage, installs monitoring, builds/loads the frozen-source image into
cluster3, deploys the gateway, discovers current Prometheus endpoints and
requires a fresh v2 shadow smoke with actuation disabled. Preparation changes
deployment state and refuses while another campaign holds the testbed lock.
It does not start the six evaluation cells; a failure requires investigation
and a fresh preparation directory.

```bash
CAMPAIGN_DIR="results/headlight-v2-extension/seed104-105-$(date -u +%Y%m%dT%H%M%SZ)"
bash experiments/scripts/prepare_headlight_v2_seed104_105.sh "$CAMPAIGN_DIR"
```

Proceed only after `HEADLIGHT_V2_EXTENSION_PREPARED` is printed. Actual image
ID, layers and retained historical image identity are recorded separately in
`$CAMPAIGN_DIR/image-build/image-build-provenance.json`. The original base
image tag and apt dependencies were not historically digest locked, so a
source rebuild **does not establish historical image or environment
equivalence**. These remain separately identified follow-up results, pending
an explicit equivalence audit for any matched-comparison claim.

Launch the complete six-cell campaign with one command:

```bash
bash experiments/scripts/run_headlight_v2_seed104_105.sh "$CAMPAIGN_DIR"
```

For a detached launch and later inspection:

```bash
nohup bash experiments/scripts/run_headlight_v2_seed104_105.sh "$CAMPAIGN_DIR" \
  >"$CAMPAIGN_DIR/nohup.log" 2>&1 < /dev/null &
printf '%s\n' "$!" >"$CAMPAIGN_DIR/campaign.pid"
tail -f "$CAMPAIGN_DIR/nohup.log"
cat "$CAMPAIGN_DIR/campaign-status.json"
```

After an interruption or technical failure, inspect the logs, then use the same
directory with `--resume`. Valid cells are skipped; failed attempts remain and
retries get new numbered directories. Changed configuration or environment
inputs require a fresh campaign directory. The launcher holds the shared
testbed lock and stops after a technical failure. Poor performance alone does
not trigger a retry. Six cells require at least **3 hours 34 minutes** of
warmup, measurement and cooldown, plus setup and recovery time.

```bash
bash experiments/scripts/run_headlight_v2_seed104_105.sh "$CAMPAIGN_DIR" --resume
```
