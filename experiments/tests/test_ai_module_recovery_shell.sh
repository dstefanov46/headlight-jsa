#!/usr/bin/env bash
set -euo pipefail
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
temporary=$(mktemp -d)
temporary=$(cd "$temporary" && pwd -P)
touch "$temporary/.recovery-test-root"
cleanup() {
  if [[ "$temporary" == /* && "$temporary" != / && -f "$temporary/.recovery-test-root" ]]; then
    rm -rf -- "$temporary"
  fi
}
trap cleanup EXIT
cat > "$temporary/python-shim" <<'SH'
#!/usr/bin/env bash
[[ $(basename "$1") == ai_module_recovery.py ]] || exit 90
shift
printf '%s\n' "$@" > "$CAPTURE_ARGUMENTS"
exit "$SHIM_EXIT"
SH
chmod +x "$temporary/python-shim"
export HEADLIGHT_RECOVERY_PYTHON="$temporary/python-shim"
export CAPTURE_ARGUMENTS="$temporary/arguments"
printf '%s\n' --execute --config 'config with spaces.json' --output "output with 'quotes'" > "$temporary/expected"
for code in 0 1 2 3; do
  export SHIM_EXIT=$code
  set +e
  bash "$repo_root/experiments/scripts/qualify_ai_module_recovery.sh" \
    --execute --config 'config with spaces.json' --output "output with 'quotes'"
  actual=$?
  set -e
  [[ $actual == "$code" ]]
  cmp "$temporary/expected" "$CAPTURE_ARGUMENTS"
done
echo AI_MODULE_RECOVERY_SHELL_OK
