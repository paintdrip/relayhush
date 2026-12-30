import unittest
from native_package_evidence import render_generated,sha_bytes
import reproduce_native_notice_baseline as reproduction

class HistoricalNoticeTests(unittest.TestCase):
    def test_exact_pinned_stock_source_and_explicit_full_original(self):
        stock=render_generated({'webrtc':[b'first & <asp>\n'],'libc++':[b'old original\n'],'libc++abi':[b'unrelated actual section\n'],'g722':[b'removed\n']})
        original=b'new compiler\n'
        bound={'webrtc':sha_bytes(b'first & <asp>\n'),'libc++':sha_bytes(b'old original\n'),'compiler-rt':sha_bytes(original),'g722':sha_bytes(b'removed\n')}
        p=reproduction.source_primary(stock, bound, {'compiler-rt':original,'libc++':b'old original\n'})
        self.assertEqual(p,{'webrtc':[b'first & <asp>\n'],'libc++':[b'old original\n'],'compiler-rt':[original],'g722':[b'removed\n']})
        self.assertNotIn('libc++abi',p)
        for invalid in ({'compiler-rt':b'wrong'},{'compiler-rt':original,'libc++':b'wrong'},{'compiler-rt':original,'libc++abi':b'wrong'}):
            with self.assertRaises(ValueError):reproduction.source_primary(stock,bound,invalid)
        with self.assertRaises(ValueError):reproduction.source_primary(stock.replace('old original','changed'),bound,{'compiler-rt':original,'libc++':b'old original\n'})
        with self.assertRaises(ValueError):reproduction.source_primary(stock+stock,bound,{'compiler-rt':original,'libc++':b'old original\n'})
    def test_pinned_public_legal_url_scope_and_original_set(self):
        rev='a'*40
        github={'url':'https://github.com/webrtc-sdk/webrtc/blob/'+rev+'/LICENSE','revision':rev}
        gitiles={'url':'https://chromium.googlesource.com/external/github.com/llvm/libcxx.git/+/'+rev+'/LICENSE.TXT','revision':rev}
        self.assertEqual(reproduction.original_url(github),('https://raw.githubusercontent.com/webrtc-sdk/webrtc/'+rev+'/LICENSE',False))
        self.assertEqual(reproduction.original_url(gitiles),(gitiles['url']+'?format=TEXT',True))
        for invalid in ({**github,'url':github['url']+'?secret=x'},{**gitiles,'url':gitiles['url'].replace(rev,'b'*40)},{**github,'url':github['url'].replace('github.com','evil.example')},{**github,'url':github['url']+'/../private'}):
            with self.assertRaises(ValueError):reproduction.original_url(invalid)
        bound={'libc++':sha_bytes(b'license\n'),'g722':sha_bytes(b'old\n')}
        self.assertEqual(reproduction.original_primary(bound,{'libc++':b'license\n','g722':b'old\n'}),{'libc++':[b'license\n'],'g722':[b'old\n']})
        for broken in ({'libc++':b'license\n'},{'libc++':b'changed','g722':b'old\n'},{'libc++':b'license\n','g722':b'old\n','libc++abi':b'other'}):
            with self.assertRaises(ValueError):reproduction.original_primary(bound,broken)
    def test_windows_render_exact_and_g722_removal_is_only_change(self):
        p={'webrtc':[b'base\n'],'libc++':[b'original\n'],'g722':[b'removed\n']}
        old=reproduction.windows_record(p)
        self.assertEqual(old,{'size':len(render_generated(p).replace('\n','\r\n').encode()),'sha256':sha_bytes(render_generated(p).replace('\n','\r\n').encode())})
        self.assertNotEqual(old,reproduction.windows_record({k:v for k,v in p.items() if k!='g722'}))
        self.assertIn('g722',p)
