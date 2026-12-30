# Windows voice setup wizard implementation plan

**Goal:** double-click one auditable launcher in the unpacked source ZIP, see prerequisites and local build/verification, and start only the version built on this machine. This is not a precompiled voice distribution.

**Choice:** a small first-party Windows Forms front end, compiled locally with the Windows .NET Framework C# compiler, wrapping the existing verified PowerShell 7 source helper. No bundled EXE, installer package, third-party GUI library, stock SDK, elevation or PowerShell policy override. It can show prerequisite links even when Rust or PowerShell 7 is absent. The alternative command-line Check/Build/Verify remains supported.
1. Test source-archive allowlist for the exact two new human-readable files; absence of general CMD/CS allowance. Test launcher and explicit consent boundary.
2. Provide one root SETUP-VOICE-WINDOWS.cmd, source-only Wizard.cs, nonblocking Check, opt-in 114 MB official SDK plus pinned Cargo deps, Verify, local output/start, bounded in-memory user-visible log; decline before network and do not auto-launch.
3. Exercise the exact unpacked archive, actual root CMD and visual native Windows form; launch real check, verify disabled without opt-in, press the visible checkbox and actual build, observe native self-check/authorization Verify, verified path, preservation of unrelated temp data. Never click desktop-launch or activate personal devices in the lab.
4. Update First Call, README, AGENTS, release report once verified. Include operator/private server requirements and measured build duration/limits.

Sources: [Windows Forms](https://learn.microsoft.com/en-us/dotnet/desktop/winforms/overview/), [C# compilation](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-options/), [PowerShell installs](https://learn.microsoft.com/en-us/powershell/scripting/install/installing-powershell-on-windows), [MSVC prerequisites](https://learn.microsoft.com/en-us/cpp/build/vscpp-step-0-installation).
