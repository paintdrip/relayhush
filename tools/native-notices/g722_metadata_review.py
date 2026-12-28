"""Independent exact-source classification only, NOT an archive/linker allowlist."""
import hashlib

WEBRTC_REV='a6e44487fb2a1bf9d6e741fe25cb21d21d478215'
SDP='api/webrtc_sdp.cc'
CONSTANT='media/base/media_constants.cc'
HEADER='media/base/media_constants.h'
SOURCE_SHA={SDP:'d36d0f09d8ff12923627e73c1df2d44494a22cedccc45b95f549383c9bb976da',CONSTANT:'ce12c74cfe81247ef622813b541549f19f2a8c0c94edffe0e1ccce6d402c1cd7',HEADER:'d2fcd0e9afd2fe5c04295017ccdb6b647fc9f19187f19748d67564ea185aaf78'}
EXACT={('webrtc_sdp.obj','??_C@_04HEGNCJCM@G722?$AA@',SDP):b'{.name = "G722", .clockrate = 8000, .channels = 1}',('media_constants.obj','?kG722CodecName@webrtc@@3QBDB',CONSTANT):b'const char kG722CodecName[] = "G722";'}

def classify(member,symbol,source,sources,rev):
    """Returns a source classification, not a binary or codec approval. Caller must
    independently establish member and linked object byte identity and no codec
    implementation/negotiation, check every defined/undefined symbol and notice.
    """
    key=(member,symbol,source)
    if rev!=WEBRTC_REV or key not in EXACT or set(sources)!=set(SOURCE_SHA):raise ValueError('unreviewed G722 metadata identity')
    if any(hashlib.sha256(data).hexdigest()!=SOURCE_SHA[path] for path,data in sources.items()):raise ValueError('unreviewed G722 metadata source bytes')
    if sources[source].count(EXACT[key])!=1 or sources[HEADER].count(b'extern const char kG722CodecName[];')!=1:raise ValueError('unreviewed G722 metadata declaration')
    return 'pinned source metadata only; linked object and runtime evidence still required'
