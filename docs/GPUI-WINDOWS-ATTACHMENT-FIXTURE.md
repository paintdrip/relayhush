# Windows GPUI clipboard attachment fixture

The ordinary `GPUI member workbench` Windows job invokes its actual built
client and server with `smoke_gpui_windows.ps1 -VerifyChatAttachments` in an
explicit STA PowerShell process. It requires the existing GitHub Actions-only
fresh profile, owned loopback server and exact PID/HWND/UIA checks. It does not
use a real member account or access another user's clipboard. The existing
one-use invitation and replay-refusal exercise runs first, unchanged.

The fixture checks the visible attachment button in the real composer row,
confirms the compact message action, and refuses the retired PNG-picker,
image-paste button and reaction actions. A clipboard image is a generated
16×12 static bitmap written by `System.Windows.Forms.Clipboard.SetImage` only
while the owned composer is keyboard-focused. There is no clipboard image
readback, file attachment, screenshot or exported pixel data. The real image
preview is identified by its accessible image role and painted bounds; the
existing PID/foreground/point guard samples only its two invented colors and
returns pass/fail without logging the samples.

The synthetic owner account observes the room independently through the actual
local server API. Message IDs must be unchanged throughout preview and after
Cancel. A plain Unicode-capable text clipboard is pasted once, copied back from
the actual composer and compared privately; another server snapshot immediately
before Enter must still be unchanged. Only the explicit Enter may create one
text message, with exact text and no image. A second generated image produces
another local preview; the single explicit Send image click must create exactly
one PNG metadata row of the expected dimensions (and no text). The server
history must remain unchanged after that receipt, and preview controls vanish.
The bitmap and synthetic clipboard are disposed at fixture cleanup. Success
messages contain only fixed labels, not clipboard data, tokens, links or pixels.

The Python contract tests are a hosted preflight, not a substitute for the
Windows UI run. Physical clipboard/device behavior, independent machine or WAN
acceptance, and package/source rights are outside this fixture. A failed
precondition or missing control is a failure, never an old-interface pass.

References: [WinForms Clipboard.SetImage and STA](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.clipboard.setimage?view=windowsdesktop-10.0),
[UI Automation FocusedElement](https://learn.microsoft.com/en-us/dotnet/api/system.windows.automation.automationelement.focusedelement?view=windowsdesktop-10.0).
