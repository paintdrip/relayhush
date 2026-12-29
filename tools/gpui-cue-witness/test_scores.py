import os,sys,unittest
from pathlib import Path
import numpy as np
from cue_score import grade,load_refs

class ExactCues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs=load_refs(Path(os.environ['RH_ORIGINAL_CUE_REFS']))
    def data(self,name):
        return np.r_[np.zeros(3400),self.refs[name],np.zeros(6000)]
    def test_requires_the_true_original_not_a_different_or_duplicate_cue(self):
        for name in self.refs:
            good=self.data(name);self.assertGreater(grade(good,self.refs,name)[0],.99)
            for other in self.refs:
                if name!=other:
                    with self.assertRaises(ValueError):grade(self.data(other),self.refs,name)
            with self.assertRaises(ValueError):grade(np.r_[good,good],self.refs,name)
            with self.assertRaises(ValueError):grade(good*.01,self.refs,name)
    def test_disabled_or_peer_cannot_pass_with_an_original_or_unrelated_substantial_sound(self):
        zero=np.zeros(12000);self.assertEqual(grade(zero,self.refs,None)[0],0.)
        with self.assertRaises(ValueError):grade(self.data('mute'),self.refs,None)
        with self.assertRaises(ValueError):grade(np.ones(12000)*2300,self.refs,None)
        with self.assertRaises(ValueError):grade(zero,self.refs,'unmute')
if __name__=='__main__':unittest.main()

class HarnessScope(unittest.TestCase):
    def test_only_private_unmodified_member_entrypoints_and_runner_network(self):
        from prepare import verify_sources,transform
        base=Path(os.environ['RH_CUE_MEMBER_SOURCE']);verify_sources(base)
        dm,sh=transform((base/'scripts/run_gpui_dm_voice.py').read_text(),(base/'scripts/run_isolated_native_gui_voice.sh').read_text())
        self.assertIn("if scenario=='dm-relay':lab.tone",dm)
        self.assertIn("sfu.require_isolation(host_inode,'testnet')",dm)
        self.assertIn("gui.wait_revoked(call,users)",dm)
        self.assertEqual(dm.count('exercise(clients,envs,processes,root)'),1)
        self.assertLess(dm.index('restart_sound_off(clients'),dm.index('clients[r].login'))
        for marker in ('sudo -n unshare --net','ip link add rh-lab0 type dummy','runuser -u','dbus-run-session','GITHUB_WORKSPACE/scripts'):self.assertIn(marker,sh)
        with self.assertRaises(ValueError):transform(dm,sh)
    def test_only_the_synthetic_output_has_a_native_rate_variant(self):
        from prepare import output_rate_only
        original=(Path(os.environ['RH_CUE_MEMBER_SOURCE'])/'scripts/run_two_peer_media_lab.py').read_text()
        self.assertEqual(original,output_rate_only(original,48000))
        changed=output_rate_only(original,24000)
        self.assertEqual(original,changed.replace('sink_name=out rate=24000','sink_name=out rate=48000'))
        self.assertNotIn('sink_name=micfeed rate=24000',changed)
        with self.assertRaises(ValueError):output_rate_only(original,32000)
        with self.assertRaises(ValueError):output_rate_only(changed,24000)
