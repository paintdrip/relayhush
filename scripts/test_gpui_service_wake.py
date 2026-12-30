"""Normal GPUI worker notifications must not invoke a hidden renderer."""

from pathlib import Path
import re
import unittest

DESKTOP = Path(__file__).resolve().parents[1] / "crates/desktop/src"


class NativeWakeBoundary(unittest.TestCase):
    def test_no_hidden_egui_context_frame_or_repaint_hooks_in_native_client(self):
        for path in (DESKTOP / "gpui_shell").rglob("*.rs"):
            code = "\n".join(
                line.split("//", 1)[0]
                for line in path.read_text(encoding="utf-8").splitlines()
            )
            with self.subTest(path=path.name):
                self.assertIsNone(
                    re.search(
                        r"\begui::(RawInput|Context)\b|\.set_request_repaint_callback\s*\(",
                        code,
                    )
                )

    def test_native_cached_avatar_does_not_store_two_renderer_objects(self):
        source = (DESKTOP / "avatar_ui.rs").read_text(encoding="utf-8")
        entry = source.split("struct Entry {", 1)[1].split("}", 1)[0]
        self.assertFalse(
            "Option<TextureHandle>" in entry
            and "Option<Arc<gpui::RenderImage>>" in entry
        )


if __name__ == "__main__":
    unittest.main()
