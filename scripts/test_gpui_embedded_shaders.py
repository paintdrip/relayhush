"""Private redistributable-source diagnostics only, synthetic PE tables, never run PE files."""
import struct
import unittest
from gpui_embedded_shaders import verify, NAMES

def shaders():
    out={}
    for i,name in enumerate(NAMES):
        chunk=b'SHDR'+struct.pack('<I',4)+bytes((i+1,))*4
        raw=b'DXBC'+bytes(16)+struct.pack('<IIII',1,36+len(chunk),1,36)+chunk
        out[name]=raw
    return out

def image(payload,flags=0x40000040):
    raw=bytearray(512);raw[:2]=b'MZ';struct.pack_into('<I',raw,60,128)
    raw[128:132]=b'PE\x00\x00';struct.pack_into('<HH',raw,132,0x8664,1);struct.pack_into('<H',raw,148,240)
    struct.pack_into('<H',raw,152,0x20b);row=392;raw[row:row+8]=b'.rdata\x00\x00'
    struct.pack_into('<I',raw,row+8,len(payload));struct.pack_into('<II',raw,row+16,len(payload),512);struct.pack_into('<I',raw,row+36,flags)
    return bytes(raw)+payload

class EmbeddedGpuSource(unittest.TestCase):
    def test_exact_sources_and_mapped_data_only(self):
        items=shaders();data=b''.join(items.values());e=verify(image(data),items)
        self.assertEqual(len(e['objects']),16);self.assertEqual(e['unique_objects'],16)
        with self.assertRaisesRegex(ValueError,'mapped readonly'):verify(image(b'-')+data,items)
        with self.assertRaisesRegex(ValueError,'readonly'):verify(image(data,0xc0000040),items)
        other=dict(items);other[next(iter(other))]=b''
        with self.assertRaisesRegex(ValueError,'DXBC'):verify(image(data),other)
        with self.assertRaisesRegex(ValueError,'16 expected'):verify(image(data),dict(list(items.items())[:-1]))

    def test_release_named_equivalence_keeps_every_exact_object_and_stage(self):
        from gpui_embedded_shaders import bind_receipt
        from shader_compiler_binding import compare_output_rows
        items=shaders()
        a,b=sorted(n for n in items if n.endswith('_vs.cso'))[:2]
        same={**items,b:items[a]}
        observed=verify(image(b''.join(same.values())),same,'release')
        self.assertEqual(len(observed['objects']),16)
        self.assertEqual(observed['unique_objects'],15)
        self.assertEqual(observed['duplicate_groups'],[[a,b]])
        held={'size':observed['executable_size'],'sha256':observed['executable_sha256']}
        bind_receipt(observed,observed,held)
        compare_output_rows(observed['objects'],list(reversed(observed['objects'])))
        with self.assertRaises(ValueError):
            compare_output_rows(observed['objects'],observed['objects'][:-1])
        with self.assertRaises(ValueError):
            bind_receipt(dict(observed,duplicate_groups=[]),observed,held)
        ps=next(n for n in items if n.endswith('_ps.cso'))
        mixed={**same,ps:items[a]}
        with self.assertRaisesRegex(ValueError,'crosses compiler stages'):
            verify(image(b''.join(mixed.values())),mixed,'release')
        with self.assertRaisesRegex(ValueError,'mapped readonly'):
            verify(image(b'x'),same,'release')
        with self.assertRaisesRegex(ValueError,'distinct'):
            verify(image(b''.join(same.values())),same,'debug')

    def test_duplicate_build_object_or_unbound_later_report_refused(self):
        import copy
        from gpui_embedded_shaders import bind_receipt
        items=shaders();a,b=sorted(items)[:2];dup={**items,b:items[a]}
        with self.assertRaisesRegex(ValueError,'distinct'):verify(image(b''.join(dup.values())),dup)
        observed=verify(image(b''.join(items.values())),items)
        held={'size':observed['executable_size'],'sha256':observed['executable_sha256']};bind_receipt(observed,observed,held)
        for modify in (lambda p:p.update(executable_sha256='0'*64),lambda p:p['objects'][0].update(size=999),
                       lambda p:p.update(unique_objects=15),lambda p:p.pop('scope')):
            changed=copy.deepcopy(observed);modify(changed)
            with self.assertRaises(ValueError):bind_receipt(changed,observed,held)
        with self.assertRaises(ValueError):bind_receipt(observed,observed,{**held,'sha256':'0'*64})
