import hashlib
import struct
import unittest

import msvc_archive_identity as identity


def ar_record(name,body):
    header=(name.encode('ascii').ljust(16)+b'0'.ljust(12)+b' '.ljust(6)+b' '.ljust(6)+
            b'0'.ljust(8)+str(len(body)).encode('ascii').ljust(10)+b'`\n')
    return header+body+(b'\n' if len(body)%2 else b'')


def duplicate_archive(first,second):
    linker1=ar_record('/',struct.pack('>I',0))
    placeholder=ar_record('/',struct.pack('<I2II2H',2,0,0,2,1,2)+b'first\0second\0')
    offset1=8+len(linker1)+len(placeholder)
    member1=ar_record('duplicate.obj/',first)
    offset2=offset1+len(member1)
    linker2=ar_record('/',struct.pack('<I2II2H',2,offset1,offset2,2,1,2)+b'first\0second\0')
    return b'!<arch>\n'+linker1+linker2+member1+ar_record('duplicate.obj/',second)


class SameArchiveDuplicateTests(unittest.TestCase):
    def test_exact_duplicate_candidates_and_ms_linker_directory(self):
        raw=duplicate_archive(b'one',b'two')
        map_text=' 0001:00000000 first 0000000000000000 f libcmt:duplicate.obj\n 0001:00000001 second 0000000000000001 f libcmt:duplicate.obj'
        group=identity.duplicate_group(raw,['duplicate.obj','duplicate.obj'],'libcmt','duplicate.obj',map_text)
        self.assertEqual(group['resolution'],'map-symbol-directory-membership')
        self.assertEqual(group['selected_archive_indices'],[0,1])
        self.assertEqual(group['unresolved_map_symbol_count'],0)
        self.assertEqual([x['object']['sha256'] for x in group['candidates']],
                         [hashlib.sha256(b'one').hexdigest(),hashlib.sha256(b'two').hexdigest()])
        self.assertNotIn("'first'",str(group))
        self.assertNotIn("'second'",str(group))

    def test_identical_and_distinct_unresolved_are_not_false_single_identity(self):
        text=' 0001:00000000 unknown 0000000000000000 f libcmt:duplicate.obj'
        for first,second,expected in [(b'same',b'same','identical-object-bytes'),
                                      (b'one',b'two','distinct-same-archive-candidates-review-required')]:
            group=identity.duplicate_group(duplicate_archive(first,second),['duplicate.obj']*2,'libcmt','duplicate.obj',text)
            self.assertEqual(group['resolution'],expected)
            self.assertEqual(len(group['candidates']),2)
            self.assertEqual(group['unresolved_map_symbol_count'],1 if first!=second else 1)

    def test_coff_longnames_and_dictionary_offsets_are_exact(self):
        names=[r'C:\vendor\one\duplicate.obj',r'C:\vendor\two\duplicate.obj']
        encoded=[name.encode('ascii')+b'\0' for name in names]
        longnames=ar_record('//',b''.join(encoded))
        first_dir=ar_record('/',struct.pack('>I',0))
        placeholder=ar_record('/',struct.pack('<I2II2H',2,0,0,2,1,2)+b'first\0second\0')
        offset1=8+len(first_dir)+len(placeholder)+len(longnames)
        first_object=ar_record('/0',b'one')
        offset2=offset1+len(first_object)
        second_dir=ar_record('/',struct.pack('<I2II2H',2,offset1,offset2,2,1,2)+b'first\0second\0')
        raw=b'!<arch>\n'+first_dir+second_dir+longnames+first_object+ar_record('/'+str(len(encoded[0])),b'two')
        map_text='0001:00000000 first 0000000000000000 f libcmt:duplicate.obj'
        group=identity.duplicate_group(raw,names,'libcmt','duplicate.obj',map_text)
        self.assertEqual(group['selected_archive_indices'],[0])
        self.assertNotEqual(group['candidates'][0]['original_name_sha256'],group['candidates'][1]['original_name_sha256'])
        self.assertNotIn('vendor',str(group))

    def test_original_archive_and_listing_must_agree(self):
        raw=duplicate_archive(b'one',b'two')
        with self.assertRaises(identity.ArchiveIdentityError):
            identity.duplicate_group(raw,['duplicate.obj','different.obj'],'libcmt','duplicate.obj','')
        with self.assertRaises(identity.ArchiveIdentityError):
            identity.duplicate_group(raw[:-1],['duplicate.obj']*2,'libcmt','duplicate.obj','')
