# Restricted exact member bytes transfer (source design, inactive)

The final hosted builder is read-only and its disk is ephemeral. A successful
same-host review and MSI/portable smoke otherwise loses the verified bytes.
No public native download is authorized by this design. The old frozen run
must not change.

The owner may separately authorize one exact frozen source and a conditional
encrypted transfer to the owner's Dot cloud. Only after explicit authorization,
generate a **dedicated age v1.4.0 post-quantum** recipient and identity on the
authorized cloud computer; store the identity locally with restricted
permissions, never in the repository, workflow, artifact, chat or shared
library. Verify the pinned official age tool and inert round-trip there before
creating the exact frozen ref. Use the same one public recipient (not a password,
legacy X25519 or an SSH/plugin key). The age author explicitly recommends the
native post-quantum recipient for publicly retained ciphertext:
[age v1.4.0](https://github.com/FiloSottile/age/releases/tag/v1.4.0),
[post-quantum guidance](https://age-encryption.org/pq-warning),
[format](https://c2sp.org/age@main),
[official release asset hashes](https://github.com/FiloSottile/age/releases/expanded_assets/v1.4.0),
[upstream Sigsum verification](https://github.com/FiloSottile/age/blob/v1.4.0/SIGSUM.md).

The final independently authenticated review record may include the additional
owner-approved source-only proof
`proofs/restricted-member-transfer-authorization.json`. Its exact public
recipient and SHA-256, full candidate identity (repository, commit, tree,
run/attempt, Cargo lock and features), exact two member asset names, one-day
retention, destination and conditional authorization must match. The source also pre-binds the SHA-256 of the single authorized Dot-cloud
public recipient (not key material) in `scripts/restricted_member_transfer.py`.
Signer and held builder refuse any different recipient even if its own proof
self-hash agrees. The exact source commit/tree and that fingerprint still
require separate user approval before final ref creation. The existing
OIDC source-ref proof and owner-only first-creation restrictions still apply.
This proof is permission to transfer **only** the exact MSI and portable ZIP
built from the independently approved runtime/notice/package stage and that
pass actual install/restart/deinstall checks. It is not a rights approval or
a physical acceptance record. Missing or changed proof, recipient, assets,
review, runtime or smoke fails closed.

After local review and actual MSI/portable smoke, the same ephemeral runner
uses only pinned official age v1.4.0 Windows AMD64 executables from the exact
release ZIP SHA-256
`127128b0b996b289f83515cf623665c720260cbfbb3546fbf5954e5f50b7b45f`.
No runner receives a private identity. Encryption enforces
`AGE_PQC_REQUIRED=YES`, one native hybrid recipient and fresh output. The
pinned inspector checks the one `mlkem768x25519` stanza, PQ status, no armor,
and exact original payload size. Recheck the held originals, review and
receipt after encryption. Output exactly two `.age` ciphertexts and a
hash/size manifest binding the verified input and encrypted bytes. No plain
MSI, ZIP, EXE, SDK, DLL, installer proof or key is uploaded. An explicit
success output controls one-day immutable Actions artifact retention.

Anyone may retrieve public Actions artifact *ciphertext*. The user's explicitly
authorized Dot is the only intended holder of the decryption identity. After
authenticated download and archive/artifact SHA verification, enforce exact
entry names and manifest hash; decrypt locally, compare both SHA-256 and sizes
against the independently verified member receipt; do not put plaintext in
public Actions or conversation. A private draft/authorized owner delivery and
the physical two-Windows headset/WAN acceptance remain separate from public
release. Remove the restricted transfer artifact and local identity only after
verified private receipt and agreed retention; deletion cannot retract copies
of ciphertext, which is why the identity must never be disclosed.
