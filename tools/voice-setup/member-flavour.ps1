# Pure source-helper contract. This file must never launch a process or access a device.
function Get-VoiceSourceFeatures([bool]$LegacyDx12) {
    if ($LegacyDx12) { return 'relayhush-desktop/voice,relayhush-desktop/windows-native-renderer' }
    return 'relayhush-desktop/gpui-shell,relayhush-desktop/voice-vp8-only'
}
function Test-VoiceSourceSelfCheck([string]$Report, [bool]$LegacyDx12) {
    if ([string]::IsNullOrWhiteSpace($Report) -or $Report.Length -gt 8192) { return $false }
    $lines = @($Report.Trim() -split '\r?\n')
    # A self-report is not a signature. Reject an unknown, contradictory, text-only or
    # diagnostic flavour in the normal developer entry; keep the two builds separate.
    $voice = @($lines | Where-Object { $_ -clike '*native voice compiled:*' })
    if ($voice.Count -ne 1 -or $voice[0] -cnotmatch '^Relayhush [^ |]+ \| native voice compiled: true \| OS: windows \| no devices accessed$') { return $false }
    if (@($lines | Where-Object { $_ -clike '*DISPOSABLE*' }).Count) { return $false }
    $gui = if ($LegacyDx12) { 'false' } else { 'true' }
    $dx = if ($LegacyDx12) { 'true' } else { 'false' }
    $fields = [ordered]@{'GPUI workbench compiled'=$gui; 'Windows GPUI D3D11 renderer selected'=$gui; 'Windows native DX12 renderer compiled'=$dx}
    foreach ($key in $fields.Keys) {
        $items = @($lines | Where-Object { $_.StartsWith($key + ':', [StringComparison]::Ordinal) })
        if ($items.Count -ne 1 -or $items[0] -cne ($key + ': ' + $fields[$key])) { return $false }
    }
    if (!$LegacyDx12) {
        $profile = @($lines | Where-Object { $_ -clike 'Personal portable profile:*' })
        if ($profile.Count -ne 1 -or $profile[0] -cne 'Personal portable profile: true') { return $false }
        $policy = 'Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK.'
        if (@($lines | Where-Object { $_ -ceq $policy }).Count -ne 1) { return $false }
    }
    return $true
}
