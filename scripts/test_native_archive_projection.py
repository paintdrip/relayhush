import hashlib,json,struct,tempfile,unittest
from pathlib import Path
from test_msvc_archive_identity import ar_record
from final_native_review_rendezvous import native_members,source_bound_bundle_facts,RendezvousError
import native_archive_projection as projection


def qualified_archive(names,bodies):
    n=len(names);long_table=b'';objects=[]
    for name,body in zip(names,bodies):
        objects.append(ar_record('/'+str(len(long_table)),body));long_table+=name.encode()+b'\0'
    longnames=ar_record('//',long_table);first=ar_record('/',struct.pack('>I',0))
    labels=b''.join(('fixture'+str(i)).encode()+b'\0' for i in range(n))
    def directory(offsets):return ar_record('/',struct.pack('<I',n)+struct.pack('<'+'I'*n,*offsets)+struct.pack('<I',n)+struct.pack('<'+'H'*n,*range(1,n+1))+labels)
    empty=directory([0]*n);pos=8+len(first)+len(empty)+len(longnames);offsets=[]
    for obj in objects:offsets.append(pos);pos+=len(obj)
    return b'!<arch>\n'+first+directory(offsets)+longnames+b''.join(objects)


class NativeArchiveProjectionTests(unittest.TestCase):
    def fixture(self,root):
        source=root/'sdk/webrtc-sys/libwebrtc/src';out=source/'out-rh-nf';out.mkdir(parents=True)
        (root/'evidence').mkdir();(root/'custom-sdk/lib').mkdir(parents=True)
        names=['obj/first/duplicate.obj','obj/second/duplicate.obj','obj/generated/fixture.o'];bodies=[b'one',b'two',b'generated']
        inputs=['first/source.cc','second/source.cc','out-rh-nf/gen/fixture.asm'];rules=['cxx','cxx','asm']
        for name,body,inp in zip(names,bodies,inputs):
            target=out/name;target.parent.mkdir(parents=True);target.write_bytes(body)
            src=source/inp;src.parent.mkdir(parents=True,exist_ok=True);src.write_bytes(inp.encode())
        ninja=out/'objects.ninja';ninja.write_text(''.join(f'build {name}: {rule} ../{inp}\n' for name,rule,inp in zip(names,rules,inputs)))
        raw=qualified_archive(names,bodies);(root/'custom-sdk/lib/webrtc.lib').write_bytes(raw);(out/'obj/webrtc.lib').write_bytes(raw)
        (root/'evidence/archive_members.stdout').write_text('\n'.join(names)+'\n')
        return out,ninja,names,bodies
    def test_exact_qualified_members_preserve_ordinals_and_distinguish_duplicate_basename(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();out,ninja,names,bodies=self.fixture(root)
            result=native_members(root)
            self.assertEqual(result['redacted_count'],0)
            self.assertTrue(result['complete'])
            self.assertEqual([x['normalized_name'] for x in result['rows']],names)
            self.assertEqual([x['ordinal'] for x in result['rows']],[0,1,2])
            self.assertEqual([x['object']['sha256'] for x in result['rows']],[hashlib.sha256(b).hexdigest() for b in bodies])
            self.assertEqual([x['origins'] for x in result['rows']],[['first/source.cc'],['second/source.cc'],['out-rh-nf/gen/fixture.asm']])
            import copy
            for key,replacement in [('normalized_name','obj/other/duplicate.obj'),('raw_name_sha256','0'*64),('ordinal',1)]:
                bad=copy.deepcopy(result);bad['rows'][0][key]=replacement
                with self.assertRaises(projection.ProjectionError):projection.validate(bad)
    def test_wrong_object_duplicate_rule_and_listing_path_cannot_be_complete(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();out,ninja,names,bodies=self.fixture(root);old=ninja.read_text()
            (out/names[0]).write_bytes(b'wrong');self.assertFalse(native_members(root)['complete'])
            (out/names[0]).write_bytes(bodies[0]);ninja.write_text(old+old.splitlines()[0]+'\n');self.assertFalse(native_members(root)['complete'])
            ninja.write_text(old);(root/'evidence/archive_members.stdout').write_text('\n'.join([names[0],names[0],names[2]])+'\n');self.assertFalse(native_members(root)['complete'])
            (root/'evidence/archive_members.stdout').write_text('\n'.join([names[0],'../private/duplicate.obj',names[2]])+'\n');result=native_members(root);self.assertFalse(result['complete']);self.assertNotIn('../private',json.dumps(result))

    def test_exact_source_bound_public_member_ordinal_and_hash(self):
        with tempfile.TemporaryDirectory() as name:
            evidence=Path(name).resolve();qualified='obj/pc/codec_vendor/codec_vendor.obj';member='codec_vendor.obj';digest=hashlib.sha256(b'object').hexdigest();raw=hashlib.sha256(qualified.encode()).hexdigest()
            row={'member':member,'origin':'pc/codec_vendor.cc','gn_object':qualified,'sdk_member':qualified,'bundle_member':qualified,'sdk_ordinal':0,'bundle_ordinal':1,'sdk_raw_name_sha256':raw,'bundle_raw_name_sha256':raw,'sha256':digest,'bytes':6}
            archive={'rows':[{'redacted':False,'member':member,'normalized_name':qualified,'raw_name_sha256':raw,'object':{'size':6,'sha256':digest},'origins':['pc/codec_vendor.cc']}]}
            path=evidence/'final_evidence_screen.stdout';path.write_text('NOFFMPEG_SOURCE_BOUND_BUNDLE_MEMBER '+json.dumps(row)+'\n')
            self.assertEqual(source_bound_bundle_facts(evidence,archive),{member:row})
            for k,v in [('sdk_ordinal',1),('sha256','0'*64),('origin','pc/typed_codec_vendor.cc'),('sdk_raw_name_sha256','0'*64),('sdk_member','obj/other/codec_vendor.obj')]:
                path.write_text('NOFFMPEG_SOURCE_BOUND_BUNDLE_MEMBER '+json.dumps(dict(row,**{k:v}))+'\n')
                with self.assertRaises(RendezvousError):source_bound_bundle_facts(evidence,archive)
