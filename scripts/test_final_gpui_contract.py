import unittest
from final_gpui_contract import markers

class HeldGpui(unittest.TestCase):
    app='a'*64
    server='b'*64
    def report(self,build=20348):
        rows=[
            'WINDOWS_GPUI_REAL_INVITE_CHAT_AND_SETTINGS_PASS',
            'WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT',
            'WINDOWS_GPUI_MARKERLESS_UPDATE_NO_OFFER_OR_HELPER_RU_EN',
            'WINDOWS_GPUI_REAL_SHORTCUT_EDITOR_CHANGED_BOTH_CONFLICT_CANCEL_CLEAR_IN_OWNED_WINDOW',
            'WINDOWS_GPUI_SHORTCUTS_PERSISTED_AFTER_RESTART no_call_or_global_in_game_claim',
            'WINDOWS_GPUI_PERSISTED_DISABLED_CUES_REENABLED_BY_REAL_SETTINGS no_physical_audio_claim',
            'WINDOWS_GPUI_REAL_STABLE_PORTABLE_AND_MSI_CHANNELS explicit_check_not_pressed no_offer_download_or_install_test',
            'WINDOWS_GPUI_REAL_PORTABLE_BOUND_TERMS_DECLINE_ACCEPT_RESTART no_network_or_real_user',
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

    def test_requires_verified_ordinary_update_families_and_actual_shortcut_controls_in_that_same_run(self):
        full=self.report()
        for row in [
            'WINDOWS_GPUI_MARKERLESS_UPDATE_NO_OFFER_OR_HELPER_RU_EN',
            'WINDOWS_GPUI_REAL_SHORTCUT_EDITOR_CHANGED_BOTH_CONFLICT_CANCEL_CLEAR_IN_OWNED_WINDOW',
            'WINDOWS_GPUI_SHORTCUTS_PERSISTED_AFTER_RESTART no_call_or_global_in_game_claim',
            'WINDOWS_GPUI_PERSISTED_DISABLED_CUES_REENABLED_BY_REAL_SETTINGS no_physical_audio_claim',
            'WINDOWS_GPUI_REAL_STABLE_PORTABLE_AND_MSI_CHANNELS explicit_check_not_pressed no_offer_download_or_install_test']:
            with self.subTest(row):
                for data in [full.replace(row+'\n',''),full+row+'\n', full.replace(row,row+' _UNKNOWN')]:
                    self.assertFalse(markers(data,self.app,self.server,20348))
    def test_rejects_wrong_windows_user_receipts_and_unrelated_paths(self):
        import final_gpui_contract as checked
        from pathlib import Path
        import hashlib,tempfile
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();app=root/'relayhush-desktop.exe';server=root/'relayhush-server.exe';report=root/'ordinary-native-ui.log'
            app.write_bytes(b'first inert nonexecutable bytes');server.write_bytes(b'second inert nonexecutable bytes')
            ad,sd=[hashlib.sha256(f.read_bytes()).hexdigest() for f in (app,server)]
            report.write_text(self.report().replace(self.app,ad).replace(self.server,sd))
            self.assertTrue(checked.held_report(report,app,server,ad,sd,20348))
            for paths,expected in [((report,server,app),(sd,ad)),((report,app,server),('1'*64,sd)),((root/'missing',app,server),(ad,sd))]:
                self.assertFalse(checked.held_report(*paths,*expected,20348))
            app.write_bytes(b'changed after original GUI run')
            self.assertFalse(checked.held_report(report,app,server,ad,sd,20348))

    def test_exact_frozen_server_and_desktop_use_separate_compiler_targets_under_one_root(self):
        import final_gpui_contract as checked
        import hashlib,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();target='x86_64-pc-windows-msvc'
            app=root/'cargo-target'/target/'release/relayhush-desktop.exe'
            srv=root/'server-cargo-target'/target/'release/relayhush-server.exe'
            for path,data in ((app,b'fixture desk'),(srv,b'fixture svc')):
                path.parent.mkdir(parents=True);path.write_bytes(data)
            ad,sd=[hashlib.sha256(v.read_bytes()).hexdigest() for v in (app,srv)]
            log=root/'ui.log';log.write_text(self.report().replace(self.app,ad).replace(self.server,sd))
            self.assertTrue(checked.held_report(log,app,srv,ad,sd,20348))
            other=root/'unrelated/relayhush-server.exe';other.parent.mkdir();other.write_bytes(srv.read_bytes())
            self.assertFalse(checked.held_report(log,app,other,ad,sd,20348))
