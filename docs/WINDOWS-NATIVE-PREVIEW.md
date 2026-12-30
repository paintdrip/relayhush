# Relayhush 0.2.0 — Windows native client

This guide is packaged with independently reviewed Windows x64 native
artifacts. Its presence in the source tree is not evidence that a package
has been approved, signed or released. Use only a verified official package;
do not run a file with a missing or mismatched published SHA-256.

## Windows binary terms

<!-- binary-terms:start -->
Windows binary terms 2026-12-30/1

Relayhush source is MIT licensed; third-party open-source rights and notices remain unchanged. These additional terms apply only to proprietary Microsoft runtime code linked into the distributed Windows executable. Use that code only as integrated into Relayhush on Windows. Do not separate, modify, reverse engineer or redistribute that Microsoft code on its own, remove its rights notices, use it unlawfully or imply Microsoft endorsement. Mandatory statutory rights and applicable open-source license permissions take precedence.

Microsoft supplies its code without warranty and, to the extent allowed by law, is not liable for loss arising from its use. A distributor of the complete binary must preserve the notices and these protective terms, obtain recipients' agreement and comply with the applicable Microsoft distribution conditions. Relayhush is not endorsed by Microsoft.
<!-- binary-terms:end -->

These terms do not limit inspection, modification, building or distribution
of Relayhush's own MIT source or independently licensed open-source
components. They do not purport to license a standalone SDK, compiler or DLL.
Distributor-specific duties under the original Microsoft terms, including
applicable indemnification, are for distributors, not ordinary consumers.
Nothing overrides non-waivable protections under applicable law.

Official sources: [Visual Studio 2022 licensing terms](https://visualstudio.microsoft.com/license-terms/vs2022-ga-proenterprise/),
[Windows SDK terms](https://github.com/microsoft/win32metadata/blob/main/licenses/sdk_license.txt),
[Windows SDK REDIST list](https://learn.microsoft.com/en-us/legal/windows-sdk/redist),
[Visual Studio REDIST list](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution).
The final receipt and original applicable notices are specific to the actual
linked package. Do not treat these links or this guide alone as rights approval.

## Установка / Setup

- Обычный вариант: запустите проверенный MSI, прочитайте условия для
  стороннего Windows-кода и выберите Agree & Install. Установка только для
  текущего пользователя, без сервера, Rust или командной строки.
- Portable ZIP: распакуйте всю папку, включая LICENSE и third-party, после
  проверки хеша. Запустите relayhush-desktop.exe и примите условия
  стороннего бинарного кода один раз. Отказ закрывает программу. Согласие
  хранится только локально, без отправки данных. Условия MIT на исходники
  Relayhush и лицензии открытых зависимостей не меняются.
- For an unattended administrator installation, read and accept the same
  Windows binary terms first, then explicitly pass MEMBER_BINARY_TERMS=1
  to the MSI. Do not use this flag to consent on someone else's behalf.
- Keep the entire package, original LICENSE, third-party notices and
  BUILD-INFO.json. Uninstall via Windows Settings. The portable copy can
  be removed as an ordinary folder; local preferences remain separate.
- A per-user MSI may be refused by organizational policy. Do not disable
  Windows security or MSI policies; use the approved portable file if permitted.
- If Windows reports a missing Microsoft runtime, use the [official Microsoft
  redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170),
  not an unrelated DLL website. Do not bypass SmartScreen or antivirus.

## Private calls and screen sharing

Use a private Relayhush invitation from the server administrator. Ordinary
members do not configure LiveKit, TURN or server credentials. Use headphones:
noise suppression is enabled, acoustic echo cancellation and automatic
microphone gain are disabled; adjust input in Windows. Current software
screen sharing is VP8 up to 720p30, with explicit window/process-audio
selection and independent local voice and stream mix. Protected selected
window capture requires Windows 11 24H2 or newer and fails closed on older
builds. Calls, microphone and sharing require explicit consent. The
administrator must enforce the private signaling topology; media is not
end-to-end encrypted. Do not publish an open LiveKit endpoint.

Current release evidence and any remaining acceptance limitations belong to
the [Relayhush repository](https://github.com/paintdrip/relayhush).
