# Windows single MSI (development lane; not released)

**Current status:** the native MSI output remains intentionally blocked. A separately named, harmless lifecycle fixture tests the same install, upgrade, Start Menu launch and uninstall machinery. The fixture is NOT Relayhush, never claims voice and is never published/uploaded. The existing source and text-preview release classifications are unchanged. Don't direct a normal Windows user to the build helper as if it were the promised binary client.

## Target user experience, only after the actual native gates pass

1. Download one versioned `relayhush-<version>-windows-x64-client.msi` from the official release. It must state its exact reviewed native capabilities and verification status; the current branch provides no such download.
2. Double-click and accept the current-user setup. Select **Open Relayhush** on the final screen if desired, or open Relayhush from Start. No Rust, C++ tools, PowerShell, external redistributables, administrator password, service, autorun, firewall rule or runtime download. A publisher signature should be checked when published; do not bypass SmartScreen/endpoint protection or instruct users to disable it.
3. Enter the private server/invite from your administrator. The MSI contains no server or private/public service credentials, starts no service, and does not place a call automatically.
4. Install a newer version to upgrade. Use Windows Settings → Apps → Installed apps → Relayhush → Uninstall to remove. Quit the client first; Windows Installer's standard files-in-use/Restart Manager handles file locks. Existing eframe non-secret settings (separate roaming app data), any server DB and unowned files are not included in the MSI removal manifest. The installer removes only its authored files, current-user registration and shortcut; it removes product directories only if empty. No migration/deletion of a portable server DB. Back up your private server separately.

Per-user app files are in `%LOCALAPPDATA%\Relayhush Program`, not the roaming application-settings directory. The lifecycle fixture has a deliberately different name, directory, product/upgrade family, EXE and data root. A numeric MSI `major.minor.build` version must increase monotonically; package versions are not inferred from a prerelease suffix. Keep the approved release-number mapping, versioned filename and native Cargo version together in release evidence; older versions are rejected and equal versions must not be republished. `MajorUpgrade` is transactionally scheduled after InstallInitialize.

## Maintainer: exact integration contract (future, fail closed today)

