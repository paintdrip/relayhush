"""Member and fixture PCM must both use the same fixed-frame source."""
from pathlib import Path
import re
import unittest

MEDIA = Path(__file__).resolve().parents[1] / "crates/media"


class FixedFrameBoundary(unittest.TestCase):
    def test_only_the_shared_10ms_source_constructs_native_pcm(self):
        found = []
        for path in sorted(MEDIA.rglob("*.rs")):
            source = path.read_text(encoding="utf-8")
            code = "\n".join(line.partition("//")[0] for line in source.splitlines())
            found.extend(
                (path.relative_to(MEDIA).as_posix(), match.group(1).strip())
                for match in re.finditer(r"NativeAudioSource::new\([\s\S]*?,\s*([^,()]+?)\s*\)", code)
            )
        self.assertEqual(found, [("src/fixed_pcm.rs", "0")])

if __name__ == "__main__":
    unittest.main()
