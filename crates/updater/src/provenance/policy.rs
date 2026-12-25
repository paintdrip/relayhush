use crate::{UpdateError, valid_digest};
use serde::de::{Deserialize, Deserializer, Error, MapAccess, SeqAccess, Visitor};
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::{fmt, io::Read, sync::atomic::AtomicBool, time::Instant};

pub(super) const BOUND: usize = 8 * 1024 * 1024;
pub(super) const OUTPUT_BOUND: usize = 16 * 1024 * 1024;
pub(super) const REPO_ID: &str = "1511597455";
pub(super) const OWNER_ID: &str = "108071652";
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const IDENTITY: &str =
    "https://github.com/paintdrip/relayhush/.github/workflows/ci.yml@refs/heads/main";
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const ISSUER: &str = "https://token.actions.githubusercontent.com";
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const REF: &str = "refs/heads/main";
pub(super) const PREDICATE: &str = "https://slsa.dev/provenance/v1";
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const HELPER_SIZE: u64 = 15_420_133;
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const HELPER_ARCHIVE_SHA: &str =
    "fbf16c540c4c167fd0b55da15e52cd62ee47a36bdb54e3092583699eff301ef7";
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const HELPER_EXE_SIZE: u64 = 42_445_624;
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const HELPER_EXE_SHA: &str =
    "0f91a3524706cd8dd4842ba269d972952683e5380dbf73c86330195e7a6e8cab";
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const HELPER_LICENSE_SIZE: u64 = 1089;
#[cfg(all(windows, target_arch = "x86_64"))]
pub(super) const HELPER_LICENSE_SHA: &str =
    "8999137010582da29456c10e0a628bf3fa7ead05ab3ae5f424ad25cd0dd94574";
pub(super) fn fail<T>() -> Result<T, UpdateError> {
    Err(UpdateError::PublisherVerification)
}

