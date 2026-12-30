# Windows single MSI (development lane; not released)

**Current status:** the native MSI output remains intentionally blocked. A separately named, harmless lifecycle fixture tests the same install, upgrade, Start Menu launch and uninstall machinery. The fixture is NOT Relayhush, never claims voice and is never published/uploaded. The existing source and text-preview release classifications are unchanged. Don't direct a normal Windows user to the build helper as if it were the promised binary client.

## Target user experience, only after the actual native gates pass

1. Download one versioned `relayhush-<version>-windows-x64-client.msi` from the official release. It must state its exact reviewed native capabilities and verification status; the current branch provides no such download.
2. Double-click, read the [Windows binary terms](WINDOWS-NATIVE-PREVIEW.md), and explicitly choose Agree & Install for the current-user setup. Select **Open Relayhush** on the final screen if desired, or open Relayhush from Start. No Rust, C++ tools, PowerShell, external redistributables, administrator password, service, autorun, firewall rule or runtime download. A publisher signature should be checked when published; do not bypass SmartScreen/endpoint protection or instruct users to disable it.
3. Enter the private server/invite from your administrator. The MSI contains no server or private/public service credentials, starts no service, and does not place a call automatically.
4. Install a newer version to upgrade. Use Windows Settings → Apps → Installed apps → Relayhush → Uninstall to remove. Quit the client first; Windows Installer's standard files-in-use/Restart Manager handles file locks. Existing GPUI non-secret settings (separate roaming app data), any server DB and unowned files are not included in the MSI removal manifest. The installer removes only its authored files, current-user registration and shortcut; it removes product directories only if empty. No migration/deletion of a portable server DB. Back up your private server separately.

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

Historical hosted WiX version `3.14.1.8722`, exact observed SHA-256 values (old fixture used the extension; new first-party UI does not load it):

- candle.exe `a464676e2a2191d58e6ca643e89505bfb9628d3e721873a14994d3f4667987e5`
- light.exe `8ee3d7fa5592511152a4d1fc605780eae1b27ac7b41d75d518c958515de39529`
- WixUIExtension.dll `c6b8227782a7268b54c0c161ca300fae869a53ce9889d19c16b6b900ac468dc3`

