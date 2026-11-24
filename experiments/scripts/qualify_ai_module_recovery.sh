#!/usr/bin/env bash
set -euo pipefail
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec "${HEADLIGHT_RECOVERY_PYTHON:-${HEADLIGHT_PREFLIGHT_PYTHON:-python3}}" \
  "$script_dir/ai_module_recovery.py" "$@"
