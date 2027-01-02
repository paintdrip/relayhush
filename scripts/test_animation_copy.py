"""Both desktop entry points expose identical translated preferences."""
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1] / 'crates/desktop/src'

class MotionSetting(unittest.TestCase):
    def test_both_surfaces_use_the_shared_clear_label(self):
        for path in (ROOT/'main.rs',ROOT/'gpui_shell/surface.rs'):
            with self.subTest(path=path):
                self.assertTrue('i18n::reduced_animations_label()' in path.read_text(encoding='utf-8'))
                self.assertFalse('Уменьшить движение' in path.read_text(encoding='utf-8'))
        self.assertIn('"Уменьшить количество анимаций"',(ROOT/'i18n.rs').read_text(encoding='utf-8'))
