import base64
import copy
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
from unittest.mock import patch
from run_sfu_loopback_lab import (
    LabError, Ports, build_config, build_env, classify_test_result, decode_segment,
    extract_verified_server, mint_credentials, mint_token, parse_test_binary,
    server_command, validate_loopback_interfaces, write_private_json, require_isolation, terminate_group, verify_authorization, validate_status,
    validate_testnet_topology, TESTNET_IP, TESTNET_DEV,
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
        self.assertEqual(classify_test_result(101,b'connect two actual clients\nsecret-token'), 'FAIL_OLD_CONNECT_DIAGNOSTIC')
        self.assertEqual(classify_test_result(101,b'codec stats prove audio/opus\nprivate'), 'FAIL_OPUS_STATS')
        self.assertEqual(classify_test_result(101,b'receive actual decoded samples\nprivate'), 'FAIL_DECODED_PCM')
        self.assertEqual(classify_test_result(101,b'private-token'), 'FAIL_TEST')

    def test_authorization_probe_classifies_status_and_negative_control(self):
        for statuses, expected in (([200,200,401], None), ([200,200,403], None),
                                   ([401], 'FAIL_AUTH_VALIDATION_REJECTED'),
                                   ([503], 'FAIL_AUTH_VALIDATION_OTHER_STATUS'),
                                   ([200,200,200], 'FAIL_AUTH_NEGATIVE_CONTROL')):
            with patch('run_sfu_loopback_lab.validate_status', side_effect=statuses) as probe:
                if expected:
                    with self.assertRaisesRegex(LabError, expected):
                        verify_authorization(1234, 'secret-a', 'secret-b', 'secret-bad')
                else:
                    verify_authorization(1234, 'secret-a', 'secret-b', 'secret-bad')
                    self.assertEqual(probe.call_count, 3)

    def test_auth_http_probe_is_local_header_only_and_sanitized(self):
        with patch('run_sfu_loopback_lab.http.client.HTTPConnection') as http:
            connection = http.return_value
            connection.getresponse.return_value.status = 200
            self.assertEqual(validate_status(1234,'private-token'),200)
            http.assert_called_once_with('127.0.0.1',1234,timeout=3.0)
            connection.request.assert_called_once_with('GET','/rtc/validate',headers={'Authorization':'Bearer private-token'})
            connection.getresponse.return_value.read.assert_not_called()
            connection.close.assert_called_once()
            connection.request.side_effect = OSError('private-token')
            with self.assertRaisesRegex(LabError, '^FAIL_AUTH_VALIDATION_TRANSPORT$'):
                validate_status(1234,'private-token')

    def test_sdk_connection_diagnostic_allowlist(self):
        for label in ('FAIL_PEER_CONNECTION_TIMEOUT', 'FAIL_PEER_CONNECTION_OTHER',
                      'FAIL_SDK_SIGNAL', 'FAIL_SDK_RTC', 'FAIL_SDK_INTERNAL','FAIL_SDK_ROOM'):
            self.assertEqual(classify_test_result(101, ('SFU_LAB_'+label+' private-token').encode()),label)
        self.assertEqual(classify_test_result(101,b'SFU_LAB_UNKNOWN secret'),'FAIL_TEST')

    def test_explicit_testnet_config_keeps_signaling_loopback_and_media_dummy(self):
        ports=Ports(41234,41235,41236)
        config=build_config(ports,'testnet')
        self.assertEqual(config['bind_addresses'],['127.0.0.1'])
        self.assertEqual(config['rtc']['interfaces']['includes'],[TESTNET_DEV])
        self.assertEqual(config['rtc']['ips']['includes'],[TESTNET_IP+'/32'])
        self.assertFalse(config['rtc']['enable_loopback_candidate'])
        self.assertFalse(config['rtc']['use_external_ip'])
        self.assertFalse(config['turn']['enabled'])
        command=server_command(Path('/tmp/server'),Path('/tmp/config'),Path('/tmp/keys'),ports,'testnet')
        self.assertEqual(command[command.index('--node-ip')+1],TESTNET_IP)
        self.assertEqual(command[command.index('--bind')+1],'127.0.0.1')
        self.assertNotIn('--rtc.enable_loopback_candidate',command)

    def test_testnet_topology_only_accepts_disconnected_dummy_exact_address_and_local_routes(self):
        links=[{'ifname':'lo','flags':['UP','LOOPBACK']},
               {'ifname':TESTNET_DEV,'flags':['UP'],'linkinfo':{'info_kind':'dummy'}}]
        addresses=[{'ifname':'lo','addr_info':[{'family':'inet','local':'127.0.0.1','prefixlen':8},
                                               {'family':'inet6','local':'::1','prefixlen':128}]},
                   {'ifname':TESTNET_DEV,'addr_info':[{'family':'inet','local':TESTNET_IP,'prefixlen':32}]}]
        v4=[{'dev':TESTNET_DEV,'dst':TESTNET_IP,'table':'local','type':'local'},
            {'dev':'lo','dst':'127.0.0.0/8','table':'local','type':'local'}]
        v6=[{'dev':'lo','dst':'::1','table':'local','type':'local'}]
        validate_testnet_topology(links,addresses,v4,v6)
        variants=[]
        for extra in ({'ifname':'eth0'},):
            variants.append((links+[extra],addresses,v4,v6))
        for changed in ({'linkinfo':{'info_kind':'veth'}},{'master':'bridge'}, {'link_netnsid':1}, {'flags':[]}):
            bad=copy.deepcopy(links);bad[1].update(changed);variants.append((bad,addresses,v4,v6))
        bad=copy.deepcopy(addresses);bad[1]['addr_info'][0]['prefixlen']=24;variants.append((links,bad,v4,v6))
        bad=copy.deepcopy(addresses);bad[1]['addr_info'].append({'family':'inet6','local':'fe80::1','prefixlen':64});variants.append((links,bad,v4,v6))
        for route in ({'dev':TESTNET_DEV,'dst':'default','gateway':'192.0.2.254'},
                      {'dev':TESTNET_DEV,'dst':TESTNET_IP,'table':'main','type':'unicast'},
                      {'dev':TESTNET_DEV,'dst':TESTNET_IP,'table':'local','type':'local','gateway':'192.0.2.254'}):
            variants.append((links,addresses,v4+[route],v6))
        variants.append((links,addresses,v4,v6+[{'dev':TESTNET_DEV,'dst':'default'}]))
        variants.append((links,addresses,[],v6))
        for args in variants:
            with self.assertRaises(LabError): validate_testnet_topology(*args)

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