The native candidate must first pass the independent actual Windows scope/codec/link/runtime and notice/licensing/patent review. `tools/native-notices/native_package_evidence.py verify-private-package` is called by the generator on the complete stage against the exact actual inventory, exact separately reviewed approval, independent expected graph, and private review evidence. The server stays outside the installer; complete original third-party closure and candidate build information are retained (including the review's full package manifest). No stock fallback. An independently reviewed repository change must supply `tools/windows-installer/approved-native-installer.json`; this file deliberately does not exist now. Required schema:

```json
{
  "schema": "relayhush-native-installer-review-v1",
  "candidate_inventory_sha256": "64 lowercase hex digits",
  "source_commit": "40 lowercase hex digits",
  "product_version": "0.2.0",
  "native_review_sha256": "64 lowercase hex digits",
  "expected_graph_sha256": "64 lowercase hex digits",
  "installer_toolchain_review_sha256": "64 lowercase hex digits"
}
```

The reviewed ProductVersion is the normal numbered **0.2.0** target (without `-alpha`), and must match both actual desktop/server versions in the accepted Cargo workspace inventory. The last hash binds actual private `installer-toolchain-review.json` (with matching WiX provenance/embedded asset licensing and exact reviewed compiler/runtime records), never an untrusted build's own "PASS" flag. The lock must be separately reviewed and checked in at an immutable revision, not created during a candidate build. It must not be filled with fabricated fixture values. The native gate additionally checks complete actual candidate source/host/target/executable/notice inventory and same-byte private-server/audio/video/privacy acceptance. The post-build gate must independently inspect all MSI database tables, extracted file hashes and exact embedded UI source/license, then test the **same final installed client bytes** in the actual private media acceptance lab (no substitute text fixture or separate source rebuild). Verify/sign/attest the exact final MSI bytes and re-download them before any future authorized publication. Windows application signing and cryptographic GitHub provenance are different; no existing signing certificate or installer publication authorization is claimed.

```powershell
python tools/windows-installer/package.py --mode native --payload $candidateStage `
  --inventory $candidateInventory --review $independentNativeReview `
  --expected-graph $independentGraph --review-support $privateReviewMaterial `
  --version 0.2.0 --output $freshWxs
./tools/windows-installer/build-msi.ps1 -Source $freshWxs -Output $freshMsi
```

These are maintainer-only commands. `package.py` refuses unapproved native candidate, unknown/extra/case-colliding/reparse/altered payload files; after the full native verifier it omits precisely the server EXE and server-only SBOM for the client. It restages exact approved client bytes, retains the complete candidate manifest under `CANDIDATE-PACKAGE-MANIFEST.json` and emits a derived actual `PACKAGE-MANIFEST.json` (`schema:1`, `files` maps every client member other than that manifest itself to `{sha256,size}`). It installs only the explicit ASCII/LF `relayhush-installation.txt` flavor marker (`relayhush-windows-x64-msi-v1\n`) and approved client files. `build-msi.ps1` uses the image-provided WiX 3.14.1.8722, the byte-pinned `wix-toolchain-lock.json` and exact local compiled files, runs candle and light with MSI ICE checks enabled, and never invokes the network or installs/downloads tools. The output is a normal x64 Windows Installer database and embedded cabinet, not a bootstrapper. Do not copy WiX compilers or any MSVC DLL into user assets.

## Toolchain and test evidence

The image used by the hosted fixture is Windows Server 2025 x64, not a consumer Windows 11 hardware/voice proof. The first run [52267026809](https://github.com/paintdrip/relayhush/actions/runs/52267026809) ran four input/structure regressions successfully and reached WiX light; it identified duplicate `ARPNOMODIFY`, already supplied by pinned WixUI_Minimal. The second run [52267365512](https://github.com/paintdrip/relayhush/actions/runs/52267365512) reached MSI ICE validation; ICE64 correctly objected to the shared `Programs` ancestor. The new path owns only the product-specific directory directly under LocalAppData, not another app's shared folder. Neither failed run installed anything. ICE91 is expected for a per-user-only package; ICE69 same-feature shortcut reference is a warning, not disabled. Both fixes were covered by failing-then-passing local tests. No validation suppression, privilege workaround, SDK distribution, or downloadable artifacts.

Hosted WiX version `3.14.1.8722`, exact observed SHA-256 values:

- candle.exe `a464676e2a2191d58e6ca643e89505bfb9628d3e721873a14994d3f4667987e5`
- light.exe `8ee3d7fa5592511152a4d1fc605780eae1b27ac7b41d75d518c958515de39529`
- WixUIExtension.dll `c6b8227782a7268b54c0c161ca300fae869a53ce9889d19c16b6b900ac468dc3`

WiX v3 is archived; the hosted version is pinned for the bounded fixture, not a general endorsement of old tooling. Before actual release, independently review exact emitted `WixUI_Minimal` UI assets and any linked code under [WiX v3 MS-RL](https://github.com/wixtoolset/wix3/blob/wix3141rtm/LICENSE.TXT) and supply corresponding source and license for any embedded WiX work. The core output normally falls outside MS-RL, but this statement does not clear embedded UI files. Actual MSI table/asset evidence and appropriate source/notice fulfillment belong in the installer-specific review. No unrelated Windows/SDK/third-party executable redistributed. [WiX toolset license overview](https://docs.firegiant.com/wix/), [WiX 3.14.1 Minimal source](https://github.com/wixtoolset/wix3/blob/wix3141rtm/src/ext/UIExtension/wixlib/WixUI_Minimal.wxs), [runner image](https://github.com/actions/runner-images/blob/win25-vs2026/20261213.340/images/windows/Windows2025-VS2026-Readme.md), [per-user install context](https://learn.microsoft.com/en-us/windows/win32/msi/installation-context), [optional Finish action](https://docs.firegiant.com/wix3/howtos/ui_and_localization/run_program_after_install/), [ICE64](https://learn.microsoft.com/windows/win32/msi/ice64), [ICE91](https://learn.microsoft.com/windows/win32/msi/ice91), [ICE69](https://learn.microsoft.com/windows/win32/msi/ice69), [nonrecursive empty-folder removal](https://learn.microsoft.com/windows/win32/msi/removefile-table).

Local gate: `python -m unittest discover -s tools/windows-installer -p 'test_*.py' -v`. The isolated workflow `.github/workflows/windows-user-installer-lab.yml` runs only on its dedicated branch, compiles two harmless package versions from first-party C# in runner temp, and checks their actual installed hashes, local user identity, Start Menu shortcut target/working dir and launched version, registration, downgrade rejection, upgrade, uninstall and unchanged fixture settings/database sentinel bytes under the temporary separate standard account. The sentinel DB is intentionally not an actual server database. Do not count this fixture as native client acceptance or clean Windows physical-device evidence.

The third attempt [52267610193](https://github.com/paintdrip/relayhush/actions/runs/52267610193) emitted both fixture MSIs after checked ICE validation; standard-account test initialization then failed. [52268278450](https://github.com/paintdrip/relayhush/actions/runs/52268278450) proved the actual separate token and registered profile but inherited environment prevented known-folder access. Using .NET ProcessStartInfo without supplying a parent environment fixed that in [52268758376](https://github.com/paintdrip/relayhush/actions/runs/52268758376): actual standard token, LocalAppData, AppData and Start Menu were correct. MSI service explicitly marked the package LUA-capable with no elevation required, but policy rejected unassigned non-admin application install with code 1625. No policy settings changed, no admin credentials requested and no bypass. See [Microsoft DisableMSI policy](https://learn.microsoft.com/windows/win32/msi/disablemsi), [CreateProcessWithLogonW](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-createprocesswithlogonw), [public standard hosted runners](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax). The separate fallback mechanical lifecycle on existing disposable hosted runner account, if it passes, is explicitly not a standard-user install claim. Both Windows Server 2022 and 2025 x64 free standard images list the same exact WiX version; no paid or private machine.

Portable sibling (same gate and exact desktop bytes, independent final archive verification):

```powershell
python tools/windows-installer/package.py --mode native --format portable --payload $candidateStage `
  --inventory $candidateInventory --review $independentNativeReview `
  --expected-graph $independentGraph --review-support $privateReviewMaterial `
  --version 0.2.0 --output relayhush-0.2.0-windows-x64-client.zip
```

Exact root allowlist: `relayhush-desktop.exe`, `LICENSE`, `WINDOWS-NATIVE-PREVIEW.md`, `native-components.json`, `sbom-desktop.cdx.json`, `BUILD-INFO.json`, `CANDIDATE-PACKAGE-MANIFEST.json`, `PACKAGE-MANIFEST.json`, `relayhush-installation.txt`; actual independently reviewed notice paths under `third-party/{rust,rust-toolchain,native}/`. Marker is `relayhush-windows-x64-portable-v1\n`, exactly ASCII trailing LF. ZIP is fully re-read and every member's size and SHA-256 verified after creation. Marker is a scope discriminator, not provenance or permission to launch. Product IDs: stable UpgradeCode `{ac98289c-74c5-430d-9423-e55d033b0913}`, 0.2.0 ProductCode `{c13d2f84-951a-5473-ab63-a9ced515d518}`. Native client release remains blocked.
