use crate::{UpdateError, valid_digest};
use serde::de::{Deserialize, Deserializer, Error, MapAccess, SeqAccess, Visitor};
use serde_json::{Map, Value};
use std::fmt;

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
pub(super) fn policy_output(bytes: &[u8], digest: &str, name: &str) -> Result<(), UpdateError> {
    if !valid_digest(digest) {
        return fail();
    }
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
                a.iter().any(|sub| {
                    sub["digest"]["sha256"].as_str() == Some(digest)
                        && sub["name"]
                            .as_str()
                            .is_some_and(|n| n == name || n == format!("publish/{name}"))
                })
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
    fn verified_output_requires_all_policy_fields() {
        let d = "a".repeat(64);
        let name = "x.zip";
        let c = json!({"sourceRepositoryIdentifier":REPO_ID,"sourceRepositoryOwnerIdentifier":OWNER_ID,"buildTrigger":"push","runnerEnvironment":"github-hosted","sourceRepositoryVisibilityAtSigning":"public"});
        let v = json!([{"verificationResult":{"signature":{"certificate":c},"verifiedTimestamps":[{"type":"Tlog"}],"statement":{"predicateType":PREDICATE,"subject":[{"name":"publish/x.zip","digest":{"sha256":d}}]}}}]);
        assert!(policy_output(&serde_json::to_vec(&v).unwrap(), &d, name).is_ok());
        for key in [
            "sourceRepositoryIdentifier",
            "sourceRepositoryOwnerIdentifier",
            "buildTrigger",
            "runnerEnvironment",
            "sourceRepositoryVisibilityAtSigning",
        ] {
            let mut bad = v.clone();
            bad[0]["verificationResult"]["signature"]["certificate"][key] = json!("bad");
            assert!(policy_output(&serde_json::to_vec(&bad).unwrap(), &d, name).is_err());
        }
        assert!(policy_output(&serde_json::to_vec(&v).unwrap(), &"b".repeat(64), name).is_err());
        assert!(policy_output(&serde_json::to_vec(&v).unwrap(), &d, "y.zip").is_err());
    }
}
