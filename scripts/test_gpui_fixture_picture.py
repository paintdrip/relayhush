"""Pure checks for private 7×7 marker samples, never real desktop content."""
import unittest
from gpui_fixture_picture import expected_pixel_boxes, has_marker

class PrivateMarker(unittest.TestCase):
    def test_contain_coordinates_and_owned_bounds(self):
        self.assertEqual(expected_pixel_boxes((20,40,640,240),(1180,760)),[(257,157),(417,157)])
        self.assertEqual(expected_pixel_boxes((0,10,160,240),(1180,760)),[(37,127),(117,127)])
        for r in [(0,-1,100,100),(1150,40,160,100),(0,0,9,10),(0,0,160,0)]:
            with self.assertRaises(ValueError):expected_pixel_boxes(r,(1180,760))
    def test_wrong_region_short_monochrome_and_reversed_channels_fail(self):
        color=(216,49,157); wrong=(43,167,90)
        self.assertTrue(has_marker(bytes((203,64,152))*40+bytes(wrong)*9,color))
        self.assertFalse(has_marker(bytes(wrong)*49,color));self.assertFalse(has_marker(bytes(color)*48,color))
        self.assertFalse(has_marker(bytes((157,49,216))*49,color))
