import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import v021_server_migration as m

class MigrationFixture(unittest.TestCase):
    def test_synthetic_png_reconstructed_and_tamper(self):
        data=m.fixture_png();self.assertTrue(m.decode_fixture_png(data))
        with self.assertRaises((m.Refused,ValueError)):m.decode_fixture_png(data[:-1])
        bad=bytearray(data);bad[30]^=1
        with self.assertRaises(m.Refused):m.decode_fixture_png(bytes(bad))

    def test_online_backup_separate_restore_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();src=root/'sample.sqlite';dst=root/'snapshot.sqlite';restore=root/'restore.sqlite'
            with sqlite3.connect(src) as c:
                c.executescript('PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,token_hash BLOB,expires INTEGER); CREATE TABLE spaces(id INTEGER PRIMARY KEY,name TEXT,owner INTEGER REFERENCES users(id)); CREATE TABLE members(space INTEGER REFERENCES spaces(id),user INTEGER REFERENCES users(id)); CREATE TABLE friendships(low INTEGER REFERENCES users(id),high INTEGER REFERENCES users(id)); CREATE TABLE messages(id INTEGER PRIMARY KEY,space INTEGER REFERENCES spaces(id),user INTEGER REFERENCES users(id),text TEXT,created INTEGER); CREATE TABLE invites(code_hash BLOB,space INTEGER REFERENCES spaces(id),expires INTEGER); INSERT INTO users VALUES(1,"synthetic",X\'00\',123); INSERT INTO spaces VALUES(1,"sample",1); INSERT INTO members VALUES(1,1); INSERT INTO messages VALUES(1,1,1,"old",1);')
                c.commit();original=m.backup(src,dst);m.copy_snapshot(dst,restore)
                c.execute('INSERT INTO messages VALUES(2,1,1,"new",2)');c.commit()
                self.assertEqual(m.inspect_db(restore),original);self.assertEqual(len(m.inspect_db(src)['messages']),2)
                with self.assertRaises(m.Refused):m.backup(src,dst)
                c.execute('PRAGMA foreign_keys=OFF');c.execute('INSERT INTO messages VALUES(3,27,1,"invalid",3)');c.commit()
                with self.assertRaises(m.Refused):m.inspect_db(src)
            c.close()

    def test_actual_compiler_trace_binding_negative(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();source=root/'source';target=root/'target';exe=target/m.TARGET/'release/relayhush-server';trace=root/'trace'
            base={'reason':'compiler-artifact','target':{'name':'relayhush-server','kind':['bin'],'src_path':str(source/'crates/server/src/main.rs')},'package_id':'path+file:///synthetic#relayhush-server@0.2.1','manifest_path':str(source/'crates/server/Cargo.toml'),'fresh':False,'features':['sfu-gateway'],'executable':str(exe)}
            def write(row):trace.write_text(json.dumps(row)+'\n'+json.dumps({'reason':'build-finished','success':True})+'\n')
            write(base);self.assertEqual(m.trace_check(trace,source,target,'0.2.1',exe),1)
            for change in ({'fresh':True},{'features':['default','sfu-gateway']},{'package_id':'path+file:///synthetic#relayhush-server@0.2.0'},{'executable':str(root/'stale')},{'manifest_path':str(root/'Cargo.toml')}):
                write(base|change)
                with self.assertRaises(m.Refused):m.trace_check(trace,source,target,'0.2.1',exe)

    def test_three_presence_wire_states_are_distinct(self):
        rows={'absent':[{'user_id':1}],'unknown':[{'user_id':1,'online':None}],'online':[{'user_id':1,'online':True}]}
        for state,value in rows.items():
            m.require_friend_presence(value,state)
            for other in rows:
                if other!=state:
                    with self.assertRaises(m.Refused):m.require_friend_presence(value,other)
            for invalid in ([],[{'online':False}],[{'online':1}],[{'online':'true'}]):
                with self.assertRaises(m.Refused):m.require_friend_presence(invalid,state)
    def test_failure_marker_never_emits_arbitrary_diagnostics(self):
        self.assertEqual(m.failure_marker(m.Refused('modern friend presence unknown'),'restart'),'V021_SERVER_MIGRATION_BLOCKED phase=restart label=modern_friend_presence_unknown')
        sensitive='http://127.0.0.1:12345/api/private TOKEN private_path'
        self.assertEqual(m.failure_marker(m.Refused(sensitive),sensitive),'V021_SERVER_MIGRATION_BLOCKED phase=scope label=unexpected')
        self.assertEqual(m.failure_marker(OSError(sensitive),'upgrade'),'V021_SERVER_MIGRATION_BLOCKED phase=upgrade label=os_error')
        self.assertNotIn(sensitive,m.failure_marker(ValueError(sensitive),'upgrade'))

    def test_owner_first_push_and_no_tokens(self):
        head='1'*40
        env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Linux','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_REPOSITORY_ID':'1511597455','GITHUB_REPOSITORY_OWNER_ID':'108071652','GITHUB_ACTOR':'paintdrip','GITHUB_ACTOR_ID':'108071652','GITHUB_TRIGGERING_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REF':m.BRANCH,'GITHUB_SHA':head,'GITHUB_WORKFLOW_SHA':head,'GITHUB_WORKFLOW_REF':'paintdrip/relayhush/.github/workflows/v021-server-migration.yml@'+m.BRANCH}
        event={'ref':m.BRANCH,'before':'0'*40,'after':head,'created':True,'forced':False,'deleted':False,'repository':{'id':1511597455,'private':False,'full_name':'paintdrip/relayhush','owner':{'id':108071652}},'sender':{'id':108071652}}
        m.verify_scope(env,event,head,'linux','x86_64')
        for updates in ({'GH_TOKEN':'fixture'},{'GITHUB_RUN_ATTEMPT':'2'},{'GITHUB_ACTOR_ID':'0'},{'GITHUB_EVENT_NAME':'pull_request'}):
            with self.assertRaises(m.Refused):m.verify_scope(env|updates,event,head,'linux','x86_64')
        with self.assertRaises(m.Refused):m.verify_scope(env,event|{'created':False},head,'linux','x86_64')

if __name__=='__main__':unittest.main()
