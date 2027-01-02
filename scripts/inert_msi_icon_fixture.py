#!/usr/bin/env python3
"""Inert native MSI relational fixture: no product, no installation action."""
import ctypes as C
import hashlib
import re
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

PROGRESS = ('setup', 'setup')


def bounded_failure(case, phase, exc):
    case = case if case in {'exact', 'same_size_swap', 'wrong_property', 'second_stream'} else 'setup'
    phase = phase if phase in {'create', 'readback', 'independent', 'product'} else 'setup'
    match = re.fullmatch(r'MSI database API error ([0-9]{1,10})', str(exc))
    code = match.group(1) if match else 'none'
    return f'INERT_MSI_ICON_FIXTURE_FAILED case={case} phase={phase} api={code}'


ICON = 'Relayhush.ico'
TABLES = {'Icon', 'Property'}
CREATE = (
    'CREATE TABLE `Icon` (`Name` CHAR(72) NOT NULL, `Data` OBJECT NOT NULL PRIMARY KEY `Name`)',
    'CREATE TABLE `Property` (`Property` CHAR(72) NOT NULL, `Value` LONGCHAR NOT NULL PRIMARY KEY `Property`)',
)
INSERT_ICON = 'INSERT INTO `Icon` (`Name`, `Data`) VALUES (?, ?)'
INSERT_PROPERTY = 'INSERT INTO `Property` (`Property`, `Value`) VALUES (?, ?)'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source_icon():
    data = (Path(__file__).resolve().parents[1] / 'crates/desktop/assets/relayhush.ico').read_bytes()
    require(len(data) == 61105 and hashlib.sha256(data).hexdigest() ==
            '476be866f97eda4578f5f3259f3e76eaa3e2f9c2bfdd4ffd01fded70fe6b837a', 'fixture ICO mismatch')
    return data


@dataclass(frozen=True)
class Case:
    name: str
    property_value: str
    rows: tuple
    accepted: bool


def cases(data):
    swapped = data[:-1] + bytes([data[-1] ^ 1])
    rows = ((ICON, data),)
    return (
        Case('exact', ICON, rows, True),
        Case('same_size_swap', ICON, ((ICON, swapped),), False),
        Case('wrong_property', 'Missing.ico', rows, False),
        Case('second_stream', ICON, rows + (('Unexpected.ico', swapped),), False),
    )


def require_windows(platform):
    require(platform == 'win32', 'Windows Installer API requires Windows')


class DatabaseAPI:
    """Only authoring/query API functions; no product execution entrypoint."""
    def __init__(self):
        require_windows(sys.platform)
        api = C.WinDLL('msi.dll')
        U, W, P = C.c_uint, C.c_wchar_p, C.POINTER(C.c_uint)
        signatures = {
            'MsiOpenDatabaseW': [W, C.c_void_p, P],
            'MsiCloseHandle': [U],
            'MsiDatabaseOpenViewW': [U, W, P],
            'MsiViewExecute': [U, U],
            'MsiViewClose': [U],
            'MsiViewFetch': [U, P],
            'MsiCreateRecord': [U],
            'MsiRecordSetStringW': [U, U, W],
            'MsiRecordSetStreamW': [U, U, W],
            'MsiRecordGetStringW': [U, U, W, P],
            'MsiRecordReadStream': [U, U, C.c_void_p, P],
            'MsiDatabaseCommit': [U],
        }
        for name, args in signatures.items():
            fn = getattr(api, name)
            fn.argtypes, fn.restype = args, U
            setattr(self, name, fn)

    @staticmethod
    def check(code):
        require(code == 0, f'MSI database API error {code}')

    @contextmanager
    def database(self, path, create=False):
        h = C.c_uint()
        self.check(self.MsiOpenDatabaseW(str(path), 3 if create else None, C.byref(h)))
        try:
            yield h
        finally:
            self.check(self.MsiCloseHandle(h))

    @contextmanager
    def view(self, db, sql):
        h = C.c_uint()
        self.check(self.MsiDatabaseOpenViewW(db, sql, C.byref(h)))
        try:
            yield h
        finally:
            try:
                self.check(self.MsiViewClose(h))
            finally:
                self.check(self.MsiCloseHandle(h))

    def insert(self, db, sql, first, second, *, stream=False):
        record = self.MsiCreateRecord(2)
        require(record != 0, 'MSI record allocation failed')
        try:
            self.check(self.MsiRecordSetStringW(record, 1, first))
            setter = self.MsiRecordSetStreamW if stream else self.MsiRecordSetStringW
            self.check(setter(record, 2, str(second)))
            with self.view(db, sql) as view:
                self.check(self.MsiViewExecute(view, record))
        finally:
            self.check(self.MsiCloseHandle(record))

    def create(self, path, case):
        require(not path.exists(), 'fixture database must be fresh')
        with self.database(path, create=True) as db:
            for sql in CREATE:
                with self.view(db, sql) as view:
                    self.check(self.MsiViewExecute(view, 0))
            self.insert(db, INSERT_PROPERTY, 'ARPPRODUCTICON', case.property_value)
            for index, (name, data) in enumerate(case.rows):
                content = path.parent / f'icon-{index}.dat'
                with content.open('xb') as f:
                    f.write(data)
                self.insert(db, INSERT_ICON, name, content, stream=True)
            self.check(self.MsiDatabaseCommit(db))

    def rows(self, db, sql, columns, stream=False):
        with self.view(db, sql) as view:
            self.check(self.MsiViewExecute(view, 0))
            result = []
            while True:
                record = C.c_uint()
                code = self.MsiViewFetch(view, C.byref(record))
                if code == 259:
                    break
                self.check(code)
                try:
                    row = []
                    for i in range(1, columns + 1):
                        text = C.create_unicode_buffer(256)
                        length = C.c_uint(256)
                        self.check(self.MsiRecordGetStringW(record, i, text, C.byref(length)))
                        row.append(text.value)
                    if stream:
                        digest = hashlib.sha256()
                        size = 0
                        while True:
                            block = C.create_string_buffer(4096)
                            n = C.c_uint(len(block))
                            self.check(self.MsiRecordReadStream(record, columns + 1, block, C.byref(n)))
                            if not n.value:
                                break
                            size += n.value
                            require(size <= 1024 * 1024, 'fixture stream too large')
                            digest.update(block.raw[:n.value])
                        row.append({'size': size, 'sha256': digest.hexdigest()})
                    result.append(row)
                    require(len(result) <= 8, 'fixture row bound')
                finally:
                    self.check(self.MsiCloseHandle(record))
            return result

    def inspect(self, path):
        with self.database(path) as db:
            tables = {r[0] for r in self.rows(db, 'SELECT `Name` FROM `_Tables`', 1)}
            require(tables == TABLES, 'fixture unexpected schema')
            properties = dict(self.rows(db, 'SELECT `Property`, `Value` FROM `Property`', 2))
            icons = dict(self.rows(db, 'SELECT `Name`, `Data` FROM `Icon`', 1, stream=True))
        return {'properties': properties, 'icon_streams': icons, 'tables': sorted(tables)}


