"""Only the actual normal GPUI member journey on the two exact held PEs qualifies."""
import re

INVITE = 'WINDOWS_GPUI_REAL_INVITE_CHAT_AND_SETTINGS_PASS'
UNICODE = 'WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT'
CLOSE = 'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)'
PREVIEW = 'WINDOWS_GPUI_REAL_OWNED_WGC_PIXELS_AND_CLOSE_PASS (local-only before call, no WAN or received remote video claim)'
REFUSAL = 'WINDOWS_GPUI_LEGACY_WINDOW_SCOPE_REFUSED'
PAINT = 'WINDOWS_GPUI_PAINTED_PALETTES_AND_RESTART_PASS'
HELD = 'WINDOWS_GPUI_EXACT_HELD_DESKTOP_SERVER_PASS'

ACTIONS = (
    'WINDOWS_GPUI_MARKERLESS_UPDATE_NO_OFFER_OR_HELPER_RU_EN',
    'WINDOWS_GPUI_REAL_SHORTCUT_EDITOR_CHANGED_BOTH_CONFLICT_CANCEL_CLEAR_IN_OWNED_WINDOW',
    'WINDOWS_GPUI_SHORTCUTS_PERSISTED_AFTER_RESTART no_call_or_global_in_game_claim',
    'WINDOWS_GPUI_PERSISTED_DISABLED_CUES_REENABLED_BY_REAL_SETTINGS no_physical_audio_claim',
    'WINDOWS_GPUI_REAL_STABLE_PORTABLE_AND_MSI_CHANNELS explicit_check_not_pressed no_offer_download_or_install_test',
    'WINDOWS_GPUI_REAL_PORTABLE_BOUND_TERMS_DECLINE_ACCEPT_RESTART no_network_or_real_user',
)

def markers(text, desktop, server, build):
    if (not all(isinstance(s,str) and re.fullmatch(r'[0-9a-f]{64}',s) for s in (desktop,server))
            or desktop==server or type(build) is not int or build<17763):
        return False
    lines=text.splitlines()
    def one(prefix):
        matches=[s for s in lines if s.startswith(prefix)]
        return matches[0] if len(matches)==1 else None
    if (one(INVITE)!=INVITE or one(UNICODE)!=UNICODE or one(CLOSE.split(' (')[0])!=CLOSE
            or one(HELD)!=f'{HELD} desktop={desktop} server={server}'):
        return False
    if any(one(row.split(' ',1)[0])!=row for row in ACTIONS):
        return False
    if lines.index(ACTIONS[1])>=lines.index(ACTIONS[2]):
        return False
    palette=re.fullmatch(PAINT+r' dark_hits=(\d{1,3}) light_hits=(\d{1,3}) restart_hits=(\d{1,3})',one(PAINT) or '')
    if not palette or not all(18<=int(n)<=117 for n in palette.groups()):
        return False
    has_preview=any(s.startswith(PREVIEW.split(' (')[0]) for s in lines)
    has_refusal=any(s.startswith(REFUSAL) for s in lines)
    if build<26100:
        return not has_preview and one(REFUSAL)==f'{REFUSAL} build={build} no pixels, publishing or wider fallback'
    return not has_refusal and one(PREVIEW.split(' (')[0])==PREVIEW

def checked_pair_location(desktop,server):
    if desktop.parent==server.parent:return True # Ordinary diagnostic Cargo target.
    # The private release builder independently compiles the service, with a second
    # Cargo target. Only that exact sibling layout is admissible, not any other folder.
    if len(desktop.parents)<4:return False
    root=desktop.parents[3];target='x86_64-pc-windows-msvc'
    return (desktop.parent==root/'cargo-target'/target/'release' and
            server.parent==root/'server-cargo-target'/target/'release')

def held_report(log,desktop,server,desktop_sha,server_sha,build):
    """The compiler/OS separately establish PE identity; verify the exact same bytes after UI."""
    import hashlib
    try:
        if (desktop.name!='relayhush-desktop.exe' or server.name!='relayhush-server.exe' or
            not checked_pair_location(desktop,server) or log in (desktop,server) or
            any(not p.is_file() or p.is_symlink() or p.resolve()!=p for p in (log,desktop,server)) or
            not 0<log.stat().st_size<=1024*1024):return False
        for file,expected in [(desktop,desktop_sha),(server,server_sha)]:
            if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected) or not 0<file.stat().st_size<=512*1024*1024:return False
            with file.open('rb') as raw:
                if hashlib.file_digest(raw,'sha256').hexdigest()!=expected:return False
        return markers(log.read_text(encoding='utf-8-sig'),desktop_sha,server_sha,build)
    except (OSError,ValueError,TypeError):
        return False

if __name__=='__main__':
    import argparse,sys
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('log','desktop','server'):p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--desktop-sha',required=True);p.add_argument('--server-sha',required=True);opt=p.parse_args()
    if sys.platform!='win32' or not held_report(opt.log.absolute(),opt.desktop.absolute(),opt.server.absolute(),opt.desktop_sha,opt.server_sha,sys.getwindowsversion().build):
        raise SystemExit('FAIL_GPUI_CURRENT_HELD_NATIVE_USER_ROUTE')
    print('GPUI_CURRENT_HELD_NATIVE_USER_ROUTE verified_rebound_hotkeys_and_both_update_families on_the_same_bytes no_online_update_or_hardware_claim')
