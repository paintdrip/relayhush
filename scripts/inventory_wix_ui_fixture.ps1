# No native executable: inspect actual embedded WiX UI resources in a harmless local MSI.
$ErrorActionPreference='Stop'
if($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:GITHUB_REPOSITORY -ne 'paintdrip/relayhush'){throw 'hosted fixture only'}
$project=Split-Path -Parent $PSScriptRoot;$root=Join-Path $env:RUNNER_TEMP 'member UI stream fixture'
if(Test-Path -LiteralPath $root){throw 'fixture already exists'};New-Item -ItemType Directory -Path $root|Out-Null
try{
 $payload=Join-Path $root 'input';New-Item -ItemType Directory -Path $payload|Out-Null
 $src=Join-Path $root 'fixture.cs';'class Program { public static void Main() {} }'|Set-Content -LiteralPath $src
 $exe=Join-Path $payload 'relayhush-lifecycle.exe'; & "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 "/out:$exe" $src
 if($LASTEXITCODE){throw 'fixture compiler failed'}
 Copy-Item -LiteralPath (Join-Path $project 'LICENSE') -Destination (Join-Path $payload 'LICENSE.txt')
 $records=@{};foreach($f in Get-ChildItem -LiteralPath $payload -File){$records[$f.Name]=@{sha256=(Get-FileHash -LiteralPath $f.FullName).Hash.ToLowerInvariant();size=$f.Length}}
 $inv=Join-Path $root 'inventory.json';$records|ConvertTo-Json -Depth 3|Set-Content -LiteralPath $inv -Encoding utf8
 $wxs=Join-Path $root 'fixture.wxs';$msi=Join-Path $root 'fixture.msi'
 python (Join-Path $project 'tools/windows-installer/package.py') --mode fixture --payload $payload --inventory $inv --version '0.2.0' --output $wxs
 if($LASTEXITCODE){throw 'fixture generator failed'}
 & (Join-Path $project 'tools/windows-installer/build-msi.ps1') -Source $wxs -Output $msi
 python -c "import sys,json;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import inspect_member_msi as i;d=i.inspect(Path(sys.argv[2]));print('WIX_UI_FIXTURE_READONLY '+json.dumps(d,sort_keys=True));assert d['summary']['word_count'] & 10 == 10;assert d['binary_streams']=={};assert d['actions']==[['LaunchClient','210','clientexe','']];assert d['scheduled_custom_actions']==[];assert d['launch_controls']==[['MemberFinish','Finish','DoAction','LaunchClient','MEMBER_LAUNCH = 1 AND NOT Installed']]" "$PSScriptRoot" "$msi"
 if($LASTEXITCODE){throw 'actual read-only MSI API fixture failed'}
}finally{Remove-Item -LiteralPath $root -Recurse -Force}
