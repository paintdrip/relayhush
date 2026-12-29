import unittest
from final_gpui_contract import markers

class HeldGpui(unittest.TestCase):
    app='a'*64
    server='b'*64
    def report(self,build=20348):
        rows=[
            'WINDOWS_GPUI_REAL_INVITE_CHAT_AND_SETTINGS_PASS',
            'WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT',
            'WINDOWS_GPUI_PAINTED_PALETTES_AND_RESTART_PASS dark_hits=77 light_hits=75 restart_hits=74',
            'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)',
            'WINDOWS_GPUI_EXACT_HELD_DESKTOP_SERVER_PASS desktop='+self.app+' server='+self.server]
        if build<26100: rows.append(f'WINDOWS_GPUI_LEGACY_WINDOW_SCOPE_REFUSED build={build} no pixels, publishing or wider fallback')
        else: rows.append('WINDOWS_GPUI_REAL_OWNED_WGC_PIXELS_AND_CLOSE_PASS (local-only before call, no WAN or received remote video claim)')
        return '\n'.join(rows)+'\n'
    def test_requires_platform_appropriate_privacy_evidence(self):
        for build in (20348,26100):
            self.assertTrue(markers(self.report(build),self.app,self.server,build))
        self.assertFalse(markers(self.report(20348),self.app,self.server,26100))
        self.assertFalse(markers(self.report(26100),self.app,self.server,20348))
    def test_defeats_stale_renderer_partial_chain_wrong_hash_duplicates_and_placeholders(self):
        s=self.report(); lines=s.splitlines()
        for bad in [s.replace(self.server,'c'*64),s.replace(self.app,'c'*64),s.replace('dark_hits=77','dark_hits=1'),
                    s.replace('restart_hits=74','restart_hits=800'),s.replace('REFUSED build=20348','REFUSED build=17763'),
                    s.replace(lines[0],'expected '+lines[0]),s+lines[-1],s+'WINDOWS_GPUI_REAL_OWNED_WGC_PIXELS_AND_CLOSE_PASS (local-only before call, no WAN or received remote video claim)\n','RELAYHUSH_RENDERER_DX12 Cpu\n',*['\n'.join(lines[:i]+lines[i+1:]) for i in range(len(lines))]]:
            self.assertFalse(markers(bad,self.app,self.server,20348),bad)

    def test_requires_exactly_one_authenticated_unicode_plain_clipboard_journey(self):
        positive=self.report()
        marker='WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT'
        if marker not in positive:positive+=marker+'\n'
        self.assertTrue(markers(positive,self.app,self.server,20348))
        for bad in (positive.replace(marker+'\n',''),positive+marker+'\n',positive.replace(marker,marker+'_UNVERIFIED')):
            self.assertFalse(markers(bad,self.app,self.server,20348))
