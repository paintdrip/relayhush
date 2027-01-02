"""Private fixture-only file chooser transport, never installed in the app.
Exercises the actual GPUI XDG portal request/response path. The in-app crop,
confirm, cancellation, and network operations remain ordinary visible controls.
"""
from pathlib import Path
from queue import Queue, Empty
from threading import Event, Thread
from run_sfu_loopback_lab import LabError

NAME = 'org.freedesktop.portal.Desktop'
PATH = '/org/freedesktop/portal/desktop'
XML = '''<node><interface name="org.freedesktop.portal.FileChooser">
<property name="version" type="u" access="read"/>
<method name="OpenFile"><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="a{sv}" direction="in"/>
<arg type="o" direction="out"/></method></interface></node>'''

class FixtureFileChooser:
    def __init__(self, gui, root):
        self.gui = gui
        self.root = Path(root).resolve()
        self.pending = Queue(maxsize=1)
        self.ready = Event()
        self.done = Event()
        self.error = Event()
        self.thread = Thread(target=self._serve, daemon=True)

    def __enter__(self):
        # The fixture already created a private session bus and two isolated
        # clients. Never take the name from an existing portal.
        self.thread.start()
        if not self.ready.wait(6) or self.error.is_set():
            raise LabError('FAIL_GPUI_AVATAR_FIXTURE_PORTAL_READY')
        return self

    def choose(self, path):
        if path is not None:
            path = Path(path).resolve()
            if path.parent != self.root or not path.is_file() or path.suffix != '.png':
                raise LabError('FAIL_GPUI_AVATAR_FIXTURE_PORTAL_PATH')
        self.done.clear()
        self.pending.put_nowait(path)
        self.gui.press('Выбрать PNG…')
        if not self.done.wait(10) or self.error.is_set():
            raise LabError('FAIL_GPUI_AVATAR_FIXTURE_PORTAL_SELECTION')

    def __exit__(self, *_):
        if hasattr(self, 'loop'):
            self.loop.quit()
        self.thread.join(3)

    def _serve(self):
        try:
            from gi.repository import Gio, GLib
            conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            dbus='org.freedesktop.DBus'
            def buscall(method, args, reply):
                return conn.call_sync(dbus,'/org/freedesktop/DBus',dbus,method,args,
                                      GLib.VariantType.new(reply),Gio.DBusCallFlags.NONE,2000,None).unpack()[0]
            if buscall('RequestName',GLib.Variant('(su)',(NAME,4)),'(u)') != 1:
                raise RuntimeError('fixture portal name already owned')
            def method(_conn, sender, _path, _iface, name, args, invocation):
                try:
                    if name != 'OpenFile' or buscall('GetConnectionUnixProcessID', GLib.Variant('(s)',(sender,)),'(u)') != self.gui.proc.pid:
                        raise ValueError('not owned client')
                    _, _, opts=args.unpack()
                    if not opts.get('modal') or opts.get('multiple') or opts.get('directory'):
                        raise ValueError('not a single modal file request')
                    token=opts['handle_token']
                    if not isinstance(token,str) or not token.replace('_','').isalnum():
                        raise ValueError('invalid handle')
                    suffix=sender[1:].replace('.','_')
                    if not suffix.replace('_','').isdigit():
                        raise ValueError('invalid sender')
                    handle=f'/org/freedesktop/portal/desktop/request/{suffix}/{token}'
                    photo=self.pending.get_nowait()
                    invocation.return_value(GLib.Variant('(o)',(handle,)))
                    def respond():
                        result={} if photo is None else {'uris':GLib.Variant('as',[photo.as_uri()])}
                        conn.emit_signal(sender,handle,'org.freedesktop.portal.Request','Response',
                            GLib.Variant('(ua{sv})',(1 if photo is None else 0,result)))
                        self.done.set()
                        return False
                    GLib.timeout_add(100,respond)
                except (ValueError, KeyError, Empty, RuntimeError):
                    self.error.set()
                    self.done.set()
                    invocation.return_dbus_error('org.freedesktop.portal.Error.Failed','Fixture scope refused')
            def get_property(_c,_s,_p,_i,name):
                return GLib.Variant('u',4) if name=='version' else None
            interface=Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
            reg=conn.register_object(PATH,interface,method,get_property,None)
            self.loop=GLib.MainLoop()
            self.ready.set()
            self.loop.run()
            conn.unregister_object(reg)
            buscall('ReleaseName', GLib.Variant('(s)',(NAME,)),'(u)')
        except Exception:
            self.error.set()
            self.ready.set()
            self.done.set()
