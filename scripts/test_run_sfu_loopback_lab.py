import base64
import hashlib
import hmac
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tarfile
import tempfile
import unittest
from run_sfu_loopback_lab import (
    LabError, Ports, build_config, build_env, classify_test_result, decode_segment,
    extract_verified_server, mint_credentials, mint_token, parse_test_binary,
    server_command, validate_loopback_interfaces, write_private_json, require_isolation, terminate_group,
)


@unittest.skipUnless(sys.platform == 'linux', 'isolated Linux SFU harness')
class LabPrepTests(unittest.TestCase):
    def test_jwt_signature_scope_distinct_identity_and_short_expiry(self):
        c = mint_credentials()
        tokens = [mint_token(c, identity, now=1_000) for identity in (c.identity_a, c.identity_b)]
        self.assertNotEqual(tokens[0], tokens[1])
        for token, identity in zip(tokens, (c.identity_a, c.identity_b)):
            h, p, sig = token.split('.')
            header = json.loads(decode_segment(h))
            payload = json.loads(decode_segment(p))
            signature = hmac.new(c.secret.encode(), f'{h}.{p}'.encode(), hashlib.sha256).digest()
            self.assertTrue(hmac.compare_digest(signature, decode_segment(sig)))
            self.assertEqual(header['alg'], 'HS256')
            self.assertEqual(payload['iss'], c.key)
            self.assertEqual(payload['sub'], identity)
            self.assertEqual(payload['nbf'], 995)
            self.assertEqual(payload['exp'], 1180)
            self.assertEqual(payload['video'], {'roomJoin': True, 'room':c.room,'canPublish':True,'canSubscribe':True,'canPublishData':False,'canPublishSources':['microphone']})

    def test_config_uses_only_loopback_and_random_ports_without_command_line_secret(self):
        c=mint_credentials();ports=Ports(41234,41235,41236)
        config=build_config(ports)
        self.assertEqual(config['bind_addresses'], ['127.0.0.1'])
        self.assertFalse(config['rtc']['use_external_ip'])
        self.assertTrue(config['rtc']['enable_loopback_candidate'])
        self.assertEqual(config['rtc']['interfaces']['includes'],['lo'])
        self.assertEqual(config['rtc']['ips']['includes'],['127.0.0.0/8'])
        self.assertFalse(config['turn']['enabled'])
        command=server_command(Path('/tmp/server'),Path('/tmp/config'),Path('/tmp/keys'),ports)
        self.assertIn('--rtc.enable_loopback_candidate',command)
        self.assertIn('127.0.0.1',command)
        self.assertIn('--key-file',command)
        self.assertNotIn(c.secret,' '.join(command))
        self.assertNotIn(c.key,' '.join(command))

    def test_config_and_key_files_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'private.json';write_private_json(path,{'test':'value'})
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertEqual(json.loads(path.read_text()),{'test':'value'})
            with self.assertRaises(FileExistsError):write_private_json(path,{})

    def test_no_environment_secrets_or_proxy_in_child(self):
        inherited={'PATH':'/usr/bin','GITHUB_TOKEN':'secret','AWS_SECRET_ACCESS_KEY':'secret','HTTP_PROXY':'https://external','RUST_LOG':'trace','LIVEKIT_KEYS':'secret','LD_PRELOAD':'/bad.so'}
        env=build_env(Path('/tmp/lab'),inherited)
        self.assertEqual(env['PATH'],'/usr/bin')
        self.assertEqual(env['RUST_LOG'],'off')
        self.assertEqual(env['NO_PROXY'],'127.0.0.1,localhost')
        self.assertNotIn('secret',str(env))
        self.assertNotIn('external',str(env))
        self.assertNotIn('LD_PRELOAD',env)

    def test_loopback_only_or_fail_closed(self):
        validate_loopback_interfaces([(1,'lo')])
        for bad in ([],[(1,'lo'),(2,'eth0')],[(2,'eth0')]):
            with self.assertRaises(LabError):validate_loopback_interfaces(bad)

    def test_test_result_requires_named_test_and_one_pass(self):
        self.assertEqual(classify_test_result(0,b'test actual_duplex_pcm_over_sfu ... SFU_LAB_OPUS_STATS_VERIFIED\nok\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 4 filtered out; finished'), 'PASS')
        self.assertEqual(classify_test_result(0,b'test result: ok. 0 passed; 0 failed'), 'FAIL_TEST_NOT_EXECUTED')
        self.assertEqual(classify_test_result(0,b'test actual_duplex_pcm_over_sfu ... ok\ntest result: ok. 1 passed; 0 failed;'), 'FAIL_TEST_EVIDENCE_INCOMPLETE')
        self.assertEqual(classify_test_result(101,b'connect two actual clients\nsecret-token'), 'FAIL_SIGNAL_CONNECT')
        self.assertEqual(classify_test_result(101,b'codec stats prove audio/opus\nprivate'), 'FAIL_OPUS_STATS')
        self.assertEqual(classify_test_result(101,b'receive actual decoded samples\nprivate'), 'FAIL_DECODED_PCM')
        self.assertEqual(classify_test_result(101,b'private-token'), 'FAIL_TEST')

    def test_compiler_json_selects_only_exact_test_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);binary=root/'sfu_lab-id';binary.write_bytes(b'fake');binary.chmod(0o700)
            message={'reason':'compiler-artifact','target':{'name':'sfu_lab','kind':['test']},'profile':{'test':True},'package_id':'path+file:///repo/crates/media#relayhush-media@0.1.0-alpha.1','executable':str(binary)}
            logs=root/'cargo.jsonl';logs.write_text(json.dumps(message)+'\n')
            self.assertEqual(parse_test_binary(logs),binary.resolve())
            logs.write_text(json.dumps({**message,'target':{'name':'another','kind':['test']}})+'\n')
            with self.assertRaises(LabError):parse_test_binary(logs)

    @unittest.skipUnless(sys.platform == 'linux', 'Linux network namespace contract')
    def test_current_host_namespace_is_refused_without_network_operation(self):
        inode = os.stat('/proc/self/ns/net').st_ino
        with self.assertRaises(LabError):
            require_isolation(inode)

    @unittest.skipUnless(sys.platform == 'linux', 'Linux process group contract')
    def test_process_group_teardown_reaps_dummy_child(self):
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        terminate_group(process)
        self.assertIsNotNone(process.poll())
        with self.assertRaises(ProcessLookupError):
            os.killpg(process.pid, 0)

    def test_extract_server_refuses_wrong_hash_or_symlink_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);archive=root/'server.tar.gz';dest=root/'server'
            with tarfile.open(archive,'w:gz') as f:
                x=tarfile.TarInfo('livekit-server');x.size=3;x.mode=0o755;f.addfile(x,io.BytesIO(b'abc'))
            with self.assertRaises(LabError):extract_verified_server(archive,dest,expected_sha256='0'*64)
            digest=hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(extract_verified_server(archive,dest,expected_sha256=digest).read_bytes(),b'abc')
            with tarfile.open(archive,'w:gz') as f:
                x=tarfile.TarInfo('livekit-server');x.type=tarfile.SYMTYPE;x.linkname='/etc/passwd';f.addfile(x)
            digest=hashlib.sha256(archive.read_bytes()).hexdigest()
            with self.assertRaises(LabError):extract_verified_server(archive,root/'bad',expected_sha256=digest)


if __name__=='__main__':unittest.main()
