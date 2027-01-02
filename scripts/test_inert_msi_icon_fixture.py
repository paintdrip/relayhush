import hashlib
import unittest

import inert_msi_icon_fixture as fixture


class InertIconFixtures(unittest.TestCase):
    def test_exact_published_source_asset_and_four_distinct_cases(self):
        expected = fixture.source_icon()
        self.assertEqual(len(expected), 61105)
        self.assertEqual(hashlib.sha256(expected).hexdigest(),
                         '476be866f97eda4578f5f3259f3e76eaa3e2f9c2bfdd4ffd01fded70fe6b837a')
        cases = fixture.cases(expected)
        self.assertEqual([c.name for c in cases], ['exact', 'same_size_swap', 'wrong_property', 'second_stream'])
        self.assertEqual([c.accepted for c in cases], [True, False, False, False])
        self.assertEqual(cases[0].rows, ((fixture.ICON, expected),))
        self.assertEqual(cases[1].property_value, fixture.ICON)
        self.assertEqual(len(cases[1].rows[0][1]), len(expected))
        self.assertNotEqual(cases[1].rows[0][1], expected)
        self.assertEqual(cases[2].rows, cases[0].rows)
        self.assertNotEqual(cases[2].property_value, fixture.ICON)
        self.assertEqual(cases[3].rows[0], cases[0].rows[0])
        self.assertEqual(len(cases[3].rows), 2)

    def test_writer_has_only_two_fixed_tables_and_parameterized_streams(self):
        self.assertEqual(set(fixture.TABLES), {'Icon', 'Property'})
        self.assertEqual(len(fixture.CREATE), 2)
        self.assertTrue(all('CREATE TABLE' in query for query in fixture.CREATE))
        self.assertEqual(fixture.INSERT_ICON.count('?'), 2)
        self.assertEqual(fixture.INSERT_PROPERTY.count('?'), 2)

    def test_exact_hash_property_and_exclusive_stream_policy(self):
        expected = fixture.source_icon()
        for case in fixture.cases(expected):
            with self.subTest(case=case.name):
                observed = {'properties': {'ARPPRODUCTICON': case.property_value},
                            'icon_streams': {key: fixture.expected_stream(data) for key, data in case.rows}}
                if case.accepted:
                    fixture.verify_icon(observed, expected)
                else:
                    with self.assertRaises(ValueError):
                        fixture.verify_icon(observed, expected)

    def test_real_mode_rejects_nonwindows_and_requires_explicit_flag(self):
        with self.assertRaisesRegex(ValueError, 'Windows'):
            fixture.require_windows('linux')
        self.assertEqual(fixture.main([]), 2)


if __name__ == '__main__':
    unittest.main()
