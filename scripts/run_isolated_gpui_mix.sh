#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in tones|speech|speech-continuous|speech-covered|tones-overlap|tones-control|tones-sender-diagnostic|tones-sender-focused) ;; *) echo "Refused unknown isolated workload"; exit 2 ;; esac
host_netns_inode="$(stat -Lc %i /proc/self/ns/net)"
runner_user="$(id -un)"
desktop_json="$RUNNER_TEMP/relayhush-desktop-build.jsonl"
control_json="$RUNNER_TEMP/relayhush-control-build.jsonl"
source_json="$RUNNER_TEMP/relayhush-source-build.jsonl"
if [[ "$1" == tones-sender-diagnostic ]]; then
  # The separate diagnostic must not overwrite the original binary identity.
  [[ "${RELAYHUSH_ORIGINAL_NUMERIC_OUTCOME:-}" == failure &&
     "${RELAYHUSH_SENDER_DIAGNOSTIC_ONCE:-}" == "$RUNNER_TEMP/rh-private-sender-diagnostic-once" &&
     -d "$RELAYHUSH_SENDER_DIAGNOSTIC_ONCE" ]] || {
    echo 'REFUSED_UNSCOPED_SENDER_DIAGNOSTIC'
    exit 2
  }
  desktop_json="$RUNNER_TEMP/relayhush-sender-diagnostic-desktop-build.jsonl"
  control_json="$RUNNER_TEMP/relayhush-sender-diagnostic-control-build.jsonl"
  source_json="$RUNNER_TEMP/relayhush-sender-diagnostic-source-build.jsonl"
elif [[ "$1" == tones-sender-focused ]]; then
  [[ "${RELAYHUSH_PRIOR_SENDER_DIAGNOSTIC_OUTCOME:-}" == failure &&
     "${RELAYHUSH_SENDER_FOCUSED_ONCE:-}" == "$RUNNER_TEMP/rh-private-sender-focused-once" &&
     -d "$RELAYHUSH_SENDER_FOCUSED_ONCE" ]] || {
    echo 'REFUSED_UNSCOPED_FOCUSED_DIAGNOSTIC'
    exit 2
  }
  desktop_json="$RUNNER_TEMP/relayhush-sender-focused-desktop-build.jsonl"
  control_json="$RUNNER_TEMP/relayhush-sender-focused-control-build.jsonl"
  source_json="$RUNNER_TEMP/relayhush-sender-focused-source-build.jsonl"
fi
# Only root sets up a new isolated network namespace. The actual lab,
# LiveKit server and test executable run as the ordinary runner user.
# If the runner cannot create a namespace, fail; do not use host networking.
timeout --signal=TERM --kill-after=20s 650s \
  sudo -n unshare --net --fork --kill-child=SIGTERM /bin/bash -euc '
    test "$(stat -Lc %i /proc/self/ns/net)" != "$5"
    ip link set lo up
    # Kernel dummy has no peer or host uplink. Documentation-only /32.
    ip link add rh-lab0 type dummy
    ip link set rh-lab0 addrgenmode none
    sysctl -qw net.ipv6.conf.rh-lab0.disable_ipv6=1
    ip addr add 192.0.2.1/32 dev rh-lab0
    ip link set rh-lab0 up
    exec runuser -u "$1" -- dbus-run-session -- /usr/bin/python3 "$2" \
      --archive "$3" --desktop-json "$4" --host-netns-inode "$5" --control-json "$6" --source-json "$7" --renderer gpui --workload "$8"
  ' -- "$runner_user" "$GITHUB_WORKSPACE/scripts/run_native_gui_mix_lab.py" \
    "$RUNNER_TEMP/relayhush-lab-server.tar.gz" "$desktop_json" "$host_netns_inode" \
    "$control_json" "$source_json" "$1"
