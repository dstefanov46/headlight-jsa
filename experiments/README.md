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
for that testbed. Git includes the frozen bundle's JSON metadata, its
`SHA256SUMS`, and the retained `provenance/execution-env.json` and
`provenance/source-provenance.json` from
`results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/`.
On another VM, also supply the frozen
`results/headlight-v2-live/bundle-full-seed-601/checkpoint.pt`, or transfer and
extract the original checked `bundle-full-seed-601.tar.gz` archive. The six
original bundle files total 405,404 bytes; the archive is 349,900 bytes. After
installing the weights, run `sha256sum -c SHA256SUMS` from the bundle directory.
Run `verify_and_build_headlight_v2_image.sh --verify-only` before attempting a
rebuild. The current checkout fails that historical source check: six image
inputs have changed since the retained v2 run. The historical image tag
`headlight-ai:v2-diag-ablation-1c1d8ea3fe6d` was also absent from this VM's Docker
image store when this extension was prepared. Restore a verified historical
image archive, or reproduce the original build from the exact hashed source
inputs before using the live launcher. The original provenance records a dirty
worktree, so checking out its Git commit alone does not establish equivalence.
Once the image is restored, load it into the member cluster and generate fresh
shadow-smoke evidence there; an old VM's success marker does not verify the new
deployment.

After testbed preparation, these commands discover the current Prometheus
endpoints and perform a shadow smoke test. They change deployment state, so run
them only when no other campaign is using the testbed:

```bash
CAMPAIGN_DIR="results/headlight-v2-extension/seed104-105-$(date -u +%Y%m%dT%H%M%SZ)"
HEADLIGHT_CAMPAIGN_STATE_DIR="$PWD/$CAMPAIGN_DIR" \
HEADLIGHT_V2_SHADOW_EVIDENCE="$PWD/$CAMPAIGN_DIR/shadow-smoke/shadow-smoke.ok" \
  bash experiments/scripts/write_seed102_103_campaign_env.sh "$CAMPAIGN_DIR/campaign-env.sh"

source "$CAMPAIGN_DIR/campaign-env.sh"
HEADLIGHT_V2_ENABLE_ACTUATION=0 \
HEADLIGHT_SMOKE_ARTIFACT_DIR="$PWD/$CAMPAIGN_DIR/shadow-smoke" \
  bash experiments/scripts/smoke_headlight_v2_shadow.sh
```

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
