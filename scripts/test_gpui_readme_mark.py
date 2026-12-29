from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
class ReadmeMark(unittest.TestCase):
    def test_project_introduction_and_download_come_before_developer_audit(self):
        text=(ROOT/'README.md').read_text(encoding='utf-8')
        hero=text.split('</p>',1)[0]
        self.assertNotIn('](',hero)
        self.assertLess(text.index('## Windows: what can I use today?'),text.index('GPUI-WINDOWS-SOURCE-AUDIT.md'))
    def test_native_theme_tokens_and_same_original_geometry(self):
        svg='{http://www.w3.org/2000/svg}'
        dark,light=[ET.parse(ROOT/'docs/assets'/f'relayhush-mark{suffix}.svg').getroot() for suffix in ('','-light')]
        self.assertEqual(dark.get('viewBox'),light.get('viewBox'))
        for el,tokens in ((dark,{'#282828','#f2e5bc','#e9b86b'}),(light,{'#f9eed6','#342e29','#835512'})):
            self.assertLessEqual(tokens,{v for n in el.iter() for v in n.attrib.values()})
            self.assertEqual(el.get('role'),'img')
            self.assertEqual(el.find(svg+'text').text,'Relayhush')
            self.assertEqual(el.find(svg+'path').get('d'),dark.find(svg+'path').get('d'))
            self.assertFalse(any(n.tag in {svg+'script',svg+'image'} for n in el.iter()))
        readme=(ROOT/'README.md').read_text(encoding='utf-8')
        self.assertIn('prefers-color-scheme: light',readme)
        self.assertNotIn('65ead5',readme.lower())
