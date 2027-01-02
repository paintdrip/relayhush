# Optional remembered Windows sign-in

**Desktop behavior.** On Windows, **Remember this login** is selected by default on a new sign-in form when the OS credential vault is available. You can uncheck it before creating/signing into an account. On a subsequent launch, choose **Continue** under the displayed saved server; no token entry or Internet lookup on startup. A different invitation or host cannot receive a saved token. **Forget saved login** removes the entry; **Sign out** forgets the current saved server. One remembered server at a time; ordinary app close keeps a remembered account. The opt-out does not erase a separate previously remembered login; use Forget to clear that credential. The form warns before attempting to remember a different origin, which cannot replace the old record automatically. On other platforms use manual sign-in; there is no fallback plaintext store. The independent [real Windows Credential Manager round trip](https://github.com/paintdrip/relayhush/actions/runs/52266302651) created, replaced, checked origin isolation, and deleted only synthetic application entries. This is not a GUI across-restarts acceptance claim.

The platform backend is intentionally separate from UI policy. It never saves,
loads or deletes by itself. A future/current explicit "Remember sign-in on this
computer" UI must request remember only after successfully authenticating the
user, and offer an explicit forget/sign-out action. Keep the checkbox off by
default. Do not retain tokens in ordinary settings/JSON/logs, clipboard, URLs,
or diagnostics. Only a deliberate user action may use the remembered token for
a matching server origin; a failed/expired token must not silently retry or
overwrite another origin's record. The backend is blocking OS I/O and belongs on
a dedicated worker, not the UI/media thread.

`CredentialOrigin::parse(endpoint.url(""))` independently validates HTTPS or HTTP
loopback origins and hashes the canonical origin (scheme, normalized host, port)
into a versioned per-origin target. `RememberedToken::new(&token)` accepts
only this server's 43-character URL-safe bearer format; it implements no Debug,
Display or Clone, exposes bytes only through an explicit borrowed `expose()`,
and zeroizes its own memory on drop. Other caller copies are still their
responsibility.

`remember(&origin,&token)`, `recall(&origin)`, `forget(&origin)` use Windows
Credential Manager's generic credential for the current Windows user with
`CRED_PERSIST_LOCAL_MACHINE` (same user/computer, no enterprise roaming).
Missing recall returns None; forget is idempotent. Non-Windows reports
Unsupported and never writes an alternative plaintext file. Credential Manager
protects-at-rest according to Windows account security; it is not protection
against malware running as the same Windows user.

The isolated Windows CI test creates only a unique reserved .invalid origin
with synthetic 43-byte tokens; it refuses to overwrite an existing target,
checks creation, replacement, separation and deletion and performs cleanup.
It never enumerates credentials, contacts an external server, or touches user
records. Local tests check canonical origin separation, malformed token
rejection and unsupported platform behavior. CI also checks that no synthetic
token appears in diagnostics and revalidates the exact reviewed notice graph.

Primary Microsoft references:
[CredWriteW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew),
[CredReadW and CredFree](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw),
[CredDeleteW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-creddeletew),
[CREDENTIALW persistence](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw).
