import unittest
from gui_mix_signal import trace

class GeneratedReference(unittest.TestCase):
    def test_silent_step_cannot_hide_a_spur_or_use_a_real_source(self):
        from gui_tone_transfer_control import stimulus
        full=stimulus({700:100,900:40,1300:0})*10
        self.assertEqual(len(full),96000)
        self.assertTrue(all(3090<v<3110 for v in trace(full,700)))
        self.assertTrue(all(1230<v<1250 for v in trace(full,900)))
        self.assertTrue(all(v<1 for v in trace(full,1300)))
        self.assertEqual(stimulus({400:0}),bytes(9600))
        for bad in ({400:101},{441:50},{400:True}):
            with self.assertRaises(ValueError):stimulus(bad)

    def test_only_a_flushed_pipe_of_an_already_stopped_owned_player_is_ignored(self):
        import errno,subprocess,sys,threading
        from gui_tone_transfer_control import finish_player
        done=threading.Thread(target=lambda:None);done.start();done.join()
        # Establish the kernel/CRT's actual failure on a separately reaped control. Windows
        # can use EINVAL rather than EPIPE. Only the latter is ignorable in the Linux lab.
        def reaped():
            child=subprocess.Popen([sys.executable,'-c','pass'],stdin=subprocess.PIPE)
            child.stdin.write(b'x');child.wait(timeout=5)
            return child
        control=reaped()
        with self.assertRaises(OSError) as observed:control.stdin.close()
        self.assertTrue(control.stdin.closed)
        child=reaped()
        if isinstance(observed.exception,BrokenPipeError):
            finish_player(done,child)
        else:
            self.assertEqual((sys.platform,observed.exception.errno),('win32',errno.EINVAL))
            with self.assertRaises(OSError) as reported:finish_player(done,child)
            self.assertEqual(reported.exception.errno,errno.EINVAL)
        self.assertTrue(child.stdin.closed)
        class Invalid:
            def close(self):raise OSError(errno.EINVAL,'not an exempt error')
        class InvalidFlush:
            stdin=Invalid()
            def poll(self):return 0
        with self.assertRaises(OSError) as invalid:finish_player(done,InvalidFlush())
        self.assertEqual(invalid.exception.errno,errno.EINVAL)
        class Broken:
            def close(self): raise PermissionError('different error remains a real failure')
        class Stopped:
            stdin=Broken()
            def poll(self):return 0
        with self.assertRaises(PermissionError):finish_player(done,Stopped())
        class Live(Stopped):
            def poll(self):return None
        with self.assertRaisesRegex(Exception,'FAIL_PRIVATE_TONE_PLAYER_TEARDOWN'):finish_player(done,Live())

    def test_writer_cannot_hide_active_broken_pipe_or_unrelated_teardown_io_error(self):
        from gui_tone_transfer_control import writer_failed
        self.assertTrue(writer_failed(BrokenPipeError(),False))
        self.assertFalse(writer_failed(BrokenPipeError(),True))
        self.assertTrue(writer_failed(PermissionError(),False))
        self.assertTrue(writer_failed(PermissionError(),True))
