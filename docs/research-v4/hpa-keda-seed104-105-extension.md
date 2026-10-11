# HPA/KEDA extension: seeds 104 and 105

This launcher adds twelve follow-up cells: HPA and KEDA, gradual-ramp/diurnal/flash-crowd, seeds 104 and 105. It reuses the resumable campaign implementation with an explicit `--baseline-extension` mode; the original seed-102/103 launcher keeps its defaults. Headlight v2, model training, and capacity qualification are not invoked.

The archived source manifest is `results/headlight-v2-live/seed101-103-aggregate-20261005/source-manifest.json`. Before launching, the extension verifies all eighteen retained HPA/KEDA summaries, identities, trace hashes, workload-manifest hashes, gateway references, and timing. New runs use C=4, the advanced-ticket `capacity-vm` deployment, historical `image-defined` MongoDB storage, the existing shared gateway, 480-second warmup, 15-second samples, and 60-second cooldown. Measurement lasts 1,200 seconds for gradual-ramp/flash-crowd and 2,400 seconds for diurnal. No diagnostic observation tail is added. Valid summaries must retain the expected identity and trace.

Docker now stores data on persistent disk rather than tmpfs. Selecting the historical MongoDB mode reproduces historical workload-manifest hashes, but does not establish equivalent host/storage performance. The extension records this caveat and writes a separately identified result set. Preserve the seed-101/103 aggregate; do not silently pool these new cells into it. This campaign also does not complete any missing Headlight cells.

## Prepare and run

Run from the repository root, on the current VM. Use a new campaign directory and keep its value for monitoring or resuming:

```bash
cd /home/stefanovaleksandar130/headlight-jsa
CAMPAIGN_DIR="results/hpa-keda-extension/seed104-105-$(date -u +%Y%m%dT%H%M%SZ)"
export HEADLIGHT_TRAINTICKET_MONGO_STORAGE=image-defined

# Offline: writes twelve bundles, checks the C=4 trace bytes, starts no traffic.
bash experiments/scripts/run_hpa_keda_seed104_105.sh "$CAMPAIGN_DIR" --dry-run

# Discover current kubeconfig/Prometheus endpoints and retain host provenance.
# Prometheus Services become NodePort if they are not already exposed that way.
.venv/bin/python experiments/scripts/prepare_hpa_keda_campaign.py \
  --campaign-dir "$CAMPAIGN_DIR"

# Start the twelve live experiments in the background, sequentially.
nohup bash experiments/scripts/run_hpa_keda_seed104_105.sh "$CAMPAIGN_DIR" \
  > "$CAMPAIGN_DIR/campaign.log" 2>&1 < /dev/null &
printf '%s\n' "$!" > "$CAMPAIGN_DIR/campaign.pid"
tail -f "$CAMPAIGN_DIR/campaign.log"
```

Preparation verifies all five APIs, both Prometheus endpoints, that the shared gateway config uses current member-cluster node addresses, and that all six HAProxy backend servers are healthy. It does not rebuild the testbed or redeploy TrainTicket. After a VM reboot, run `experiments/start_paper_testbed.sh`; it refreshes the gateway addresses and requires an end-to-end gateway smoke to pass before reporting the testbed ready. The live launcher first removes old controller/load objects and runs the existing recovery gate. Each cell then uses the experiment runner's reset, native controller installation, deployment/seeding, and measured-bundle validation. The initial live reset switches the currently deployed MongoDB pods to the recorded historical storage mode.

The campaign and preparation process hold both the new campaign lock and the original seed-102/103 testbed lock. A competing launcher denied a lock cannot change active status. Every preparation retains a new immutable snapshot; each live attempt references that snapshot and its SHA-256. New preparation after a rebuild never replaces the snapshot referenced by previous cells. Run no separate load generator or controller while the campaign owns the testbed.

The live campaign starts the existing host resource guard: 6 GiB available-memory threshold, 30-second grace, 2 GiB `/tmp` threshold, immediate stop on increased kernel OOM kills or severe full-memory PSI. The guard retains evidence under `guards/`; an abort stops the testbed containers. The launcher checks the `ABORT` file and guard process, terminates the active runner, and stops the campaign. It stops its guard on campaign exit. Technical failures stop the extension rather than automatically continuing after recovery. Successful but poor measured performance does not trigger retries.

Minimum traffic plus cooldown time is **25,680 seconds (7 hours 8 minutes)**. Deployment, readiness, controller installation, and artifact collection add overhead.

## Inspect or resume

```bash
cat "$CAMPAIGN_DIR/campaign-status.json"
find "$CAMPAIGN_DIR/cells" -path '*/status/*.json' -print

# After inspecting the failure and restoring API readiness if the guard aborted:
.venv/bin/python experiments/scripts/prepare_hpa_keda_campaign.py \
  --campaign-dir "$CAMPAIGN_DIR"
nohup bash experiments/scripts/run_hpa_keda_seed104_105.sh "$CAMPAIGN_DIR" --resume \
  >> "$CAMPAIGN_DIR/campaign.log" 2>&1 < /dev/null &
printf '%s\n' "$!" > "$CAMPAIGN_DIR/campaign.pid"
```

Resume skips valid cells and saves invalid-cell retries in fresh numbered attempt directories. Each attempt retains its controller log, bundle, status, and environment reference. Completed cells stay linked to their original preparation snapshot. A rebuilt environment still requires a comparability assessment; refreshing endpoints alone does not establish equivalence.

Dry-run bundles live under `dry-run/`, live bundles under `cells/`, and attempt status files under each `cells/<workload>-seed-<seed>/status/` directory. Repeating an offline dry-run in the same directory refuses to overwrite its bundles; use a new directory for another offline check. Shell environment files are private and ignored by Git. Generated measurements and logs are not source-code commits.
