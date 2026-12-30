import unittest
from gpui_avatar_fixture import owned_center,matches

class OwnAvatarSamples(unittest.TestCase):
    def test_only_owned_reasonable_avatar_box_within_member_window(self):
        self.assertEqual(owned_center((32,24,32,32),(800,600)),(45,37))
        for bad in ((-1,0,32,32),(780,570,32,32),(10,10,5,5),(10,10,440,440),(10,10,32,80)):
            with self.assertRaises(ValueError):owned_center(bad,(800,600))
    def test_uniform_seven_pixel_marker_cannot_be_faked_by_one_pixel_or_other_color(self):
        red=(202,25,137); blue=(16,108,235)
        self.assertTrue(matches(bytes(red)*49,red))
        self.assertFalse(matches(bytes(blue)*49,red))
        self.assertFalse(matches(bytes(red)*30+bytes(blue)*19,red))
        self.assertFalse(matches(bytes(red)*48,red))
