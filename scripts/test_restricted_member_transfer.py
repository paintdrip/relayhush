"""Synthetic public-format and contract tests; no key generation or encryption."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import restricted_member_transfer as transfer

class RestrictedMemberTransferTests(unittest.TestCase):
    def auth(self):
        # This is deliberately not a keypair or a usable recipient. Format
        # validation is independently exercised; the pinned CLI validates actual
        # HPKE key material when an owner authorizes a real exact candidate.
        recipient='age1pq1'+'q'*1952
        candidate={'repository':'paintdrip/relayhush','ref':'refs/heads/media-native-rights-final-20261231-r4','commit':'1'*40,'tree':'2'*40,'run_id':'123','attempt':'1','cargo_lock_sha256':'3'*64,'product_version':'0.2.0','feature_args':'stable-client,voice-vp8-only'}
        return {'schema':1,'status':'owner-approved-conditional-dot-cloud-transfer',
                'candidate':candidate, 'recipient':recipient,
                'recipient_sha256':hashlib.sha256(recipient.encode('ascii')).hexdigest(),
                'destination':'owner-private-dot-cloud-only','retention_days':1,
                'assets':sorted(transfer.ASSETS),'public_release':False},candidate

    def test_owner_proof_requires_exact_candidate_scope_and_fingerprint(self):
        value,candidate=self.auth()
        with patch.object(transfer,'validate_recipient',lambda r:hashlib.sha256(r.encode('ascii')).hexdigest()):
            # A self-consistent recipient and signed proof is not enough:
            # the immutable source's pre-bound public fingerprint must match.
            with self.assertRaises(transfer.TransferError):
                transfer.validate_authorization(value,candidate)
        with patch.object(transfer,'validate_recipient',lambda r:hashlib.sha256(r.encode('ascii')).hexdigest()), patch.object(transfer,'EXPECTED_RECIPIENT_SHA256',value['recipient_sha256']):
            self.assertEqual(transfer.validate_authorization(value,candidate),value)
            for change in [
                {'recipient_sha256':'4'*64},{'retention_days':2},{'public_release':True},
                {'candidate':dict(candidate,run_id='124')},{'assets':['rogue.exe']},
                {'destination':'public'},{'status':'reviewed-only'},
                {'recipient':value['recipient']+'\nother'},{'private_key':'not-allowed'}
            ]:
                with self.assertRaises(transfer.TransferError):
                    transfer.validate_authorization(dict(value,**change),candidate)

    def test_official_c2sp_public_test_vector_format_and_sha(self):
        # Public recipient only, from https://c2sp.org/age@main. Never use
        # this published test vector as an actual transfer recipient.
        public='age1pq1x34nzsvr0rxjsgdn8zgyhfe8j7ceq5r9rdelkjuh3y235jzxshfg87pzf5zrqtzdxz95paef6caq5aapdmwjjqpjfdyxnzr2zampc3uxy0dg4z2n2gm9su72p0pc3u0jvev55l694v78snxg3yzvcl7yda0eyytqj6a0ec477lnhcy5hzpz4zq3pxanve4cn62gqj3pjy5lqj9c6kyj4v2z8alktn8zh99970x79gjkv7522hv9kfz35zsnxhsx8wwtmu9cy3ftzjgwcp4sshn3llnylnpdsyz5jm72vefv4x5vfwytrefxg4wq3mv42wcrvkj742479zrxzpvp2p3e9fed9f0739vcu80r7ma28qfhnvlv4gfzel9q654dj3zmuvvz893azhxdvs9fxd0r7jzchzcfcs5mkyyjxhw0n2z6dvp9yn9qfdp29h0azxqyjw6v7fhyuzj7zel0uq6j9rd7wgrpz7mf5dnj43jwsgvrc8qcnhy7tu6dkdujuxzkp9xj43xe8h92ktre2a3u3s8mm5mrp9nr9pwkgtz4mdlq9hgn4fps4k57ff6wddn2fy23t47sm20r8km8sd2pcyyafnet8f0dajsrlyjeah4n3mssr6aseevuuskdvq5lzguyvpgwpta742c6698vgutzqgny8usfg0w2he7kq5vyxjd0f9hqg8xk26y9e4th0gezq92q4cpp5p2y9hf5f2cje5l0c3sa3a2qxmm38pxxvhxh99yzmfz0zk7r2s64nnwjhkfgfr3gf8xnmppcgmaykvh5sh6g7vk9790rf8ws0axmr2t7z8aae5fq2029uvcn2ghgt4fu4wgwdc0k0cz52qkvwmuzj8p8k5jgf3xzk5zmrkavjekjrpeq408xz3zxazwkc6tyfmhayrkfpjhwtz5mp8j8guqe43k2q6m2kte03vrw27y3wmqyu5etmt9dnkwcnnpmu9gz9dekfhdevf42ucshphnrk38ra6hx8w5f8q5ru0xdhrjxmwqf6cused7zc5xvq43r0zscjglpwlptpwydhqw64xz7ptjdyeyzpq2zkxtmzg29gzjpvzva4d3l0cenn9xs297wf4y4ukwrunf57xj6pm7nvrkwvtrt8hwcmgv8x7ajw7258ugf9wvkmk4052ekg87tw5vnx8nq2swyzv77v8yqlwsenvamr0zssknwts8rrhfuwj7ykysnq9jxy0uv3kuyt22djszjdtvpz6d0s0kwh8ryynddzud92emeyvvyqktd0jtj7rvvg5gch25v8smlvny3kvn5gagyz475ze2y6q466xqmz2n3hs77lddeqyta2nch5k2u5yacuk9ywnwfdzvyejnucz724hj77hrrmakm7pr3kxsrxq22ejexlud9fy2kdqmkg5yncz7jm5wv2qjk5w5kvcpqsry2yqffh2la52dxfjkjq5rzhjzeyn6dupn0qwtyv7s4lwg3xdarsdlwe2y3tujy480y7z39q259fzx6jhd2j0f5hagqpcpees7hzc2yrk5cy788uk3s7qvp5cpepx24gvws3m2g433exgwppnkjscec8qu4y9z9r7vccexjcjaen42245lmgmxmuavg9alej92322gvvyy2t6267v09ch64y0m53jff0vjj96s0ypk60hr3jw4myd6m5hpn3xjstx7tl2szhpr5qe8jj08ydjc4wy2rch2fhuy3pdfjax5awe9j99ly5hkntzz9fe5zatgjvzdd0kgtxs25njnajyf6ssekp7gelxquusn4pt25czh3scj68kq79wdn5tgm6yvm9nzavrg043x3msnygf8dweknw5jmqd0uvny6ttsn09508k0c55zfnegrm9efhxpfqdkmhh6gjtqmwze9pyyzk3tlhl53k2ykx3qheyty7saeq0d3fzv49zc0k'
        self.assertEqual(len(public),1959)
        self.assertEqual(transfer.validate_recipient(public),'a091dd7e0ee9d62b75173dcc98441a0424baa941e66a8776e570a4ae60ff61ea')
        with self.assertRaises(transfer.TransferError):
            transfer.validate_recipient(public[:-1]+('q' if public[-1]!='q' else 'p'))

    def test_legacy_or_multiple_recipient_and_malformed_pq_refused(self):
        for recipient in [None,'age1'+'q'*58,'AGE-SECRET-KEY-PQ-1'+'Q'*52,
                          'age1pq1'+'q'*1952,'age1pq1q\nage1pq1q',
                          'ssh-ed25519 AAA','age1pq1'+'q'*20000]:
            with self.assertRaises(transfer.TransferError):
                transfer.validate_recipient(recipient)

    def test_inspector_accepts_only_one_native_pq_stanza_and_exact_payload(self):
        value={'version':'age-encryption.org/v1','postquantum':'yes','armor':False,
               'stanza_types':['mlkem768x25519'],
               'sizes':{'header':1627,'armor':0,'overhead':32,'min_payload':42,'max_payload':42,'min_padding':0,'max_padding':0}}
        transfer.validate_inspection(value,42,1701)
        for change in [{'postquantum':'no'},{'armor':True},{'stanza_types':['mlkem768x25519','X25519']},
                       {'stanza_types':['mlkem768x25519','mlkem768x25519']},{'sizes':dict(value['sizes'],min_payload=41)}]:
            with self.assertRaises(transfer.TransferError):
                transfer.validate_inspection(dict(value,**change),42,1701)
        with self.assertRaises(transfer.TransferError):
            transfer.validate_inspection(value,42,1700)

    def test_no_proof_or_changed_signed_proof_prevents_encryption(self):
        value,candidate=self.auth()
        with tempfile.TemporaryDirectory() as td:
            support=Path(td).resolve()
            self.assertIsNone(transfer.load_bound_authorization({'candidate':candidate,'files':{}},support))
            proof=support/transfer.AUTH_PROOF
            proof.parent.mkdir()
            proof.write_text('{}',encoding='utf-8')
            with self.assertRaises(transfer.TransferError):
                transfer.load_bound_authorization({'candidate':candidate,'files':{transfer.AUTH_PROOF:{'size':2,'sha256':'0'*64}}},support)

    def test_workflow_only_uploads_explicit_ciphertext_and_numeric_manifest_after_output(self):
        root=Path(__file__).resolve().parents[1]
        wf=(root/'.github/workflows/native-media-final.yml').read_text(encoding='utf-8')
        self.assertIn("steps.package.outputs.encrypted_assets_ready == 'true'",wf)
        self.assertIn('native-member-restricted-age-ciphertext',wf)
        block=wf[wf.index('name: native-member-restricted-age-ciphertext'):]
        self.assertIn('retention-days: 1',block)
        for asset in transfer.ASSETS:
            self.assertIn('/member-restricted-transfer/'+asset+'.age',block)
        self.assertIn('/member-restricted-transfer/transfer-manifest.json',block)
        self.assertNotIn('/member-local-assets/',block)
        build=(root/'scripts/build_verified_member_packages.py').read_text(encoding='utf-8')
        self.assertLess(build.index("read_json(smoke)['status']=='actual-member-launch-restart-uninstall-passed'"),build.index('transfer.prepare_restricted_transfer('))

if __name__=='__main__':unittest.main()
