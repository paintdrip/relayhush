"""Synthetic fixture avatars only; report no images, user input, credentials or filesystem paths."""
import hashlib
import http.client
import subprocess as sp
import time
from run_sfu_loopback_lab import LabError

COLORS=((202,25,137),(16,108,235))

def owned_center(rect,window):
    x,y,w,h=rect
    if w!=h or not 16<=w<=80 or min(x,y)<0 or x+w>window[0] or y+h>window[1]:
        raise ValueError('not an owned avatar rectangle')
    return x+w//2-3,y+h//2-3


def matches(raw,color):
    return len(raw)==147 and sum(all(abs(raw[n+c]-color[c])<=16 for c in range(3)) for n in range(0,147,3))>=42


def remote_photo(actor,user_id):
    con=http.client.HTTPConnection('127.0.0.1',8080,timeout=3)
    try:
        if type(user_id) is not int or user_id<=0:raise LabError('FAIL_GPUI_AVATAR_MEMBER')
        con.request('GET',f'/api/avatars/{user_id}',headers={'Authorization':'Bearer '+actor['token']})
        res=con.getresponse()
        if res.status==404:return None
        if res.status!=200 or res.getheader('Content-Type')!='image/png':raise LabError('FAIL_GPUI_AVATAR_PRIVATE_RESPONSE')
        data=res.read(131073)
        if not data.startswith(b'\x89PNG\r\n\x1a\n') or len(data)>131072:raise LabError('FAIL_GPUI_AVATAR_PRIVATE_FORMAT')
        return hashlib.sha256(data).digest()
    finally:con.close()


def observed(gui,label,color,*,present):
    import pyatspi
    deadline=time.monotonic()+26
    while time.monotonic()<deadline:
        try:n=gui.node(label,role_type='image',timeout=.65)
        except LabError as e:
            if str(e)=='FAIL_GPUI_REQUIRED_OWNED_CONTROL':continue
            raise
        r=n.queryComponent().getExtents(pyatspi.WINDOW_COORDS)
        try:x,y=owned_center((r.x,r.y,r.width,r.height),gui.dimensions())
        except ValueError as exc:raise LabError('FAIL_GPUI_AVATAR_RECT') from exc
        proc=sp.run(['import','-silent','-window',gui.window,'-crop',f'7x7+{x}+{y}','-depth','8','rgb:-'],env=gui.env,
                    cwd=gui.root,capture_output=True,timeout=3)
        if proc.returncode or len(proc.stdout)!=147:raise LabError('FAIL_GPUI_AVATAR_OWNED_PIXELS')
        right=matches(proc.stdout,color) if present else not any(matches(proc.stdout,c) for c in COLORS)
        if right:return
        time.sleep(.15)
    raise LabError('FAIL_GPUI_AVATAR_FRIEND_ACTUAL_PIXELS_OR_FALLBACK')


def run(a,b,users,root):
    from run_native_gui_voice_lab import api
    from smoke_avatar_ux import png
    a.verify_named_capture(False);b.verify_named_capture(False)
    outsider=api('POST','/api/register',{'name':'Rowan'})
    member=users['a']['user_id']
    if remote_photo(users['b'],member) is not None:raise LabError('FAIL_GPUI_AVATAR_PREEXISTING_FIXTURE')
    print('GPUI_AVATAR_OPEN_REMOTE_CONTACTS',flush=True)
    b.press('Контакты');b.node(f'Открыть личный чат: Morgan (#{member})')
    observed(b,'Инициалы: Morgan',None,present=False)
    print('GPUI_AVATAR_INITIALS_ACTUALLY_OBSERVED_OPEN_OWN_PROFILE',flush=True)
    a.press('Мой профиль');a.node('Выбрать PNG…')
    from fixture_file_picker_portal import FixtureFileChooser
    last=None
    with FixtureFileChooser(a,root) as picker:
        picker.choose(None)
        a.node('Выбрать PNG…')
        if remote_photo(users['b'],member) is not None:raise LabError('FAIL_GPUI_AVATAR_PICKER_CANCEL_CHANGED_PHOTO')
        for i,color in enumerate(COLORS):
            # Both authored files are created locally inside this disposable root.
            fixture=root/f'owned-fixture-{i}.png';png(fixture,color)
            picker.choose(fixture)
            a.node('Сохранить фото')
            if remote_photo(users['b'],member)!=last:raise LabError('FAIL_GPUI_AVATAR_PREVIEW_UPLOADED')
            a.press('Увеличить')
            if i==1:
                a.press('Отмена')
                a.node('Выбрать PNG…')
                if remote_photo(users['b'],member)!=last:raise LabError('FAIL_GPUI_AVATAR_CROP_CANCEL_CHANGED_PHOTO')
                picker.choose(fixture)
                a.node('Сохранить фото')
            print('GPUI_AVATAR_SELECT_FIXTURE_LOCALLY_SHOW_CROP',flush=True)
            a.press('Сохранить фото')
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                received=remote_photo(users['b'],member)
                if received and received!=last:break
                time.sleep(.15)
            else:raise LabError('FAIL_GPUI_AVATAR_UPLOAD_NOT_SERVER_CONFIRMED')
            if remote_photo(outsider,member) is not None:raise LabError('FAIL_GPUI_AVATAR_OUTSIDER_VISIBLE')
            observed(b,'Аватар: Morgan',color,present=True)
            last=received
            print(('GPUI_AVATAR_NEW_FRIEND_PIXELS' if i==0 else 'GPUI_AVATAR_REPLACED_FRIEND_PIXELS')+
                  '_SEPARATE_AUTHENTICATED_WINDOW_OUTSIDER_DENIED',flush=True)
    a.press('Удалить фото')
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        if remote_photo(users['b'],member) is None:break
        time.sleep(.15)
    else:raise LabError('FAIL_GPUI_AVATAR_REMOVAL_NOT_CONFIRMED')
    observed(b,'Инициалы: Morgan',None,present=False)
    a.verify_named_capture(False);b.verify_named_capture(False)
    print('GPUI_AVATAR_DELETED_CACHED_FRIEND_PIXELS_GONE_INITIALS_RESTORED',flush=True)

    a.press('Отображаемое имя',editable=True)
    a.clipboard_once('Morgan Rose',lambda:a.command('xdotool','key','ctrl+a','ctrl+v'))
    a.press('Сохранить имя');a.clipboard('')
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        profile=api('GET','/api/me',token=users['a']['token'])
        if profile.get('name')=='Morgan Rose' and profile.get('user_id')==member:break
        time.sleep(.15)
    else:raise LabError('FAIL_GPUI_PROFILE_RENAME_NOT_CONFIRMED')
    b.node(f'Открыть личный чат: Morgan Rose (#{member})',timeout=24)
    print('GPUI_PROFILE_NAME_UPDATED_SAME_MEMBER',flush=True)
