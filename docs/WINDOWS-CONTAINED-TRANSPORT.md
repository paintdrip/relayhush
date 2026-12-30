# Experimental exact desktop Windows device-free transport evidence

## Fresh hosted Windows service availability

In [the exact e6f7bd9 ordinary Windows transport check](https://github.com/paintdrip/relayhush/actions/runs/52690100222/job/163064561907), the PE compiled; Docker's default local Windows named pipe was missing. A job retry was correctly refused by the existing fresh-run-only scope (no media started). A fresh ordinary source check now verifies the default context points to the local named pipe and, only if needed on an already authorized fresh GitHub-hosted Windows machine, starts the already installed `docker` service once and waits for the real Windows engine. Missing service, remote context, wrong OS, or timeout fail closed. No Docker installation, service configuration change, host media, alternative image, access to a user's PC, or run-attempt bypass. [Official runner image](https://github.com/actions/runner-images/blob/main/images/windows/Windows2022-Readme.md) · [Microsoft Start-Service](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/start-service?view=powershell-5.1). All pinned image, compartment, exact bytes and independent role checks follow unchanged; this is not physical WAN or redistribution acceptance.

## Host JSON reader: a measured fraction is still a number

On [the ordinary ff77923 transport run](https://github.com/paintdrip/relayhush/actions/runs/52655577257/job/162951074028), both actual Windows processes exchanged Opus and VP8, revoked the source and produced their private reports. The *separate host reader* rejected the reports, so that run is **not** release evidence. A [two-reader control on Windows Server 2022](https://github.com/paintdrip/relayhush/actions/runs/52659307997/job/162963339766) reproduced a precise mismatch: literal `4000.125` becomes a Decimal in Windows PowerShell 5.1 and a Double in PowerShell 7. Both give a Double for `4.000125e3`. The old CLR-type list rejected the first representation although the JSON numeric values agree.

The host accepts only Int32, Int64, Double or Decimal for this field; it compares the *original* value with `40 < amplitude <= 65536` and both Opus packet counts still must be positive. No strings, booleans, nulls, out-of-bounds fractions, NaN or infinities. No rounding, no conversion of text to evidence, and no inferred coverage from the inner success marker. Exact shape, packet bounds, distinct real roles, revocation, VP8, no-uplink, hashes and the independent Python verifier are unchanged. [Microsoft: ConvertFrom-Json](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertfrom-json?view=powershell-5.1) · [.NET Framework JSON numeric parsing](https://github.com/microsoft/referencesource/blob/main/System.Web.Extensions/Script/Serialization/JavaScriptObjectDeserializer.cs). The ordinary contained check does not authorize or execute the one-time redistribution audit.

This is an isolated **source candidate lab**, not a distributable product flavor,
ordinary GUI test, or a claim that physical Windows devices work. Its feature
`isolated-media-evidence` is never enabled by default. The native GUI entrypoint,
physical capture/playout, and normal network candidate policy remain unchanged.

## Procedure and failure semantics

The standard GitHub-hosted Windows 2022 job in
`.github/workflows/windows-contained-transport-lab.yml` verifies official pinned
SDK and LiveKit 1.14.1 server archive digests, stages both exact audited upstream
Rust source archives using `scripts/prepare_participant_gain_source.py`, and
builds the exact desktop and server privately. No executable or raw media artifact
is published. No user system, account, microphone, speakers, screen, public
network or external RTC service is used. Do not start the media processes on
the Windows CI host.

The first independent gate is the immutable cached Microsoft Windows Server Core
2022 image, process isolation, Docker `--network none`, ContainerUser,
no binds/ports/mounts, no inherited runner credentials or proxies. The actual
private runtime checks only loopback routes/interfaces and positive TCP/UDP
receipt. Three exact EXE hashes are verified before executing anything. The
ordinary desktop `--self-check` must exit successfully and report native
voice + diagnostic feature. A missing loader dependency stops this lab before
RTC. No DLL copy or host fallback. The host/container Windows network
compartment identifiers must be distinct; uncertain identity also stops it.

The opt-in `--isolated-media-evidence <private fixture JSON>` entrypoint
rechecks compartment identity and route/device boundary before any app request.
Two separate copies of the same desktop bytes use the existing desktop HTTP
worker, controller, authentication, call leases and LiveKit grants. The
diagnostic input adapter supplies only bounded synthetic mono PCM and changing
BGRA frames; the native LiveKit session, publication, codecs, subscription and
receive decoders are ordinary production paths. Native PCM is read directly from
the remote track, not from a physical output device. No synthetic connect or
success counters. The isolated loopback candidate opt-in only applies after
this proof; the staged upstream bridge changes the network ignore mask solely in
these explicitly opted-in processes and retains DTLS/SRTP. Ordinary code never
calls it.

The gate requires separate actual peer identities, both directions of Opus
packet/byte stats, frequency-selective decoded remote signal, distinct VP8
frames received at the other process, selected local ICE pair with DTLS and
SRTP, server lease rejection after leaving, stale local transmit rejection and
remote silence/no new decoded frames. It does not prove device capture,
physical devices, UI interaction, Internet/WAN, ordinary DM TURN, or a later
build with different bytes. If any step fails, the overall runtime gate is RED.
Only fixed, non-secret diagnostic stages and pass markers are reported.

The staging bridge is a review candidate, not an already audited legal
distribution path. Retain original source/archive hashes and exact source patch
provenance and repeat independent native notices review before integrating.
Reference: [Microsoft Windows container base images](https://learn.microsoft.com/en-us/virtualization/windowscontainers/manage-containers/container-base-images),
[Microsoft network compartment API](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getcurrentthreadcompartmentid),
[pinned LiveKit Rust SDK](https://github.com/livekit/rust-sdks/tree/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6),
[pinned WebRTC network interface policy](https://webrtc.googlesource.com/src/+/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/rtc_base/network.h).

Current initial candidate: commit `9c46112775f287a55f61ef1f54ce46e30dc83cad`, hosted run
[52284893831](https://github.com/paintdrip/relayhush/actions/runs/52284893831).
That job's private release compilation and no-uplink preflight passed. The exact
native desktop loader exited -1073741515 (0xC0000135, STATUS_DLL_NOT_FOUND)
while `mfplat.dll` and `avrt.dll` were absent from Server Core. The role
processes and RTC never started. Overall gate RED.

The second isolated candidate inspects actual PE imports using `dumpbin`
without executing the EXE on the host. It can select the exact Microsoft full
Windows Server 2022 AMD64 platform manifest
`sha256:0258e144bdbd9cb969434d8e8f6ea602baec6eb57bef2aa05bb60edf1548fcb0`
(image config `sha256:bd33e715113e22c112ed909930a3f973389973e1a5427e918f50889598cb3d05`,
OS build 10.0.20348.6019). This image is not cached on standard GHA; do not
attempt its 4,454,823,683-byte compressed layer download unless the actual
Docker storage volume reports at least 20 GiB available. No unpinned image,
paid runner, DLL transplant, host capture, or host media fallback. Microsoft
base layers are immutable; the fixture uses ephemeral private container scratch
with no host mounts, and verifies all three exact held EXEs before and after.
The input digests are now mandatory explicit parameters for the final wrapper.

The full official image candidate at commit
`615b48b19a1059e7a9157eb9396076b19fbb94e7`, hosted
[run 52286919143](https://github.com/paintdrip/relayhush/actions/runs/52286919143),
passed exact desktop and server compilation and actual contained transport.
Storage before pull: 81,123,225,600 bytes. The immutable full image contained
MFPlat and AVRT, the nonadmin isolated network preflight passed, the actual
desktop self-check reached main, and the final
`EXACT_WINDOWS_DESKTOP_TWO_PROCESS_AUTH_OPUS_VP8_REVOKE_PASS` marker required
all actual role conditions described above. This is **synthetic device-free
two-process Windows SFU transport**, not physical media, a normal GUI test,
a WAN/DM test, or evidence for a different final stable PE. The exact PE
inspection listed direct/delayed import names; absence of MFPlat and AVRT from
Server Core proves missing platform capability, but does not identify a
particular missing transitive DLL from status 0xC0000135 alone.

The optional `-EvidencePath <fresh absolute file>` contract for the held
final desktop/server repeats role field/type/range validation outside the
container, checks the held EXE hashes before and after, and writes only
schema 1, exact three hashes, immutable image digest/config, no-uplink and
loader proof, and the two role statistics. No credentials, account names,
IPs, SDP, raw audio/video or executable bytes. The final orchestration must
require successful exit, the fixed pass marker, validate that JSON, rehash
held EXEs and separately verify ordinary Windows GUI and auth/text. The
optional serialization extension itself remains unverified until repeated
with the final executable bytes.
