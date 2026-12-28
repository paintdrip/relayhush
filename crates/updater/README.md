# Manual verified updater core (alpha)

The updater is a local Windows x64-only library. It discovers newer alpha releases from the official `paintdrip/relayhush` GitHub release API and stages verified ZIPs for manual handling. The default path never writes to the running installation, extracts into user folders, invokes downloaded application executables, launches a helper, or applies updates automatically. The independent experimental publisher-verifier feature is disabled by default. Other platforms return `UpdateError::Unsupported` without a network request.

## API

- `check_for_update(current_version, BuildFlavor::{TextPreview,NativeVoice}, Channel::Alpha)` returns the newest compatible offer in the bounded official release listing, or `None`. Optional `check_for_update_cancellable` accepts a cancellation atomic. Version comparison is SemVer; drafts, stable/non-alpha releases, equal versions, downgrades, wrong flavor/architecture and source archives cannot become offers.
- `Offer` has read-only getters for release version, plain untrusted notes, exact filename, byte size, official release URL and flavor. The exact candidate names are `relayhush-{version}-windows-x64-text-preview.zip` and `relayhush-{version}-windows-x64-native-voice.zip`; there is currently no authorized public native voice release.
- `download_verified(&Offer, &AtomicBool, &mut FnMut(Progress))` is blocking; call on a background worker, not UI/render. Progress reports checksum checking, bytes downloaded, archive validation and completion. Cancellation is checked between network requests/reads and decompressed chunks; bounded blocking I/O may still delay cancellation. Errors contain stable categories, never signed CDN URLs or private paths.
- `VerifiedDownload` exposes the staged ZIP path and directory, version, `signature_verified() == false` for the default integrity-only path and explicit `discard(self)`. Success leaves the randomly named local temp directory available for manual review; the OS may clean temp storage later. On failure/cancellation, RAII rolls back only the updater's own partial temporary directory. `discard()` removes only that archive and empty directory, rejects redirected/symlink/reparse leaf and ancestor paths, and holds the Windows directory itself against replacement during removal; never recursively deletes an installation. Manual data may remain if cleanup cannot safely proceed.

## Integrity, boundaries, and manual rollback

The API request uses the exact official HTTPS GitHub release URL; asset URLs must match the repository/tag/filename exactly. Redirects are manual, bounded and restricted to the exact original URL or known GitHub release CDN hosts; credentials, other hosts/ports, HTTP, user proxies and arbitrary redirects are rejected. The metadata and download streams are bounded; download cap 64 MiB. Both the selected ZIP and `SHA256SUMS.txt` must have a valid GitHub asset SHA-256 digest; the downloaded checksum file must match its own digest and list the selected filename exactly once with the same digest. The resulting ZIP also must match its declared size and SHA-256.

Archive inspection preflights exact classic EOCD entry counts/central header spans and rejects ZIP64 locator or unsupported creator systems before parser allocation, checks overlapping/header inconsistencies and raw local extra metadata (no hidden Unix/hardlink metadata), CRC via complete entry reads, expansion size/ratio, duplicates including ASCII case-insensitive collisions, Windows reserved device names, traversal/backslashes/ADS/short-name aliases/trailing dots/spaces, symlinks/nonregular/reparse metadata and unknown executable/archive/library payloads. Both exact root executables must be structurally Windows x64 PE executables. This does not prove a binary's build flavor from its machine code or detect every statically linked dependency: exact release filename/metadata selects the flavor; the existing release CI PE/linker/notice gate remains separate. Current policy rejects unrecognized binary payloads rather than guessing what a future package needs.

**SHA-256 and HTTPS provide integrity/transport checks, not a publisher signature.** The Windows executable is not Authenticode-signed; the default build does not contain a trusted runtime signer/provenance verifier. Release CI separately verifies official GitHub keyless attestations for alpha.2, but the client cannot treat that as a locally verified signature. The updater does not offer a signed-only apply API or a fake fixture signer. A future automatic update mechanism needs a trusted, independently distributed publisher public key, version/flavor/hash-bound signed metadata, replay/rollback protection and reviewed key rotation/revocation. The locked dependency graph already contains `ring` but no signer key, signature format or signed metadata is supplied; additional crypto is not required for this manual-only scope. Never substitute a digest for authenticity or weaken the signature gate.

Manual application, if the operator chooses to proceed after reviewing the verified unsigned ZIP:

1. Close desktop clients and **stop the existing server**. Keep the previous application directory and back up the full portable install (desktop/server executables, notices and configuration) and the SQLite database (`relayhush.sqlite` or configured path; include any WAL/SHM sidecars if present). Verify the backup is readable. Know which working directory contains the database.
2. Extract into a **new empty directory** yourself, not over the previous installation. Keep all notices and documentation. Do not copy incoming files over your existing database or executables. Review the unsigned release and choose whether to manually run it; this library never runs anything.
3. If migrating existing data, use a *copy* of the backup database in the new installation only after reviewing version compatibility. Do not let the new and old servers write the same database simultaneously. Keep the original data untouched.
4. If the new version fails, close/stop it. Return to the unchanged previous directory with its original database, or restore the previously verified backup; do not use a potentially newer migrated database with the old server. The updater itself does not mutate installs and therefore performs no production executable swap or rollback.

## Verification

```sh
cargo test -p relayhush-updater --locked
cargo clippy -p relayhush-updater --all-targets --locked -- -D warnings
```

Tests use deterministic fixture JSON, ZIP bytes, cursor/read failures and isolated temp directories. No live network, downloads, physical Windows, signer key or update installation tests are claimed. Failure/cancellation fixtures verify the old installation and database remain intact and only the updater's own temp staging is removed. Release packaging must review the new dependency closure/third-party notices before publishing any text executable (do not skip the existing release audit gate).

Official sources: [GitHub REST releases](https://docs.github.com/en/rest/releases/releases), [release assets and digest](https://docs.github.com/en/rest/releases/assets), [ureq 3.6 configuration](https://docs.rs/ureq/3.6.0/ureq/config/struct.Config.html), [zip 9.10.1 archive validation](https://docs.rs/zip/9.10.1/zip/struct.ZipArchive.html), [SemVer](https://semver.org/), [Microsoft Windows naming restrictions](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file).

See [GitHub provenance implementation and future one-click policy](../../docs/UPDATE-PROVENANCE.md).


## Experimental explicit publisher-verifier feature (not enabled in current release)

See [portable publisher verification and independent gates](../../docs/PORTABLE-PUBLISHER-VERIFIER.md). Only a separate, explicit Windows x64 TextPreview operation with `portable-provenance` compiled fetches/runs the pinned official GitHub helper and independently checks the exact ZIP and signed checksum manifest. It retains an opaque no-write/no-delete held archive token and exposes the verified tag commit; no Authenticode or automatic apply. Default download remains integrity-only. No silent downgrade, no managed/voice verifier or bundled helper. The separate no-upload hosted workflow and exact optional Cargo notice audit must pass; no current release configuration changed.
