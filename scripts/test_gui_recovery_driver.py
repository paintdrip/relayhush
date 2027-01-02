"""Deterministic regressions for the owned GPUI recovery fixture, no X server or secrets."""
import ast
import itertools
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE=Path(__file__).parent
ADVANCED='Адрес сервера или приглашение'
LEGACY='Ссылка-приглашение'

class LabError(RuntimeError): pass

class FakeGui:
    role='a'
    def __init__(self, advanced=True, failure=None):
        self.advanced=advanced; self.failure=failure; self.events=[]; self.field=''; self.selection=''
    def node(self,key,**kwargs):
        self.events.append(('node',key))
        if key==ADVANCED and self.failure: raise LabError(self.failure)
        if key==ADVANCED and not self.advanced: raise LabError('FAIL_GPUI_REQUIRED_OWNED_CONTROL')
        return object()
    def press(self,key,**kwargs):
        self.events.append(('press',key));return self.node(key,**kwargs)
    def clipboard(self,value):
        # Never put clipboard contents in events or failures.
        self.selection=value;self.events.append(('clipboard',))
    def clipboard_once(self,value,consume):
        self.clipboard(value); self.events.append(('transfer_ready',)); consume(); self.events.append(('transfer_complete',))
    def command(self,*args,**kwargs):
        if args[:2]==('xdotool','key'):
            if args[-1]=='ctrl+v':self.field=self.selection;self.events.append(('paste',))
            if args[-1]=='ctrl+c':self.selection=self.field;self.events.append(('copy',))
        if args[:2]==('xclip','-o'):return self.selection
        return ''

def login_method():
    """Compile only the actual fixture method, excluding pyatspi and host-side imports."""
    tree=ast.parse((HERE/'gpui_fixture_controls.py').read_text(encoding='utf-8'))
    gui=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='GpuiGui')
    fn=next(n for n in gui.body if isinstance(n,ast.FunctionDef) and n.name=='login')
    clock=itertools.count();namespace={'LabError':LabError,'time':SimpleNamespace(monotonic=lambda:next(clock)*.25,sleep=lambda _:None),'print':lambda *a,**k:None}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'fixture-login','exec'),namespace)
    return namespace['login']

class RecoveryDriver(unittest.TestCase):
    def test_active_advanced_field_and_each_transfer_complete_before_replacing_clipboard(self):
        gui=FakeGui(); login_method()(gui,{'token':'synthetic-test-value'})
        self.assertIn(('press',ADVANCED),gui.events)
        self.assertNotIn(('press',LEGACY),gui.events)
        first=gui.events.index(('paste',));after=gui.events.index(('transfer_complete',),first)
        copied=gui.events.index(('copy',),after)
        self.assertLess(after,copied)
        self.assertEqual(gui.events.count(('transfer_complete',)),2)
        self.assertLess(gui.events.index(('press','Войти с ключом из буфера')),len(gui.events)-1)
    def test_legacy_fixture_is_selected_only_if_advanced_label_missing(self):
        gui=FakeGui(advanced=False); login_method()(gui,{'token':'synthetic-test-value'})
        self.assertIn(('node',ADVANCED),gui.events)
        self.assertIn(('press',LEGACY),gui.events)
        self.assertIn(('node','Войти с ключом из буфера'),gui.events)
        self.assertLess(gui.events.index(('node','Войти с ключом из буфера')),gui.events.index(('press',LEGACY)))
    def test_ambiguity_or_native_exit_does_not_fall_back_to_legacy(self):
        gui=FakeGui(failure='FAIL_GPUI_AMBIGUOUS_CONTROL')
        with self.assertRaisesRegex(LabError,'FAIL_GPUI_AMBIGUOUS_CONTROL'):
            login_method()(gui,{'token':'synthetic-test-value'})
        self.assertNotIn(('press',LEGACY),gui.events)
    def test_an_origin_not_actually_copied_back_never_reaches_recovery_key(self):
        class WrongCopy(FakeGui):
            def command(self,*args,**kwargs):
                if args[:2]==('xdotool','key') and args[-1]=='ctrl+c':
                    self.selection='wrong-copy';self.events.append(('copy',));return ''
                return super().command(*args,**kwargs)
        gui=WrongCopy()
        with self.assertRaisesRegex(LabError,'FAIL_GPUI_RECOVERY_ORIGIN_INPUT'):
            login_method()(gui,{'token':'synthetic-test-value'})
        self.assertEqual(gui.events.count(('transfer_complete',)),1)
        self.assertNotIn(('press','Войти с ключом из буфера'),gui.events)
    def test_both_fixture_constructors_reach_owned_window_setup_and_panic_handler_is_read_only(self):
        for name in ['run_native_gui_voice_lab.py','run_native_gui_mix_lab.py']:
            tree=ast.parse((HERE/name).read_text(encoding='utf-8'))
            gui=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Gui')
            init=next(n for n in gui.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
            self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='configure_owned_window' for n in ast.walk(init)),name)
            crash=next((n for n in gui.body if isinstance(n,ast.FunctionDef) and n.name=='crash_receipt'),None)
            if crash:self.assertFalse(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='command' for n in ast.walk(crash)))

