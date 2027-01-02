# Windows x64 text-only alpha

This **development diagnostic preview (not Authenticode-signed)** contains `relayhush-desktop.exe` and `relayhush-server.exe`, built without the optional native voice SDK. The archive is deliberately text-only: no calls, screen sharing, application audio or call HUD in this binary. The experimental media source is available in the separate source archive; native SDK binaries are not distributed pending LGPL compliance.

1. Extract the entire archive, including `third-party/` and `LICENSE`. Keep the notices when redistributing the original archive. Compare the ZIP SHA-256 with the release's `SHA256SUMS.txt`.
2. Start `relayhush-server.exe` from that folder; a loopback-only server listens at `http://127.0.0.1:8080`. SQLite creates `relayhush.sqlite` in the working directory. Keep it private; no automatic deletion.
3. Open `relayhush-desktop.exe`. Enter a fictional or chosen display name to create a local identity. Create a private space, open a second instance, invite that identity and send messages. Sessions and bearer keys are sensitive; do not share them. No account recovery in this alpha.
4. From PowerShell, check `./relayhush-desktop.exe --self-check`; this binary must report `native voice compiled: false`. Run the app as a normal user. If a Microsoft C++ runtime DLL is requested, use only the [official Microsoft Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170). It is not bundled.
5. Close the clients, then stop the local server with Ctrl+C. Do not expose port 8080 to the Internet or run this preview for strangers.

The hosted CI package gate checks the actual x64 PE architecture, linker map and imported DLLs, the exact reviewed Cargo registry graph and notices, and exercises the actual packaged server/client feature flags plus two independent loopback identities, invite, outsider authorization and message round-trip. This does not certify a clean physical Windows installation or real audio/video. See the [source repository](https://github.com/paintdrip/relayhush) acceptance matrix.

## Language and updates (alpha.2 and later)

Choose English or Russian on sign-in or in Settings. The startup update check is an opt-out preference. Click Check for updates in Settings to query the official public alpha releases; a newer compatible Windows x64 text preview becomes an offer. Check manually to retry. Download only after choosing the button; progress and cancellation are shown. The app checks official asset digests, SHA256SUMS.txt, downloaded bytes and ZIP layout, then offers to open only the verified download folder. This is integrity-only, not publisher authentication. The intended alpha.3 text preview also offers a separate explicit **Download + verify GitHub publisher (use temporary helper)** button. Only that button downloads and executes a pinned official GitHub CLI archive (~15 MB) in a temporary isolated process to independently authenticate the exact held archive and signed checksum manifest. It requires no sign-in and does not install the helper, execute Relayhush, apply or replace files. Neither option verifies Authenticode. No forced restart.

Before manually updating, close desktop and server, back up the full old directory and SQLite database (including any WAL/SHM sidecars); extract the new ZIP into a new empty directory. Use a copy of the database when migrating, never run two servers on the same database. Roll back by returning to the unchanged older directory/database, not by opening a newer migrated database in an older server. See [verified download and manual rollback](../crates/updater/README.md). If running alpha.1, download alpha.2 from the official Releases page yourself first.

### Ordinary CI version identity

The ordinary Windows text build, PE import/architecture checks, local
executable smoke, external registry notice scope and final archive guard
remain mandatory for the allowlisted 0.2.0 or 0.2.1 version. The local disposable
fixture namespace is derived from the exact workspace manifest
(`relayhush-<version>-ci-text-fixture`), not a public release filename. The
historical portable-publisher-adoption upload is restricted to its original
branch and exact 0.2.0 only; a 0.2.1 fixture is never uploaded. The explicit
public-alpha2 publisher verification remains a separate historical probe, not
authority for the current client. The private source-export directory labels
of the existing GPUI and locally assisted build smoke are not product release
names. Native linked-package review and release authorization remain separate.
