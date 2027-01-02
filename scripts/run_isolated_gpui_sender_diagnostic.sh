#!/usr/bin/env bash
# Explicit diagnostic-only entry point. Never replace/retry the mandatory
# ordinary result. The caller must retain that result separately.
set -euo pipefail
test "${RELAYHUSH_ORIGINAL_NUMERIC_OUTCOME:-}" = failure || {
  echo 'REFUSED_SENDER_DIAGNOSTIC_WITHOUT_ORIGINAL_FAILURE'
  exit 2
}
test -n "${RUNNER_TEMP:-}" && test -d "$RUNNER_TEMP" || {
  echo 'REFUSED_SENDER_DIAGNOSTIC_WITHOUT_DISPOSABLE_RUNNER'
  exit 2
}
# One separate room per original failed attempt. No looping to green.
mkdir -m 700 -- "$RUNNER_TEMP/rh-private-sender-diagnostic-once" || {
  echo 'REFUSED_DUPLICATE_SENDER_DIAGNOSTIC'
  exit 2
}
export RELAYHUSH_SENDER_DIAGNOSTIC_ONCE="$RUNNER_TEMP/rh-private-sender-diagnostic-once"
echo 'PRIVATE_SENDER_DIAGNOSTIC_ONLY_ORIGINAL_FAILURE_RETAINED'
exec bash "$(dirname "$0")/run_isolated_gpui_mix.sh" tones-sender-diagnostic