class TransferHelpers(unittest.TestCase):
    def test_fragmented_readiness_then_consumed_transfer_only(self):
        import io
        from gui_recovery_transfer import transfer_once
        events=[]
        class Pipe(io.BytesIO):
            def fileno(self):return 7
        class Proc:
            def __init__(self):self.stdin=Pipe();self.stderr=Pipe();self.code=None
            def wait(self,timeout):events.append('wait');self.code=0;return 0
            def poll(self):return self.code
            def terminate(self):events.append('terminate');self.code=1
        p=Proc();chunks=iter([b'Waiting for one ',b'selection request.'])
        def spawn(args,**kw):
            self.assertIn('-loops',args);self.assertEqual(args[args.index('-loops')+1],'1');self.assertIn('-quiet',args)
            events.append('spawn');return p
        def read(fd,count):events.append('read');return next(chunks)
        transfer_once('synthetic-fixture',lambda:events.append('consume'),{},HERE,LabError,spawn=spawn,
                      wait_readable=lambda *a:([p.stderr],[],[]),read=read,clock=lambda:0.)
        self.assertEqual(events,['spawn','read','read','consume','wait'])
        self.assertTrue(p.stderr.closed)
    def test_missing_readiness_is_bounded_and_never_acts(self):
        import io
        from gui_recovery_transfer import transfer_once
        events=[]
        class Proc:
            stdin=io.BytesIO();stderr=io.BytesIO();code=None
            def poll(self):return self.code
            def terminate(self):events.append('terminate');self.code=1
            def wait(self,timeout):events.append('wait');return self.code
        p=Proc()
        with self.assertRaisesRegex(LabError,'FAIL_GPUI_FIXTURE_CLIPBOARD_OWNER_READY'):
            transfer_once('synthetic-fixture',lambda:events.append('consume'),{},HERE,LabError,spawn=lambda *a,**k:p,
                          wait_readable=lambda *a:([],[],[]),clock=lambda:0.)
        self.assertEqual(events,['terminate','wait']);self.assertTrue(p.stderr.closed)
    def test_transfer_timeout_does_not_report_success_or_retain_owner(self):
        import io,subprocess
        from gui_recovery_transfer import transfer_once
        events=[]
        class Pipe(io.BytesIO):
            def fileno(self):return 8
        class Proc:
            stdin=Pipe();stderr=Pipe();code=None
            def poll(self):return self.code
            def terminate(self):events.append('terminate');self.code=1
            def wait(self,timeout):
                events.append('wait')
                if self.code is None:raise subprocess.TimeoutExpired(['xclip'],timeout)
                return self.code
        p=Proc()
        with self.assertRaisesRegex(LabError,'FAIL_GPUI_FIXTURE_CLIPBOARD_TRANSFER'):
            transfer_once('synthetic-fixture',lambda:events.append('consume'),{},HERE,LabError,spawn=lambda *a,**k:p,
                          wait_readable=lambda *a:([p.stderr],[],[]),read=lambda *_:b'Waiting for one selection request.',clock=lambda:0.)
        self.assertEqual(events,['consume','wait','terminate','wait']);self.assertTrue(p.stderr.closed)
    def test_wrong_window_owner_cannot_be_focused_or_moved(self):
        from gui_owned_window import configure_owned_window
        calls=[]
        def command(*args):calls.append(args);return '99'
        with self.assertRaisesRegex(LabError,'FAIL_GUI_PRIVATE_WINDOW_OWNER'):
            configure_owned_window(command,'7',42,LabError,sleep=lambda _:None)
        self.assertEqual(calls,[('xdotool','getwindowpid','7')])
    def test_owned_window_setup_reaches_geometry_and_confirmed_focus(self):
        from gui_owned_window import configure_owned_window
        calls=[]
        def command(*args):
            calls.append(args)
            if args[1]=='getwindowpid':return '42'
            if args[1]=='getwindowfocus':return '7'
            return ''
        configure_owned_window(command,'7',42,LabError,sleep=lambda _:calls.append(('settle',)))
        self.assertEqual([x[1] for x in calls if x[0]=='xdotool'],['getwindowpid','windowmove','windowsize','windowfocus','getwindowfocus'])
        self.assertEqual(calls[-1],('settle',))
