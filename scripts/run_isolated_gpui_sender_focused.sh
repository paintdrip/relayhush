#!/usr/bin/env bash
# Separate, one-time discriminating comparison after authenticated prior failure.
set -euo pipefail
[[ "${RELAYHUSH_PRIOR_SENDER_DIAGNOSTIC_OUTCOME:-}" == failure && -n "${RUNNER_TEMP:-}" && -d "$RUNNER_TEMP" ]] || {
  echo 'REFUSED_FOCUSED_WITHOUT_PRIOR_FAILURE'
  exit 2
}
mkdir -m 700 -- "$RUNNER_TEMP/rh-private-sender-focused-once" || {
  echo 'REFUSED_DUPLICATE_FOCUSED_DIAGNOSTIC'
  exit 2
}
export RELAYHUSH_SENDER_FOCUSED_ONCE="$RUNNER_TEMP/rh-private-sender-focused-once"
exec bash "$(dirname "$0")/run_isolated_gpui_mix.sh" tones-sender-focused
