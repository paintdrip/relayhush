"""Read exact bounded typed panic receipts; never emit payloads, names or paths."""
import re

SITES = frozenset('GPUI_CALL GPUI_NATIVE_MEDIA GPUI_MIC_PANEL GPUI_SURFACE GPUI_SHELL GPUI_INPUT GPUI_MICROPHONE DESKTOP_VOICE DESKTOP_PEER DESKTOP_MAIN DESKTOP_DIAGNOSTICS DESKTOP_AVATAR MEDIA_SFU MEDIA_PEER MEDIA PLATFORM GPUI_DIV GPUI_WINDOW GPUI_APP GPUI_ACCESSIBILITY GPUI_LIBRARY GPUI_PLATFORM_LINUX GPUI_PLATFORM RUSTLS LIVEKIT LIVEKIT_API LIVEKIT_PROTOCOL WEBRTC_SYS WEBRTC ACCESSKIT TOKIO CPAL UNKNOWN'.split())
PHASES = frozenset('STARTUP CALL_REQUESTED PEER_START JOINING ACCESS WORKER AUDIO SIGNALING DEVICES CONNECTED RECONNECTING CLOSED'.split())
RECEIPT = re.compile(rb'RELAYHUSH_PRIVATE_PANIC site=([A-Z_]{1,32}) line=(0|[1-9][0-9]{0,5}) phase=([A-Z_]{1,32})\r?')
MAX_LINE = 512


class PanicReceiptReader:
    def __init__(self):
        self.tail = b''
        self.overlong = False
        self.code = 'UNCLASSIFIED'
        self.typed = False

    def _line(self, line):
        if self.typed:
            return
        match = RECEIPT.fullmatch(line)
        if match:
            site, number, phase = (part.decode('ascii') for part in match.groups())
            if site in SITES and phase in PHASES and (site != 'UNKNOWN' or number == '0'):
                self.code = f'{site}_LINE_{number}_PHASE_{phase}'
                self.typed = True
            return
        if b'Duplicate a11y node id' in line:
            self.code = 'DUPLICATE_ACCESSIBILITY_ID'
        elif self.code == 'UNCLASSIFIED' and (b'fatal runtime error' in line or (b'thread ' in line and b'panicked' in line)):
            self.code = 'NATIVE_PANIC'

    def feed(self, data):
        lines = data.split(b'\n')
        for index, chunk in enumerate(lines):
            complete = index != len(lines)-1
            if self.overlong or len(self.tail)+len(chunk)>MAX_LINE:
                self.tail = b''
                self.overlong = not complete
                continue
            self.tail += chunk
            if complete:
                self._line(self.tail)
                self.tail = b''

    def finish(self):
        if not self.overlong and self.tail:
            self._line(self.tail)
        self.tail = b''
        self.overlong = False
