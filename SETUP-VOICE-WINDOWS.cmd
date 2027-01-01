@echo off
setlocal DisableDelayedExpansion
set "CSC=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" goto compiler
if not exist "%~dp0tools\voice-setup\Wizard.cs" goto extract
if not exist "%~dp0tools\voice-setup\voice-setup.ps1" goto extract
if not defined TEMP goto fail
set "WORK=%TEMP%\RelayhushVoiceSetup-%RANDOM%-%RANDOM%-%RANDOM%"
if exist "%WORK%" goto fail
md "%WORK%" || goto fail
"%CSC%" /nologo /target:winexe /platform:x64 /codepage:65001 /reference:System.dll /reference:System.Drawing.dll /reference:System.IO.Compression.dll /reference:System.Windows.Forms.dll /out:"%WORK%\RelayhushVoiceSetup.exe" "%~dp0tools\voice-setup\Wizard.cs"
if errorlevel 1 goto compilefail
"%WORK%\RelayhushVoiceSetup.exe" "%~dp0."
set "RESULT=%ERRORLEVEL%"
del /q "%WORK%\RelayhushVoiceSetup.exe"
rd "%WORK%"
exit /b %RESULT%
:compilefail
if exist "%WORK%\RelayhushVoiceSetup.exe" del /q "%WORK%\RelayhushVoiceSetup.exe"
rd "%WORK%"
echo The Windows setup source could not compile. See the messages above.
goto waiterror
:compiler
echo Windows x64 .NET Framework 4.x is required for this graphical wizard.
echo The PowerShell source build is documented in tools\voice-setup\README.md.
goto waiterror
:extract
echo First extract the entire source ZIP and run this file from its root folder.
goto waiterror
:fail
echo A new private temporary setup directory could not be created.
:waiterror
pause
exit /b 1
