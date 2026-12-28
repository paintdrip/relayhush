# Windows WGC → SFU proof: isolated topology preflight

The previous actual Windows WGC test proves capture from a test-owned Win32
window and real BGRA readback, not SFU transport. This is a separate proposed
gate: two separate native Windows client processes, one chosen test-owned
window feeding production CaptureSession and production SFU screen publish,
the other verifying decoded changing colors and geometry, then source closure,
unpublication and no post-stop or replacement frames. No generated-pixel
substitute for the capture source. No public endpoints, ordinary user content,
monitor capture, media artifacts, or release.

The existing [Linux SFU lab](../../docs/SFU-LOOPBACK-LAB.md) proves actual
privately encoded and decoded media on its carefully verified isolated
namespace. That previously required a separate no-peer dummy TEST-NET device
and no default route after loopback-only ICE timed out. The official LiveKit
1.14.1 release includes Windows amd64 ZIP, so absence of a Windows executable
is **not** the blocker. An equivalent dedicated Windows network compartment
available to both interactive native clients must be established and
independently verified before starting a service; signaling-only binding to
127.0.0.1 does not prove that the SDK's ICE/media sockets and server's RTC
ports are isolated. Docker NAT/transparent forwarding/default host interfaces
are not substitutes for the no-uplink invariant.

## Hosted preflight

This branch has a deliberately red read-only preflight on an ordinary
GitHub-hosted Windows 2025 runner. NetTCPIP cmdlets inspect the default
compartment used by ordinary host processes, counting only default routes,
connected non-loopback addresses and compartments. It does not disclose IPs,
network names, gateways, tokens or user information. It never starts a
service, launches clients, captures windows, edits firewall/OS/adapter
settings, or creates virtual networks or containers. A default uplink route
is a concrete blocker for reusing the default compartment. Even without one,
the preflight does not certify isolation; proof of all interface/route/peer
constraints and process membership is required separately. No green result
here can be mistaken for an end-to-end media success.

References:
- [LiveKit 1.14.1 official assets](https://github.com/livekit/livekit/releases/tag/v1.14.1)
- [LiveKit local server / loopback signaling](https://docs.livekit.io/transport/self-hosting/local/)
- [LiveKit media ports and networking](https://docs.livekit.io/transport/self-hosting/ports-firewall/)
- [Microsoft Get-NetRoute](https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-netroute?view=windowsserver2025-ps)
- [Microsoft Get-NetIPInterface](https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-netipinterface?view=windowsserver2025-ps)
- [Microsoft network container isolation](https://learn.microsoft.com/en-us/virtualization/windowscontainers/container-networking/network-isolation-security)

No Windows WGC→SFU→decoded receiver evidence is claimed. Do not relax network
constraints or merge/release on the basis of this diagnostic.
