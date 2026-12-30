# Compare the existing host predicate with the JSON numeric domain, without media, networking or files of evidence.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ((git rev-parse HEAD:scripts/run_windows_contained_transport.ps1).Trim() -cne '4732ec8cebbc890c712b9c45ef015d3875e409e2') { throw 'Reference verifier changed' }
function Accepted([object]$Value, [bool]$IncludeDecimal) {
    $number = $Value -is [int] -or $Value -is [long] -or $Value -is [double] -or ($IncludeDecimal -and $Value -is [decimal])
    if (!$number) { return $false }
    return (![double]::IsNaN([double]$Value) -and ![double]::IsInfinity([double]$Value) -and $Value -gt 40 -and $Value -le 65536)
}
$cases = @(
    @{label='integer'; json='4000'; ok=$true}, @{label='fraction'; json='4000.125'; ok=$true},
    @{label='exponent'; json='4.000125e3'; ok=$true}, @{label='at_upper'; json='65536'; ok=$true},
    @{label='lower'; json='40.0'; ok=$false}, @{label='above'; json='65536.0001'; ok=$false},
    @{label='negative'; json='-5'; ok=$false}, @{label='quoted'; json='"4000.125"'; ok=$false},
    @{label='boolean'; json='true'; ok=$false}, @{label='null'; json='null'; ok=$false})
foreach ($c in $cases) {
    $value = ('{"decoded_audio_amplitude":'+$c.json+'}' | ConvertFrom-Json).decoded_audio_amplitude
    $kind = if ($null -eq $value) {'null'} elseif ($value -is [decimal]) {'decimal'} elseif ($value -is [double]) {'double'} elseif ($value -is [int] -or $value -is [long]) {'integer'} elseif ($value -is [string]) {'string'} elseif ($value -is [bool]) {'boolean'} else {'other'}
    $old = Accepted $value $false; $strict = Accepted $value $true
    if ($strict -ne $c.ok -or ($old -and !$strict)) { throw 'Unexpected numeric contract' }
    Write-Output ("JSON_AUDIO_NUMBER case={0} kind={1} stock={2} typed={3}" -f $c.label,$kind,$old,$strict)
}
foreach($n in @([double]::NaN, [double]::PositiveInfinity, [double]::NegativeInfinity)) {
    if (Accepted $n $true) { throw 'Accepted nonfinite value' }
}
Write-Output ("WINDOWS_JSON_NUMBER_CONTROL_PASS major={0}" -f $PSVersionTable.PSVersion.Major)
