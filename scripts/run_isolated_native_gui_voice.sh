#!/usr/bin/env bash
set -euo pipefail
case "${GUI_DEVICE_MODE:?}" in named|system-default) ;; *) echo "Unexpected GUI device mode"; exit 2 ;; esac
case "${GUI_RENDERER:-egui}" in gpui|egui) ;; *) exit 2 ;; esac
case "${GUI_SCENARIO:-sfu}" in
  sfu) ;;
  dm-relay|avatars) [[ "${GUI_RENDERER:-egui}" == gpui && "$GUI_DEVICE_MODE" == system-default ]] || exit 2 ;;
  *) exit 2 ;;
esac
showcase=''
if [[ "${GUI_CAPTURE_SHOWCASE:-0}" == 1 ]]; then
  [[ "${GUI_RENDERER:-egui}" == gpui && "$GUI_DEVICE_MODE" == system-default && "${GUI_SCENARIO:-sfu}" == sfu ]] || exit 2
  showcase="$RUNNER_TEMP/gpui-voice-showcase"
  [[ ! -e "$showcase" ]] || exit 2
elif [[ "${GUI_CAPTURE_SHOWCASE:-0}" != 0 ]]; then
  exit 2
fi
host_netns_inode="$(stat -Lc %i /proc/self/ns/net)"
runner_user="$(id -un)"
# Only root sets up a new isolated network namespace. The actual lab,
# LiveKit server and test executable run as the ordinary runner user.
# If the runner cannot create a namespace, fail; do not use host networking.
timeout --signal=TERM --kill-after=20s 600s \
  sudo -n unshare --net --fork --kill-child=SIGTERM /bin/bash -euc '
    test "$(stat -Lc %i /proc/self/ns/net)" != "$5"
    ip link set lo up
    # Kernel dummy has no peer or host uplink. Documentation-only /32.
    ip link add rh-lab0 type dummy
    ip link set rh-lab0 addrgenmode none
    sysctl -qw net.ipv6.conf.rh-lab0.disable_ipv6=1
    ip addr add 192.0.2.1/32 dev rh-lab0
    ip link set rh-lab0 up
    launcher=(); if [[ "$8" == gpui ]]; then launcher=(dbus-run-session --); fi
    if [[ "${9}" == dm-relay || "${9}" == avatars ]]; then
      exec runuser -u "$1" -- "${launcher[@]}" /usr/bin/python3 "$(dirname "$2")/run_gpui_dm_voice.py" \
        --desktop-json "$4" --host-netns-inode "$5" --control-json "$6" --scenario "${9}"
    fi
    capture=(); if [[ -n "${10}" ]]; then capture=(--showcase-dir "${10}"); fi
    exec runuser -u "$1" -- "${launcher[@]}" /usr/bin/python3 "$2" \
      --archive "$3" --desktop-json "$4" --host-netns-inode "$5" --control-json "$6" --device-policy "$7" --renderer "$8" "${capture[@]}"
  ' -- "$runner_user" "$GITHUB_WORKSPACE/scripts/run_native_gui_voice_lab.py" \
    "$RUNNER_TEMP/relayhush-lab-server.tar.gz" "$RUNNER_TEMP/relayhush-desktop-build.jsonl" "$host_netns_inode" \
    "$RUNNER_TEMP/relayhush-control-build.jsonl" "$GUI_DEVICE_MODE" "${GUI_RENDERER:-egui}" "${GUI_SCENARIO:-sfu}" "$showcase"
