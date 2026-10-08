#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "$script_dir/../.." && pwd)"
reference_dir="$repo_root/results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/provenance"
source_provenance="$reference_dir/source-provenance.json"
execution_environment="$reference_dir/execution-env.json"
mode="${1:-build}"

if [[ "$mode" != "build" && "$mode" != "--verify-only" ]]; then
  echo "Usage: $0 [--verify-only]" >&2
  exit 2
fi

for required in "$source_provenance" "$execution_environment"; do
  [[ -f "$required" ]] || { echo "Missing retained provenance: $required" >&2; exit 1; }
done

metadata="$(python3 - "$repo_root" "$source_provenance" "$execution_environment" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
source_path = Path(sys.argv[2])
environment_path = Path(sys.argv[3])
source = json.loads(source_path.read_text(encoding="utf-8"))
environment = json.loads(environment_path.read_text(encoding="utf-8"))

mismatches = []
for relative, expected in source["file_sha256"].items():
    path = root / relative
    actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"
    if actual != expected:
        mismatches.append((relative, expected, actual))

if mismatches:
    for relative, expected, actual in mismatches:
        print(
            f"source mismatch: {relative}: expected={expected} actual={actual}",
            file=sys.stderr,
        )
    raise SystemExit(
        "Refusing to rebuild: current HeadLight image inputs differ from retained seed-101 provenance"
    )

image = source["image_tag"]
if environment["HEADLIGHT_V2_IMAGE"] != image:
    raise SystemExit("retained image tag disagrees across provenance files")
if environment["HEADLIGHT_IMAGE_REVISION"] != image:
    raise SystemExit("retained image revision disagrees with retained image tag")

print(image)
print(environment["HEADLIGHT_CODE_REVISION"])
print(environment["HEADLIGHT_IMAGE_REVISION"])
print(len(source["file_sha256"]))
PY
)"
mapfile -t fields <<<"$metadata"
image="${fields[0]}"
code_revision="${fields[1]}"
image_revision="${fields[2]}"
file_count="${fields[3]}"

echo "HEADLIGHT_V2_SOURCE_OK files=$file_count image=$image code_revision=$code_revision"
if [[ "$mode" == "--verify-only" ]]; then
  exit 0
fi

for command_name in docker kind; do
  command -v "$command_name" >/dev/null || { echo "$command_name is required" >&2; exit 1; }
done

docker build \
  --file "$repo_root/ai-module/ai-module/Dockerfile" \
  --tag "$image" \
  --build-arg "HEADLIGHT_CODE_REVISION=$code_revision" \
  --build-arg "HEADLIGHT_IMAGE_REVISION=$image_revision" \
  "$repo_root/ai-module"
docker image inspect "$image" --format 'image_id={{.Id}} revision={{index .Config.Labels "org.opencontainers.image.revision"}}'
kind load docker-image "$image" --name cluster3
echo "HEADLIGHT_V2_IMAGE_READY image=$image cluster=cluster3"
