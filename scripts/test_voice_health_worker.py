"""A slow read-only SDK report cannot block the ordinary native member loop."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class OrdinaryWorkerHealth(unittest.TestCase):
    def test_command_pump_never_awaits_stats_and_health_completion_cannot_open_an_input(self):
        main=(ROOT/'crates/desktop/src/voice_ui.rs').read_text(encoding='utf-8')
        self.assertIn('s.poll_media_health()',main)
        self.assertNotIn('s.media_health().await',main)
        probe=(ROOT/'crates/media/src/sfu_health_read.rs').read_text(encoding='utf-8')
        for action in ('start_recording(','.unmute(','.set_subscribed(','.publish_track('):
            self.assertNotIn(action,probe)
