# Passive stable version-contract preflight

Before freezing a **new** stable Windows candidate, run from a separate trusted
checkout of this auditor, with the intended repository as input:

```sh
python3 -B scripts/stable_version_contract_audit.py --repo /path/to/relayhush --version 0.2.1
python3 -B -m unittest discover -s scripts -p test_stable_version_contract_audit.py
```

This standalone Python 3.11+ source audit neither invokes scripts from the
inspected repository nor calls Cargo, GitHub, a compiler, MSI or network.
It reads bounded known files; TOML for workspace and first-party package
versions, Python AST for the existing literal guards and package filenames,
a deliberately narrow recognizer for the literal ciphertext YAML upload list,
and known source-form witnesses of dynamic installer/updater version binding.
An unsupported shape requires manual review rather than silently accepting it.
The independently versioned compatibility patch `from_variants` is not a
Relayhush product crate; its upstream-compatible version must not be changed
merely to match the product version.

The JSON output lists each mismatched field with source path, expected and
observed value. Exit 1 means mismatched or unrecognized contract; exit 2 means
an invalid numeric stable version (MSI major/minor ≤255, build ≤65535).
Exit 0 means only **version-consistent, not distribution authorization**.
Every result contains `distribution_authorized: false`. On historical
checkout 6e90a21, requesting 0.2.1 gives 25 mismatches, while requesting 0.2.0
gives zero; the latter does not make the old protected contract reusable.

This is not a full Rust/YAML semantic verifier, source completeness/identity
proof, Cargo dependency graph review, rights review, attestation, package or
distribution tool. It intentionally does not create, rename or authorize any
protected ref, check live credentials, validate recipient identity, sign, build,
or publish. Do not treat this report as evidence of stable MSI eligibility.
The independently reviewed [native review procedure](NATIVE-RIGHTS-REVIEW-PROCEDURE.md)
and [physical release gate](RELEASE-GATE.md) remain mandatory.

References: [Python AST/literal_eval](https://docs.python.org/3/library/ast.html#ast.literal_eval),
[Cargo workspace package inheritance](https://doc.rust-lang.org/cargo/reference/workspaces.html#the-package-table),
[MSI ProductVersion](https://learn.microsoft.com/en-us/windows/win32/msi/productversion),
[SemVer](https://semver.org/), and
[GitHub Actions workflow syntax](https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions).
