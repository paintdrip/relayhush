# Windows Installer 5.0 inert Icon database readback

This standalone diagnostic is not a Relayhush installer, release package, or
native acceptance result. It creates four disposable `.db` files with exactly
`Icon` and `Property` authored tables, using Windows Installer's relational
API only. There are no product identifiers, File/Media/Component tables,
custom actions, execute sequences, cabinet, executable, package lifecycle,
registry actions, or installation API calls. The paths are fresh temporary
folders, automatically disposed; no network, artifact upload, signing or
external tool installation. The existing stable/historical gates are untouched.

The independently pinned P checked-in ICO contains 61,105 bytes (SHA-256
`476be866f97eda4578f5f3259f3e76eaa3e2f9c2bfdd4ffd01fded70fe6b837a`).
The positive row uses the exact bytes and ARP foreign key. Negatives differ
one at a time: same-length one-byte stream swap, wrong ARPPRODUCTICON, or an
additional stream. The damaged byte need not be decodable icon imagery: it
must fail the exact-byte check regardless of length. Actual stream readback
compares every row and digest before asserting acceptance/rejection. The
independent reader reads in 4096-byte chunks; the optional versioned product
inspector reads through its existing bounded `MsiRecordReadStream` helper.

Portable local tests (no Windows API):

```sh
python -B -m unittest discover -s scripts -p test_inert_msi_icon_fixture.py
```

On an ordinary disposable Windows Server 2022/2025 runner, no product build
or special credentials, explicitly run the no-product readback:

```powershell
python -B scripts/inert_msi_icon_fixture.py --actual-windows-inert-db
```

To additionally exercise the independently reviewed `.1` inspector, combine
only this diagnostic source with the reviewed inspector change in an ordinary
fixture checkout, then require both direct helpers (absence is a failure):

```powershell
python -B scripts/inert_msi_icon_fixture.py --actual-windows-inert-db --verify-v021-inspector
```

The integrated mode calls `inspect_member_msi.inspect_icon_only`, compares all
returned values with the independent native reader, and calls the same
`verify_v021_icon` as full `.1` validation. Expect four fixed per-case PASS
markers, `INERT_MSI_ICON_READBACK_ONLY_PASS_NO_PACKAGE_OR_INSTALL`, and in
integrated mode `INERT_MSI_ICON_V021_INSPECTOR_MATCH_PASS`. Run with a five-minute
ordinary job timeout, no cache/artifact upload or any MSI execution. The standalone
fixture does not itself implement/modify the `.1` product validator. Linux
portable tests are not a Windows API result. Even integrated Windows PASS
would certify only Icon readback and this one scoped predicate, not a working
installer, legal review, package rights or any physical/device acceptance.

Official Microsoft references: [Icon table](https://learn.microsoft.com/en-us/windows/win32/msi/icon-table),
[ARPPRODUCTICON foreign key](https://learn.microsoft.com/en-us/windows/win32/msi/arpproducticon),
[SQL grammar](https://learn.microsoft.com/en-us/windows/win32/msi/sql-syntax),
[parameterized binary insert](https://learn.microsoft.com/en-us/windows/win32/msi/adding-binary-data-to-a-table-using-sql),
[MsiOpenDatabaseW](https://learn.microsoft.com/en-us/windows/win32/api/msiquery/nf-msiquery-msiopendatabasew),
[MsiRecordSetStreamW](https://learn.microsoft.com/en-us/windows/win32/api/msiquery/nf-msiquery-msirecordsetstreamw),
[MsiRecordReadStream](https://learn.microsoft.com/en-us/windows/win32/api/msiquery/nf-msiquery-msirecordreadstream),
[MsiDatabaseCommit](https://learn.microsoft.com/en-us/windows/win32/api/msiquery/nf-msiquery-msidatabasecommit).

## Ordinary maintainers' Windows check

The [normal icon-readback workflow](../.github/workflows/inert-msi-icon.yml) uses a five-minute Windows Server 2022 job only for same-repository PRs or main changes touching the inspector, icon, WiX source or fixture. It requires the six ordered output markers from the real API and integrated reader. A failure reports only its fixed test case/phase and the returned numeric Windows Installer API error, not paths or stream contents. This job does not approve any native package, produce a distributable, run an installation, or access the production server. The separate [future .1 installer relationships](V021-INSTALLER-PREFLIGHT.md) are non-authorizing until independently verified.
