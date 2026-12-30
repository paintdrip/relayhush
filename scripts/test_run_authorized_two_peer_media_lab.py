"""Pure verifier fixtures only; actual lab never mints a positive token."""
import hashlib
import hmac
import json
import unittest
from unittest.mock import patch, MagicMock

import run_authorized_two_peer_media_lab as auth

URL = 'ws://127.0.0.1:7880'
KEY = 'fixture_key'
SECRET = 'fixture_secret_only_for_unit_test' * 2
NOW = 100000


def claims():
    return {'iss': KEY, 'sub': 'user-2.0123456789abcdef0123456789abcdef', 'nbf': NOW-5, 'exp': NOW+120,
            'video': {'roomJoin': True, 'room': 'space-5', 'canPublish': True,
                      'canSubscribe': True, 'canPublishData': False, 'canUpdateOwnMetadata':False,
                      'canPublishSources': ['microphone', 'screen_share', 'screen_share_audio']}}


def fixture(payload):
    header = auth.sfu.encode_segment(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode())
    body = auth.sfu.encode_segment(json.dumps(payload).encode())
    sig = hmac.new(SECRET.encode(), (header + '.' + body).encode(), hashlib.sha256).digest()
    return {'url': URL, 'token': header + '.' + body + '.' + auth.sfu.encode_segment(sig)}


class ControlGrantEvidence(unittest.TestCase):
    def verify(self, result):
        return auth.verify_grant(result, URL, KEY, SECRET, 'user-2.0123456789abcdef0123456789abcdef', 5, NOW)

    def test_exact_grant_accepted_without_rewrite(self):
        value = fixture(claims())
        self.assertEqual(value['token'], self.verify(value))

    def test_bad_signature_or_url_rejected(self):
        value = fixture(claims())
        with self.assertRaises(auth.LabError):
            self.verify({'url': URL, 'token': auth.tamper_signature(value['token'])})
        with self.assertRaises(auth.LabError):
            self.verify({'url': 'ws://192.0.2.1:7880', 'token': value['token']})

    def test_scope_identity_source_expiry_and_admin_rejected(self):
        for key, value in [('room', 'space-6'), ('roomAdmin', True), ('canPublishData', True),
                           ('canPublishSources', ['camera', 'microphone'])]:
            p = claims()
            p['video'][key] = value
            with self.subTest(key=key), self.assertRaises(auth.LabError):
                self.verify(fixture(p))
        for key, value in [('sub', 'user-3'), ('exp', NOW+900), ('iss', 'other')]:
            p = claims()
            p[key] = value
            with self.subTest(key=key), self.assertRaises(auth.LabError):
                self.verify(fixture(p))

    @patch.object(auth.http.client, 'HTTPConnection')
    def test_control_denial_rejects_token_even_with_correct_status(self, constructor):
        response = MagicMock(status=403)
        response.read.return_value = b'{"error":"forbidden","token":"unexpected"}'
        constructor.return_value.getresponse.return_value = response
        with self.assertRaises(auth.LabError):
            auth.control_request(1234, 'POST', '/api/endpoint', {}, 'opaque', 403)
        constructor.assert_called_once_with('127.0.0.1', 1234, timeout=3.0)

    @patch.object(auth.http.client, 'HTTPConnection')
    def test_control_accepts_expected_denial_only(self, constructor):
        response = MagicMock(status=403)
        response.read.return_value = b'{"error":"membership required"}'
        constructor.return_value.getresponse.return_value = response
        self.assertEqual({'error': 'membership required'},
                         auth.control_request(1234, 'POST', '/api/endpoint', {}, 'opaque', 403))
        response.status = 200
        with self.assertRaises(auth.LabError):
            auth.control_request(1234, 'POST', '/api/endpoint', {}, 'opaque', 403)

    def test_identity_types_and_lease_format_fail_closed(self):
        for value in (0, -1, True, '2'):
            with self.assertRaises(auth.LabError):
                auth.positive_id(value)
        with self.assertRaises(auth.LabError):
            auth.private_token('too short')