// serde_json::Value normally takes the last duplicate key. Reject duplicates at
// every nesting level before a bundle is passed to the cryptographic verifier.
struct Strict(Value);
impl<'de> Deserialize<'de> for Strict {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        d.deserialize_any(StrictVisitor)
    }
}
struct StrictVisitor;
impl<'de> Visitor<'de> for StrictVisitor {
    type Value = Strict;
    fn expecting(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("unambiguous JSON")
    }
    fn visit_bool<E: Error>(self, v: bool) -> Result<Strict, E> {
        Ok(Strict(Value::Bool(v)))
    }
    fn visit_i64<E: Error>(self, v: i64) -> Result<Strict, E> {
        Ok(Strict(v.into()))
    }
    fn visit_u64<E: Error>(self, v: u64) -> Result<Strict, E> {
        Ok(Strict(v.into()))
    }
    fn visit_f64<E: Error>(self, v: f64) -> Result<Strict, E> {
        serde_json::Number::from_f64(v)
            .map(|v| Strict(Value::Number(v)))
            .ok_or_else(|| E::custom("nonfinite"))
    }
    fn visit_str<E: Error>(self, v: &str) -> Result<Strict, E> {
        Ok(Strict(v.into()))
    }
    fn visit_string<E: Error>(self, v: String) -> Result<Strict, E> {
        Ok(Strict(v.into()))
    }
    fn visit_none<E: Error>(self) -> Result<Strict, E> {
        Ok(Strict(Value::Null))
    }
    fn visit_unit<E: Error>(self) -> Result<Strict, E> {
        Ok(Strict(Value::Null))
    }
    fn visit_seq<A: SeqAccess<'de>>(self, mut a: A) -> Result<Strict, A::Error> {
        let mut out = Vec::new();
        while let Some(v) = a.next_element::<Strict>()? {
            out.push(v.0);
        }
        Ok(Strict(Value::Array(out)))
    }
    fn visit_map<A: MapAccess<'de>>(self, mut a: A) -> Result<Strict, A::Error> {
        let mut out = Map::new();
        while let Some((k, v)) = a.next_entry::<String, Strict>()? {
            if out.insert(k, v.0).is_some() {
                return Err(A::Error::custom("duplicate key"));
            }
        }
        Ok(Strict(Value::Object(out)))
    }
}
pub(super) fn strict_json(bytes: &[u8]) -> Result<Value, UpdateError> {
    if bytes.is_empty() || bytes.len() > OUTPUT_BOUND {
        return fail();
    }
    serde_json::from_slice::<Strict>(bytes)
        .map(|v| v.0)
        .map_err(|_| UpdateError::PublisherVerification)
}
pub(super) fn decode_bundle(data: &[u8]) -> Result<Value, UpdateError> {
    if data.is_empty() || data.len() > BOUND {
        return fail();
    }
    let n = snap::raw::decompress_len(data).map_err(|_| UpdateError::PublisherVerification)?;
    if n == 0 || n > BOUND {
        return fail();
    }
    let mut decoded = vec![0; n];
    let written = snap::raw::Decoder::new()
        .decompress(data, &mut decoded)
        .map_err(|_| UpdateError::PublisherVerification)?;
    if written != n {
        return fail();
    }
    let v = strict_json(&decoded)?;
    if !v["dsseEnvelope"].is_object() || !v["verificationMaterial"].is_object() {
        return fail();
    }
    Ok(v)
}
pub(super) fn commit_sha(v: &str) -> bool {
    v.len() == 40
        && v.bytes()
            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
        && !v.bytes().all(|b| b == b'0')
}
pub(super) fn tag_commit(value: &Value, tag: &str) -> Result<String, UpdateError> {
    if value["ref"].as_str() != Some(&format!("refs/tags/{tag}"))
        || value["object"]["type"].as_str() != Some("commit")
    {
        return fail();
    }
    value["object"]["sha"]
        .as_str()
        .filter(|v| commit_sha(v))
        .map(str::to_owned)
        .ok_or(UpdateError::PublisherVerification)
}
pub(super) fn bundle_urls(v: &Value) -> Result<Vec<String>, UpdateError> {
    let rows = v["attestations"]
        .as_array()
        .filter(|a| !a.is_empty() && a.len() <= 20)
        .ok_or(UpdateError::PublisherVerification)?;
    rows.iter()
        .map(|row| {
            if row["repository_id"].as_u64() != Some(1511597455) {
                return fail();
            }
            let url = row["bundle_url"]
                .as_str()
                .ok_or(UpdateError::PublisherVerification)?;
            let parsed = url::Url::parse(url).map_err(|_| UpdateError::PublisherVerification)?;
            if url.len() > 8192
                || !crate::safe_https(&parsed)
                || parsed.host_str() != Some("tmaproduction.blob.core.windows.net")
                || !parsed.path().ends_with(".json.sn")
                || !parsed.path().starts_with("/attestations/1511597455/")
            {
                return fail();
            }
            Ok(url.to_owned())
        })
        .collect()
}
/// The expected release asset identity is fixed by checked metadata. The
/// opaque verified-input token is created only after independently hashing
/// the exact bounded input stream and matching its leaf name and byte count.
pub(super) struct ExpectedSubject<'a> {
    pub name: &'a str,
    pub sha256: &'a str,
    pub size: u64,
}
pub(super) struct BoundSubject {
    name: String,
    digest: String,
}
pub(super) fn bind_subject(
    reader: &mut impl Read,
    observed_name: &str,
    expected: &ExpectedSubject<'_>,
    cancel: &AtomicBool,
    deadline: Instant,
) -> Result<BoundSubject, UpdateError> {
    let max = if expected.name == "SHA256SUMS.txt" {
        crate::MAX_CHECKSUM
    } else {
        crate::MAX_DOWNLOAD_BYTES
    };
    if observed_name != expected.name
        || expected.name.is_empty()
        || expected.name.len() > 200
        || !expected
            .name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-' | b'_'))
        || expected.name == "."
        || expected.name == ".."
        || !valid_digest(expected.sha256)
        || expected.size == 0
        || expected.size > max
    {
        return fail();
    }
    let mut hash = Sha256::new();
    let mut total = 0u64;
    let mut buf = [0u8; 65536];
    loop {
        crate::check_cancel(cancel)?;
        if Instant::now() >= deadline {
            return fail();
        }
        let count = reader.read(&mut buf).map_err(|_| UpdateError::Io)?;
        if count == 0 {
            break;
        }
        total = total
            .checked_add(count as u64)
            .ok_or(UpdateError::PublisherVerification)?;
        if total > expected.size {
            return fail();
        }
        hash.update(&buf[..count]);
    }
    let digest = format!("{:x}", hash.finalize());
    if total != expected.size || digest != expected.sha256 {
        return fail();
    }
    Ok(BoundSubject {
        name: observed_name.to_owned(),
        digest,
    })
}
pub(super) fn policy_output(bytes: &[u8], subject: &BoundSubject) -> Result<(), UpdateError> {
    let name = &subject.name;
    let digest = &subject.digest;
    let published_name = format!("publish/{name}");
    let rows = strict_json(bytes)?;
    let rows = rows
        .as_array()
        .filter(|a| !a.is_empty() && a.len() <= 20)
        .ok_or(UpdateError::PublisherVerification)?;
    for row in rows {
        let v = &row["verificationResult"];
        let c = &v["signature"]["certificate"];
        let s = &v["statement"];
        if c["sourceRepositoryIdentifier"].as_str() == Some(REPO_ID)
            && c["sourceRepositoryOwnerIdentifier"].as_str() == Some(OWNER_ID)
            && c["buildTrigger"].as_str() == Some("push")
            && c["runnerEnvironment"].as_str() == Some("github-hosted")
            && c["sourceRepositoryVisibilityAtSigning"].as_str() == Some("public")
            && v["verifiedTimestamps"]
                .as_array()
                .is_some_and(|a| a.iter().any(|t| t["type"].as_str() == Some("Tlog")))
            && s["predicateType"].as_str() == Some(PREDICATE)
            && s["subject"].as_array().is_some_and(|a| {
                // Known exact release subject names only. Allow unrelated
                // co-subjects, but never ambiguous duplicates for this name.
                let mut matching = a.iter().filter(|sub| {
                    sub["name"]
                        .as_str()
                        .is_some_and(|n| n == name || n == published_name)
                });
                matching
                    .next()
                    .is_some_and(|sub| sub["digest"]["sha256"].as_str() == Some(digest.as_str()))
                    && matching.next().is_none()
            })
        {
            return Ok(());
        }
    }
    fail()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn raw_snappy_is_bounded_and_strict() {
        let raw = br#"{"dsseEnvelope":{},"verificationMaterial":{}}"#;
        let cmp = snap::raw::Encoder::new().compress_vec(raw).unwrap();
        assert!(decode_bundle(&cmp).is_ok());
        for bad in [
            &[0x81, 0x80, 0x80, 0x04][..],
            &[5, 16, b'h', b'e'][..],
            &[0xff, 6, 0, 0, b's', b'N', b'a', b'P', b'p', b'Y'][..],
        ] {
            assert!(decode_bundle(bad).is_err());
        }
        assert!(strict_json(br#"{"a":{"b":1,"b":2}}"#).is_err());
    }
    #[test]
    fn exact_lightweight_tag_and_urls() {
        let sha = "a".repeat(40);
        let v = json!({"ref":"refs/tags/v0.1.0-alpha.3","object":{"type":"commit","sha":sha}});
        assert!(tag_commit(&v, "v0.1.0-alpha.3").is_ok());
        assert!(tag_commit(&v, "v0.1.0-alpha.4").is_err());
        let good = "https://tmaproduction.blob.core.windows.net/attestations/1511597455/2026/12/25/123.json.sn?sig=private";
        assert!(
            bundle_urls(
                &json!({"attestations":[{"repository_id":1511597455u64,"bundle_url":good}]})
            )
            .is_ok()
        );
        assert!(bundle_urls(&json!({"attestations":[{"repository_id":1511597455u64,"bundle_url":"https://evil.blob.core.windows.net/attestations/1511597455/x.json.sn"}]})).is_err());
    }
    #[test]
    fn multiple_valid_signed_subjects_do_not_allow_substituted_input() {
        use std::{
            io::Cursor,
            sync::atomic::AtomicBool,
            time::{Duration, Instant},
        };
        let zip = b"fixture exact ZIP bytes";
        let manifest = b"fixture checksum manifest";
        let pin = ExpectedSubject {
            name: "x.zip",
            sha256: &crate::digest_hex(zip),
            size: zip.len() as u64,
        };
        let cancel = AtomicBool::new(false);
        let deadline = Instant::now() + Duration::from_secs(2);
        assert!(
            bind_subject(
                &mut Cursor::new(manifest),
                "SHA256SUMS.txt",
                &pin,
                &cancel,
                deadline
            )
            .is_err()
        );
        let correct =
            bind_subject(&mut Cursor::new(zip), "x.zip", &pin, &cancel, deadline).unwrap();
        let v = json!([{"verificationResult":{"signature":{"certificate":{"sourceRepositoryIdentifier":REPO_ID,"sourceRepositoryOwnerIdentifier":OWNER_ID,"buildTrigger":"push","runnerEnvironment":"github-hosted","sourceRepositoryVisibilityAtSigning":"public"}},"verifiedTimestamps":[{"type":"Tlog"}],"statement":{"predicateType":PREDICATE,"subject":[{"name":"publish/x.zip","digest":{"sha256":pin.sha256}},{"name":"publish/SHA256SUMS.txt","digest":{"sha256":crate::digest_hex(manifest)}}]}}}]);
        assert!(policy_output(&serde_json::to_vec(&v).unwrap(), &correct).is_ok());
    }
    #[test]
    fn verified_output_requires_all_policy_fields() {
        use std::{io::Cursor, time::Duration};
        let bytes = b"exact signed bytes";
        let d = crate::digest_hex(bytes);
        let name = "x.zip";
        let cancel = AtomicBool::new(false);
        let deadline = Instant::now() + Duration::from_secs(2);
        let pin = ExpectedSubject {
            name,
            sha256: &d,
            size: bytes.len() as u64,
        };
        let bound = bind_subject(&mut Cursor::new(bytes), name, &pin, &cancel, deadline).unwrap();
        let c = json!({"sourceRepositoryIdentifier":REPO_ID,"sourceRepositoryOwnerIdentifier":OWNER_ID,"buildTrigger":"push","runnerEnvironment":"github-hosted","sourceRepositoryVisibilityAtSigning":"public"});
        let v = json!([{"verificationResult":{"signature":{"certificate":c},"verifiedTimestamps":[{"type":"Tlog"}],"statement":{"predicateType":PREDICATE,"subject":[{"name":"publish/x.zip","digest":{"sha256":d}}]}}}]);
        assert!(policy_output(&serde_json::to_vec(&v).unwrap(), &bound).is_ok());
        for key in [
            "sourceRepositoryIdentifier",
            "sourceRepositoryOwnerIdentifier",
            "buildTrigger",
            "runnerEnvironment",
            "sourceRepositoryVisibilityAtSigning",
        ] {
            let mut bad = v.clone();
            bad[0]["verificationResult"]["signature"]["certificate"][key] = json!("bad");
            assert!(policy_output(&serde_json::to_vec(&bad).unwrap(), &bound).is_err());
        }
        let mut bad = v.clone();
        bad[0]["verificationResult"]["statement"]["subject"][0]["digest"]["sha256"] =
            json!("b".repeat(64));
        assert!(policy_output(&serde_json::to_vec(&bad).unwrap(), &bound).is_err());
        let mut bad = v.clone();
        bad[0]["verificationResult"]["statement"]["subject"][0]["name"] = json!("publish/y.zip");
        assert!(policy_output(&serde_json::to_vec(&bad).unwrap(), &bound).is_err());
        let mut ambiguous = v.clone();
        ambiguous[0]["verificationResult"]["statement"]["subject"]
            .as_array_mut()
            .unwrap()
            .push(json!({"name":"x.zip","digest":{"sha256":"b".repeat(64)}}));
        assert!(policy_output(&serde_json::to_vec(&ambiguous).unwrap(), &bound).is_err());
    }
    #[test]
    fn subject_preflight_refuses_same_name_tamper_size_name_deadline_and_cancel() {
        use std::{io::Cursor, sync::atomic::Ordering, time::Duration};
        let bytes = b"original";
        let digest = crate::digest_hex(bytes);
        let cancel = AtomicBool::new(false);
        let until = Instant::now() + Duration::from_secs(2);
        let pin = ExpectedSubject {
            name: "x.zip",
            sha256: &digest,
            size: bytes.len() as u64,
        };
        assert!(bind_subject(&mut Cursor::new(bytes), "x.zip", &pin, &cancel, until).is_ok());
        for (input, name) in [
            (&b"tampered"[..], "x.zip"),
            (&b"original+"[..], "x.zip"),
            (&b"orig"[..], "x.zip"),
            (&bytes[..], "other.zip"),
        ] {
            assert!(bind_subject(&mut Cursor::new(input), name, &pin, &cancel, until).is_err());
        }
        let oversized = ExpectedSubject {
            size: crate::MAX_DOWNLOAD_BYTES + 1,
            ..pin
        };
        assert!(
            bind_subject(&mut Cursor::new(bytes), "x.zip", &oversized, &cancel, until).is_err()
        );
        let pin = ExpectedSubject {
            name: "x.zip",
            sha256: &digest,
            size: bytes.len() as u64,
        };
        assert!(
            bind_subject(
                &mut Cursor::new(bytes),
                "x.zip",
                &pin,
                &cancel,
                Instant::now()
            )
            .is_err()
        );
        cancel.store(true, Ordering::SeqCst);
        assert_eq!(
            bind_subject(&mut Cursor::new(bytes), "x.zip", &pin, &cancel, until).err(),
            Some(UpdateError::Cancelled)
        );
    }
}