WiX v3 is archived; the hosted version is pinned for the bounded fixture, not a general endorsement of old tooling. The historical `WixUI_Minimal` fixture embedded UI assets and linked code subject to [WiX v3 MS-RL](https://github.com/wixtoolset/wix3/blob/wix3141rtm/LICENSE.TXT) and would require appropriate corresponding source and license fulfillment on distribution. The core output normally falls outside MS-RL, but this statement does not clear embedded UI files. The new source-only candidate avoids this binary/UI extension closure entirely; it still needs actual table and independent native application/CRT rights verification before release. No unrelated Windows/SDK/third-party executable redistributed. [WiX toolset license overview](https://docs.firegiant.com/wix/), [WiX 3.14.1 Minimal source](https://github.com/wixtoolset/wix3/blob/wix3141rtm/src/ext/UIExtension/wixlib/WixUI_Minimal.wxs), [runner image](https://github.com/actions/runner-images/blob/win25-vs2026/20261213.340/images/windows/Windows2025-VS2026-Readme.md), [per-user install context](https://learn.microsoft.com/en-us/windows/win32/msi/installation-context), [optional Finish action](https://docs.firegiant.com/wix3/howtos/ui_and_localization/run_program_after_install/), [ICE64](https://learn.microsoft.com/windows/win32/msi/ice64), [ICE91](https://learn.microsoft.com/windows/win32/msi/ice91), [ICE69](https://learn.microsoft.com/windows/win32/msi/ice69), [nonrecursive empty-folder removal](https://learn.microsoft.com/windows/win32/msi/removefile-table).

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

### Binary-only assent, verified separately

The canonical narrow Microsoft binary-only terms text travels inside the
crates-only source stage, matches the packaged guide and the native MSI
welcome exactly. First-party MIT and each OSS component's original terms
remain unchanged. The installer uses only the built-in Windows Installer
launch conditions, secure property and standard first-party controls:
[LaunchConditions](https://learn.microsoft.com/en-us/windows/win32/msi/launchconditions-action),
[WiX Publish](https://docs.firegiant.com/wix3/xsd/wix/publish/). Native
new install without affirmative assent (including silent) is refused;
uninstall remains possible. Portable Windows stable family accepts once
on first launch using the ordinary Win32 dialog; decline exits before GPUI
and saves no receipt; affirmative receipt stores the exact revision locally.
An ordinary hosted test checks actual consenting/refusing UI and restart on
the held diagnostic executable. Another actual ordinary test uses a distinctly
named own inert MSI, no SDK and no export, to exercise the exact built-in
terms table, silent refusal, explicit **synthetic fixture-only** acceptance and
uninstall. Final independent package acceptance checks all these facts with
the actual verified native files, actual standard-user portable profile
and its GPUI preferences, never legacy app.ron. These checks do not prove
Microsoft license applicability or grant rights.

## Observed final lifecycle fixture (both hosted x64 images)

[Run 52272305714](https://github.com/paintdrip/relayhush/actions/runs/52272305714), exact source `fd31bbd2ec80687b2e52ce8017c2e41179f08910`, completed successfully on both Windows Server 2022 and 2025 standard hosted jobs (2022 job `161652052133`, 2025 job `161652052700`). Seven Python regressions on each host. This is a first-party harmless lifecycle EXE compiled locally by the job, not Relayhush desktop, native SDK, actual voice, a consumer Windows 11 hardware test or authorization to publish:

| check | observed on both x64 images |
|---|---|
| Actual newly created standard local user | token not admin, actual SID→ProfileList directory, verified LocalAppData, AppData and Start Menu known folders |
| Separate portable client fixture | two generated ZIPs, exact manifest/member sizes and SHA-256, exact portable scope marker; extracted to distinct fresh spaced paths in the standard profile; launched each version twice, verified actual version and executing path, preserved settings/DB sentinel bytes |
| Standard-user MSI | actual service log says LUA-capable/no elevation required; hosted policy rejected normal unmanaged installation with 1625. No bypass, retry with elevation, policy change or standard-user MSI success claim |
| Mechanical MSI lifecycle on existing disposable hosted runner account | MSI install exit 0; exact installed EXE/manifest/member hashes, exact MSI scope marker; canonical absolute Start Menu shortcut points to expected spaced user-profile path; actual launch marker proves executing version/path |
| Actual registration check | supported `MsiGetProductInfoExW` reports installed exact product in unmanaged per-user context 2; no managed (1) or machine (4) registration, both unknown product 1605 |
| Intentional fixture-only failed 0.2.1 upgrade | actual MSI exit 1603 from authored fixture-only error, retained same installed 0.2.0 EXE/manifest/hash, exact shortcut launch, original registration and data; recorded `LIFECYCLE_FIXTURE_ROLLBACK_PASSED` |
| Real numbered upgrade/downgrade | 0.2.0→0.2.1 exit 0, old registry entry absent, new context-2 entry and actual exact launch; downgrade to 0.2.0 rejected 1603; 0.2.1 remains |
| Uninstall and retained data | exit 0; EXE, shortcut and both product registrations gone; existing AppData settings/DB sentinel bytes and unmanaged file in app directory unchanged |

Fixture-specific UpgradeCode `{150e969d-8fe1-417c-b6bf-96c44f022f51}` and ProductCodes 0.2.0 `{A9E4CD1D-B285-59AF-B78C-CEB711573003}`, 0.2.1 `{AFB70B36-F289-5655-B163-23D41E118DDA}` never coincide with real Relayhush. Exact successful run output hashes (not distributable assets, removed at cleanup):

| image | 0.2.0 MSI | 0.2.1 MSI | rollback-only MSI |
|---|---|---|---|
| Server 2022 | `3996938bd6071a638e33fd2c10c8dd11287fd72851c34abe32284d1089f3e900` | `64fb9b28057898b0a0036ef7be1a4e1a43a268b6fa6920f24df4853d089a4a53` | `ee47677bc7eb831dac3c120b5756562c649131bf2394b10b2f6b9422a23f58af` |
| Server 2025 | `865873ba804b0fb887a3e219f65b3286bf4d0263f6db7b3978e1dcb7d6724379` | `65a0a428d1cba29bb11a58c41bf9b7ab38af06d88c39d2dcbad20c3adcd9643c` | `858b152634e768d570e1167937dde83529866f06be875c2e8fb11930063500f9` |

Portable SHA-256 from the same runs, 2022: `a3a47f032be31c87d90fe2a70110c412dbdf201c766543972f84101b00711ae2`, `a375753eddb7ba63b14327eb09cbeee798304c781c507340139ec4ce4693cf9f`; 2025: `819e5b2d7d371978bed0e51553105c9437081d46d1376439b45d92a2df89fb04`, `26654f3d81da677f63952794795faf861673b8e373448044133522df4851602b`. The actual release candidate/installer must repeat all relevant media, privacy, final signed MSI/ZIP content, client hash and install acceptance gates with the real executable. Optional Finish-checkbox UI wiring is authored but has not been driven interactively; the shortcut launch is actual. The user-facing native MSI remains blocked until its installer-specific review and actual acceptance on a suitable Windows client with normal standard-account installation policy. Do not equate server-hosted fixture evidence with an end-user released app.

### Read-only preflight interface for future maintainer and updater

Use Windows Installer [`MsiOpenDatabaseW` read-only](https://learn.microsoft.com/windows/win32/api/msiquery/nf-msiquery-msiopendatabasew) only, never `MsiInstallProduct` during discovery/preflight. Query `Property`: `ProductName=Relayhush`, `Manufacturer=Relayhush`, `ProductVersion=0.2.0`, `UpgradeCode={AC98289C-74C5-430D-9423-E55D033B0913}`, `ProductCode={C13D2F84-951A-5473-AB63-A9CED515D518}`, `ALLUSERS` absent/empty. Summary template (PID 7) `x64;1033`, word count (PID 15) bit 8 means no elevation and bit 2 compressed, page count (PID 14) at least 500. `Directory.installFolder` under LocalAppDataFolder, long name `Relayhush Program`, `File.clientexe` exact desktop, `Shortcut.startShortcut` nonadvertised target `[#clientexe]`, working-directory `installFolder`; actual launch is allowed after interactive first-party `MemberFinish` checkbox only. `CustomAction.LaunchClient` is the installed local FileKey, immediate impersonating, async/no-wait. Fixture-only `FixtureAbort` must not exist in native output. Inspect actual emitted `Binary`, `Media`, `CustomAction`, `ControlEvent`, `InstallExecuteSequence` and file inventory independently before any release; these are authored expectations, not a byte-level read-only scanner result. See [summary template](https://learn.microsoft.com/windows/win32/msi/template-summary), [summary Word Count](https://learn.microsoft.com/windows/win32/msi/word-count-summary), and [MsiGetProductInfoExW](https://learn.microsoft.com/windows/win32/api/msi/nf-msi-msigetproductinfoexw). Only a trusted, explicitly requested and verified installer may be launched by the user; scope markers and MSI table metadata are not publisher authentication.

Stable update preflight checks the actual MSI database read-only: exact product
name, manufacturer, version, x64 template and the package family, plus strictly
absent `ALLUSERS` and summary `PID_WORDCOUNT=10` (original, compressed,
long file names, no elevated privileges). Per-machine/dual-purpose/elevated
packages are never offered as updates to this per-user flavor. No preflight
installation, repair, elevation, custom action or external source selection.
See Microsoft’s [installation context](https://learn.microsoft.com/en-us/windows/win32/msi/allusers)
and [Word Count Summary](https://learn.microsoft.com/en-us/windows/win32/msi/word-count-summary).
The exact SDK source patch and installer tool lock use specific Git
[unset text attributes](https://git-scm.com/docs/gitattributes) so Windows source exports
retain reviewed bytes, rather than weakening checks to accept rewritten input.

## Same-host frozen final candidate member assembly (source-only gate)

`python scripts/build_verified_member_packages.py --expected-project-sha <frozen S> --build-root <GITHUB_WORKSPACE parent>/rh-nf-<GITHUB_RUN_ID>` is an offline assembly step on the original authorized hosted final-run workspace **after** actual runtime and independent legal review. This wrapper re-fetches the exact first-party keyless review from the fixed review ref, hashes the approved inventory, source, full stage and all proof bytes; no local receipt or user-provided lock grants approval. The existing package.py CLI still requires its checked-in reviewed lock. Only the authenticated wrapper may call its internal validator. Two exact signed proof files are mandatory: `proofs/approved-native-installer.json` (existing lock schema) and `proofs/installer-toolchain-review.json` (exact `wix_toolchain_lock_sha256`, `binary_streams` mapping each embedded MSI Binary row to `{sha256,size}`, and `rights_proof` `{path,sha256,size}` bound to original independent signed proof files). The rights proof must document corresponding license/source of actual WiX UI binaries/assets, not declare blanket permission. Compare actual MSI streams via `MsiOpenDatabaseW` read-only and `MsiRecordReadStream`; no install action during inspection. No SDK/server in member files, clean child environments, same exact desktop hashes, own flavor marker and manifest. Successful local assembly is not release or publication authorization. `evidence/member-release-receipt.json` is written only after actual MSI inspection and native GUI install/launch/restart/uninstall/profile retention plus ordinary-user portable launch/restart; a hidden/noninteractive desktop failure blocks the marker. No physical or standard-user MSI success is implied by runner-account MSI execution. An inert separate fixture workflow inventories actual WiX streams without native binary or upload.

The independent installer review must enumerate the complete built-in MSI Binary stream set and sorted four-column CustomAction table. No custom action may be active in an automatic installer sequence; LaunchClient is available only through the Finish checkbox after a new successful interactive install. The observer uses the official [Windows Installer database functions](https://learn.microsoft.com/en-us/windows/win32/msi/database-functions).


## First-party MSI UI source candidate (no WiX UI extension)

The earlier microscope [52283643760](https://github.com/paintdrip/relayhush/actions/runs/52283643760/job/161689690635) observed seven embedded WiX streams and a print-EULA DLL action in the old WixUI_Minimal fixture. That is historical evidence only. Exact WiX 3.14.1 tag `wix3141rtm` resolves to `b40e9a32c24033e11b77baf2c91a704382f898ed`. Its [Common_Platform source](https://github.com/wixtoolset/wix3/blob/b40e9a32c24033e11b77baf2c91a704382f898ed/src/ext/UIExtension/wixlib/Common_Platform.wxi) embeds `uica.dll` built by [uica.vcxproj](https://github.com/wixtoolset/wix3/blob/b40e9a32c24033e11b77baf2c91a704382f898ed/src/ext/UIExtension/ca/uica.vcxproj), linking dutil/wcautil and native system libraries. [Common.wxs](https://github.com/wixtoolset/wix3/blob/b40e9a32c24033e11b77baf2c91a704382f898ed/src/ext/UIExtension/wixlib/Common.wxs) and [UIExtension.wixproj](https://github.com/wixtoolset/wix3/blob/b40e9a32c24033e11b77baf2c91a704382f898ed/src/ext/UIExtension/wixlib/UIExtension.wixproj) map six original icons/bitmaps; tree metadata sizes agree with the historical streams, but no original package-byte comparison or complete native CRT object audit was performed. [MS-RL at the exact tag](https://github.com/wixtoolset/wix3/blob/b40e9a32c24033e11b77baf2c91a704382f898ed/LICENSE.TXT) §§3(A,D,E) governs actual embedded WiX code/source and notices; [.NET Foundation's clarification](https://docs.firegiant.com/wix/) concerns packages generated by the tool merely as output, not copied embedded code. The design now avoids that avoidable redistribution uncertainty instead of claiming license clearance.

`package.py::member_ui` authors original text/coordinates, standard MSI controls and standard/OS dialog events. Welcome has one Install action, cancel uses native dialog semantics, progress is modeless and subscribes to Installer's progress event, removal has its own confirmation, same-version interactive setup is conservative and exits without changing files, success has unchecked optional Open, failure and cancellation have separate exit dialogs. No automatic application launch, foreign CustomAction, Binary row, icon, bitmap or copied WixUI authoring. `build-msi.ps1` loads only pinned candle/light core, not WixUIExtension. `ARPNOMODIFY=1` remains; Windows Settings uninstall and transactional major upgrade are unchanged. `MemberError` and `FilesInUse` are authored to the public [ICE20 contract](https://learn.microsoft.com/windows/win32/msi/ice20), with OS error buttons and an explicit choice to retry, cancel or continue. [WiX Dialog schema](https://docs.firegiant.com/wix3/xsd/wix/dialog/), [InstallUISequence](https://learn.microsoft.com/windows/win32/msi/installuisequence-table), [progress control](https://learn.microsoft.com/windows/win32/msi/progressbar-control), [EndDialog](https://learn.microsoft.com/windows/win32/msi/enddialog-controlevent), [success event](https://learn.microsoft.com/windows/win32/msi/exit-dialog), [Type 18](https://learn.microsoft.com/windows/win32/msi/custom-action-type-18). The same authoring is used by lifecycle and native package generators. No changes to portable path or marker.

Required actual MSI independently reviewed record fields now are `binary_streams: {}`, `custom_actions: [["LaunchClient","210","clientexe",""]]`; controls exactly `[["MemberFinish","Finish","DoAction","LaunchClient","MEMBER_LAUNCH = 1 AND NOT Installed"]]`, scheduled custom actions empty. `proofs/installer-toolchain-review.json` still requires the current exact `wix_toolchain_lock_sha256` and real independent hash-bound `rights_proof`. Empty Binary does **not** make a native app/CRT rights review optional. The previous tool lock and old stream review are incompatible with this source. Local XML and admission regressions are not proof that WiX successfully linked or that Windows GUI installation works; the harmless hosted fixture with read-only table inspector and actual lifecycle must be run independently before a release claim. No new native binary is approved by this change.

### Actual first-party-dialog fixture, December 28

The [new inert MSI microscope](https://github.com/paintdrip/relayhush/actions/runs/52287673857) opened the resulting Windows Installer database: **zero embedded Binary streams**, and only `LaunchClient` (type 210) explicitly tied to the optional Finish checkbox. No third-party banner, icon, bitmap or print helper is embedded. The [same per-user fixture tested on Windows Server 2022 and 2025](https://github.com/paintdrip/relayhush/actions/runs/52287673894) passed shortcut launch, upgrade/rollback, downgrade refusal, uninstall/data preservation on the permitted account; each hosted policy returned 1625 for the standard-user MSI and was not overridden. These results confirm the newly authored installer machinery, not a released native application or physical Windows 11 acceptance. The production database and exact program still require their own review and run.
