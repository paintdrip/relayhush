# Historical GPUI UX source fixture (0.2.0)

These are the exact first-party repository Git blobs from
[8bae82bc79ce554d7222f5f1e0f613373ba2f5a3](https://github.com/paintdrip/relayhush/commit/8bae82bc79ce554d7222f5f1e0f613373ba2f5a3),
tree 298e7d366778a62f5d2738ce1714ca0ff0067566. Obtain the files with
`git show 8bae82bc:Cargo.lock`, `git show 8bae82bc:Cargo.toml`, and
`git show 8bae82bc:crates/desktop/Cargo.toml` respectively.

* Cargo.lock SHA-256 `757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db` equals the already pinned `UX_DIRECT_LF` in the historical host-evidence verifier.
* workspace.toml SHA-256 `ad44778057cd5752a46feb67fe6b0a9993d8252ffbce8ef32a8df144e6a57146`.
* desktop.toml SHA-256 `a64c7744e62f5e822097101af7ef249ca84f5f1644ae3c542ea703333c04a303`.

The fixture is a test input, not a build manifest, package inventory approval,
or independent rights decision for 0.2.1. Do not regenerate from the tested
checkout. Production historical host evidence must refuse 0.2.1, even if
only seven first-party package versions changed. See the [ordinary prior
review](../../../docs/2027-01-02-ordinary-direct-edge-review.md).
