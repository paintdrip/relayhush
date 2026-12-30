$ErrorActionPreference = 'Stop'
# Same official VS installation selection and default VC tools path as the
# protected candidate. Run only on fresh GitHub-hosted Windows, no SDK build.
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    $env:GITHUB_REPOSITORY -ne 'paintdrip/relayhush' -or $env:GITHUB_RUN_ATTEMPT -ne '1' -or
    $env:GITHUB_REF -ne 'refs/heads/gpui-device-processing-lab-20261229') { throw 'Fixture scope denied' }
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$vs = & $vswhere -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if ($LASTEXITCODE -ne 0 -or ![IO.Directory]::Exists($vs)) { throw 'Missing selected VS' }
$version = (Get-Content (Join-Path $vs 'VC/Auxiliary/Build/Microsoft.VCToolsVersion.default.txt') -Raw).Trim()
if ($version -notmatch '^14\.\d+\.\d+$') { throw 'Unexpected VC version' }
$tools=Join-Path $vs "VC/Tools/MSVC/$version/bin/Hostx64/x64"
$link=Join-Path $tools 'link.exe'
$cl=Join-Path $tools 'cl.exe'
foreach($f in @($link,$cl)){if(!(Test-Path -LiteralPath $f -PathType Leaf)){throw 'Missing exact default tool'}}
$root=Join-Path $env:RUNNER_TEMP ("rh-link-probe-"+$env:GITHUB_RUN_ID)
if(Test-Path -LiteralPath $root){throw 'Fresh fixture root required'}
New-Item -ItemType Directory -Path $root|Out-Null
try {
    $PSNativeCommandUseErrorActionPreference=$false
    $help = & $link '/?' 2>&1
    $helpExit=$LASTEXITCODE
    $helpOption= [bool](($help | Out-String) -match '/LINKREPROFULLPATHRSP')
    # No CRT, no SDK include, no execution or distribution. Two own source
    # files guarantee the response file has two actually consumed objects.
    $a=Join-Path $root 'entry.c';$b=Join-Path $root 'other.c'
    Set-Content -LiteralPath $a -Encoding ascii -Value 'extern int fixture_other(void); int fixture_entry(void) { return fixture_other(); }'
    Set-Content -LiteralPath $b -Encoding ascii -Value 'int fixture_other(void) { return 7; }'
    $oa=Join-Path $root 'entry.obj';$ob=Join-Path $root 'other.obj'
    foreach($pair in @(@($a,$oa),@($b,$ob))){
        & $cl '/nologo' '/c' '/TC' '/GS-' '/Zl' ("/Fo"+$pair[1]) $pair[0] *> $null
        if($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $pair[1] -PathType Leaf)){throw 'Fixture COFF compile failed'}
    }
    $pe=Join-Path $root 'fixture.exe';$rsp=Join-Path $root 'actual.rsp'
    if($rsp.Length -gt 240){throw 'Fixture path too long'}
    & $link '/NOLOGO' '/NODEFAULTLIB' '/ENTRY:fixture_entry' '/SUBSYSTEM:CONSOLE' '/MACHINE:X64' ("/OUT:"+$pe) ("/LINKREPROFULLPATHRSP:"+$rsp) $oa $ob *> $null
    if($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $pe -PathType Leaf) -or !(Test-Path -LiteralPath $rsp -PathType Leaf)){throw 'Actual MSVC link input report failed'}
    $paths=@(Get-Content -LiteralPath $rsp | ForEach-Object {$_.Trim().Trim('"')} | Where-Object {$_})
    if($paths.Count -ne 2){throw 'Unexpected link input file count'}
    $seen=@{}
    foreach($path in $paths){
        if(![IO.Path]::IsPathFullyQualified($path)){throw 'Relative link input'}
        $full=[IO.Path]::GetFullPath($path)
        if(($full -ne $oa -and $full -ne $ob) -or $seen.ContainsKey($full)){throw 'Changed or duplicate linked object'}
        $seen[$full]=$true
    }
    [byte[]]$bytes=[IO.File]::ReadAllBytes($pe)
    $offset=[BitConverter]::ToInt32($bytes,0x3c)
    if($bytes[0] -ne 77 -or $bytes[1] -ne 90 -or $offset -lt 64 -or [BitConverter]::ToUInt32($bytes,$offset) -ne 0x4550 -or [BitConverter]::ToUInt16($bytes,$offset+4) -ne 0x8664){throw 'Wrong actual fixture PE'}
    Write-Output ("MSVC_LINK_INPUT_FIXTURE_PASS help_exit="+$helpExit+" help_option="+$helpOption.ToString().ToLowerInvariant()+" default_vc="+$version+" linked_objects="+$paths.Count+" no_sdk_or_export")
} finally {Remove-Item -LiteralPath $root -Recurse -Force}
