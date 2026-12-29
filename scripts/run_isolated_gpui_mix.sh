#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in tones|speech) ;; *) echo "Refused unknown isolated workload"; exit 2 ;; esac
case "${2:-}" in stock|no-aec|no-ns|no-agc|all-off) ;; *) echo "Refused unknown disposable processing setup"; exit 2 ;; esac
host_netns_inode="$(stat -Lc %i /proc/self/ns/net)"
runner_user="$(id -un)"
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
      --archive "$3" --desktop-json "$4" --host-netns-inode "$5" --control-json "$6" --source-json "$7" --renderer gpui --workload "$8" --processing "$9"
  ' -- "$runner_user" "$GITHUB_WORKSPACE/scripts/run_native_gui_mix_lab.py" \
    "$RUNNER_TEMP/relayhush-lab-server.tar.gz" "$RUNNER_TEMP/relayhush-desktop-build.jsonl" "$host_netns_inode" \
    "$RUNNER_TEMP/relayhush-control-build.jsonl" "$RUNNER_TEMP/relayhush-source-build.jsonl" "$1" "$2"
