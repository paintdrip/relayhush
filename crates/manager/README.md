# Managed desktop store (development core)

Desktop-only explicit managed bootstrap accepts only the opaque `PublisherVerified`
from the runtime managed provenance policy. Portable installations remain separate.
The store never launches, overwrites, deletes, adopts or migrates an existing
portable folder; it does not open or modify server configuration, any server
process, or user chat SQLite databases. The supervisor owns child process and
activation protocol, not this library.

Windows initialization resolves LocalAppData using SHGetKnownFolderPath, accepts
fixed local NTFS only, and allocates a fresh 128-bit random private root. Its
protected inheritable root DACL grants Owner Rights and LocalSystem; tests on an
actual Windows normal-user runner must check effective access. Ancestor directory
handles disallow delete sharing, are inspected for reparse points and same volume,
and the root marker stores its volume serial and 128-bit file ID. Code files
reject hardlinks and reparse points. The existing stable manager root executable
is checked against the initial verified manifest; updates never replace it.

Layout:

- `relayhush-manager.exe` stable manager from initial verified artifact
- `managed-root.json`, `manager.lock`, `control.sqlite`: root identity, exclusive
  session lock, transactional control state (not chat DB)
- `versions/<32hex>/`: fresh exact verified package inventory; immutable by policy
- `prefs/<32hex>/app.ron`: separate managed desktop nonsecret preferences only
- `sessions/<32hex>/`: fresh mailbox directories

The verified ZIP is rehashed from its held file, manifest schema 1/version/flavor/
manager ABI and exact file inventory are checked, and every extracted regular
file must have the manifest size and SHA-256. Files are created with CREATE_NEW
semantics and flushed. Each manifest digest is recorded with its version
reference. Before a child launch, `validated_desktop` checks the approved active/
pending reference, exact receipt + all file hashes, no unlisted on-disk files,
normal prefs path, and owns file/directory handles. The supervisor must hold this
guard at least through process creation, preferably throughout the child lifetime.
The stored identity marker and manifest receipts are local records, not an
independent signature check on each boot. They are protected by the private
root ACL and the path/handle checks; the current implementation validates
root identity but does not independently re-audit the DACL on reopening.
A process already executing as the same user (or administrator/SYSTEM) may
modify local records and files and is outside this trust boundary; do not
treat the root as tamper-proof against that adversary. Windows native tests
must validate the actual root ACL before release.

Journal states (control.sqlite, DELETE journal and synchronous=EXTRA): PREPARED
(old active), QUIESCED (only now copy the old managed app.ron, if any), PROBING
(old active), COMMITTED_UNEXPOSED (new active, old high-water), ACTIVATION_INTENT
(new active and highest exposed version), ACTIVE (new active, no pending).
The supervisor must quiesce its own old desktop before calling `quiesced`, and
persist ACTIVATION_INTENT before any candidate exposure. The desktop holds
an exclusive nontruncating `prefs/<32hex>/desktop.lock` before reading/writing
prefs and through final persistence. The manager takes that same no-sharing,
ordinary single-link lease for both generations while copying prefs, and checks
the target generation lease before launch (release before spawn so the desktop
can obtain it). A terminating child from an earlier manager crash therefore
blocks copying or duplicate launch while its writer handle remains live. If
the child cannot acquire its own lock, it must fail before loading preferences;
the supervisor tracks the child/job, not an arbitrary external process.
Recovery before intent
selects the old code AND prefs together. From intent onward it selects the
candidate; never silently revert possibly changed preferences. Previous and
incomplete artifact generations remain untouched; no automatic deletion/cleanup
of existing version or preference files is performed. New attempts use fresh
random IDs. A failure during initial bootstrap leaves an inert private root
without usable control state or manager supervision. No automatic server update.

Verification: `cargo test -p relayhush-manager --locked` exercises fixture-only
journal, disk reopen, rollback, link/prefs, path and package integrity checks;
cross-target Rust typechecking is not a Windows runtime test. A real Windows
native test of DACL/handle semantics, junction and process lifetime, startup
probation and interruption/restart remains mandatory before publication.

Primary references: [Known folders](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath),
[CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew),
[FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info),
[Windows security descriptor strings](https://learn.microsoft.com/en-us/windows/win32/secauthz/security-descriptor-string-format),
[SQLite atomic commit](https://sqlite.org/atomiccommit.html),
[SQLite synchronous pragma](https://sqlite.org/pragma.html#pragma_synchronous).

## Isolated hosted GUI lifecycle fixture

The `cfg(test)`-only store entry points
`fixture_initialize_archive(path, version, digest)`,
`fixture_stage_archive(path, version, digest)`, and
`fixture_reopen_root(root)` exist solely for the separate hosted Windows x64
actual GUI lifecycle lab. They refuse execution unless both
`GITHUB_ACTIONS=true` and `RELAYHUSH_MANAGED_E2E_ALLOWED=1` are explicitly set.
Archive inputs must be absolute `.zip` paths on ordinary fixed local NTFS,
with guarded ancestors, single-link read-only handles denying write/delete
sharing. The fixture rehashes the exact held file, verifies manifest version,
schema and each entry and uses the same private extractor, initialization,
staging and manager identity/receipt validation as production. The fixture is
unsigned **only** because the binaries are locally built isolated runner test
inputs. Neither the fixture entry points nor an unsigned caller exists in a
non-test build. The production API still accepts only opaque
`PublisherVerified` from the independent provenance policy.

The harness retains only the newly generated UUID root and may clean up that
specific owned root after the manager, child and all guards exit. Never delete
the common Managed directory, any existing root, any portable files or any
external database. An inert failed fixture remains under its fresh root on the
disposable runner. No fixture binary, archive or runtime artifact is published.
Passing the GUI fixture would establish that one controlled hosted lifecycle
worked, not publisher provenance, physical Windows device acceptance, or a
complete release authorization.