def expected_stream(data):
    return {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def verify_icon(data, expected):
    require(data['properties'].get('ARPPRODUCTICON') == ICON, 'wrong ARPPRODUCTICON')
    require(data['icon_streams'] == {ICON: expected_stream(expected)}, 'wrong exact Icon stream')


def run(product_inspector=None):
    global PROGRESS
    expected = source_icon()
    api = DatabaseAPI()
    with tempfile.TemporaryDirectory(prefix='inert-icon-db-') as name:
        for case in cases(expected):
            directory = Path(name) / case.name
            directory.mkdir()
            path = directory / 'fixture.db'
            PROGRESS = (case.name, 'create')
            api.create(path, case)
            PROGRESS = (case.name, 'readback')
            observed = api.inspect(path)
            require(observed['properties'] == {'ARPPRODUCTICON': case.property_value}, 'fixture property roundtrip')
            require(observed['icon_streams'] == {key: expected_stream(data) for key, data in case.rows}, 'fixture stream roundtrip')
            PROGRESS = (case.name, 'independent')
            try:
                verify_icon(observed, expected)
            except ValueError:
                require(not case.accepted, 'positive fixture rejected')
            else:
                require(case.accepted, 'negative fixture accepted')
            if product_inspector is not None:
                PROGRESS = (case.name, 'product')
                actual = product_inspector.inspect_icon_only(path)
                require(actual == observed, 'production and independent readback differ')
                try:
                    product_inspector.verify_v021_icon(actual)
                except ValueError:
                    require(not case.accepted, 'production positive fixture rejected')
                else:
                    require(case.accepted, 'production negative fixture accepted')
            print('INERT_MSI_ICON_FIXTURE_' + case.name.upper() + '_PASS')
    print('INERT_MSI_ICON_READBACK_ONLY_PASS_NO_PACKAGE_OR_INSTALL')
    if product_inspector is not None:
        print('INERT_MSI_ICON_V021_INSPECTOR_MATCH_PASS')


def main(argv):
    if argv not in (['--actual-windows-inert-db'], ['--actual-windows-inert-db', '--verify-v021-inspector']):
        print('Explicit --actual-windows-inert-db required', file=sys.stderr)
        return 2
    require_windows(sys.platform)
    inspector = None
    if '--verify-v021-inspector' in argv:
        import inspect_member_msi as inspector
        require(callable(getattr(inspector, 'inspect_icon_only', None)) and
                callable(getattr(inspector, 'verify_v021_icon', None)), 'versioned product inspector absent')
    run(inspector)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError) as exc:
        print(bounded_failure(*PROGRESS, exc), file=sys.stderr)
        sys.exit(1)
