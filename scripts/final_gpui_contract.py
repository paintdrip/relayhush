"""Only the actual normal GPUI member journey on the two exact held PEs qualifies."""
import re

INVITE = 'WINDOWS_GPUI_REAL_INVITE_CHAT_AND_SETTINGS_PASS'
UNICODE = 'WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT'
CLOSE = 'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)'
PREVIEW = 'WINDOWS_GPUI_REAL_OWNED_WGC_PIXELS_AND_CLOSE_PASS (local-only before call, no WAN or received remote video claim)'
REFUSAL = 'WINDOWS_GPUI_LEGACY_WINDOW_SCOPE_REFUSED'
PAINT = 'WINDOWS_GPUI_PAINTED_PALETTES_AND_RESTART_PASS'
HELD = 'WINDOWS_GPUI_EXACT_HELD_DESKTOP_SERVER_PASS'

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
    palette=re.fullmatch(PAINT+r' dark_hits=(\d{1,3}) light_hits=(\d{1,3}) restart_hits=(\d{1,3})',one(PAINT) or '')
    if not palette or not all(18<=int(n)<=117 for n in palette.groups()):
        return False
    has_preview=any(s.startswith(PREVIEW.split(' (')[0]) for s in lines)
    has_refusal=any(s.startswith(REFUSAL) for s in lines)
    if build<26100:
        return not has_preview and one(REFUSAL)==f'{REFUSAL} build={build} no pixels, publishing or wider fallback'
    return not has_refusal and one(PREVIEW.split(' (')[0])==PREVIEW
