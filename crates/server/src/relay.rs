//! Operator configured, time-limited coturn REST credentials. Never log the master or a grant.
use base64::{engine::general_purpose::STANDARD, Engine};
use ring::hmac;
use serde_json::{json, Value};

#[derive(Clone)]
pub struct TurnRelay {
    url: String,
    key: hmac::Key,
}
impl TurnRelay {
    pub fn new(url: &str, secret: &str) -> Result<Self, &'static str> {
        let authority = url
            .strip_prefix("turn:")
            .or_else(|| url.strip_prefix("turns:"))
            .ok_or("invalid TURN relay URL")?;
        let (host, transport) = authority
            .split_once('?')
            .map_or((authority, None), |(a, b)| (a, Some(b)));
        if url.len() > 512
            || host.is_empty()
            || host.contains(['@', '/', '\\', '#', '%'])
            || host
                .chars()
                .any(|c| !c.is_ascii() || c.is_whitespace() || c.is_control())
            || !matches!(transport, None | Some("transport=udp" | "transport=tcp"))
            || (url.starts_with("turns:") && transport == Some("transport=udp"))
        {
            return Err("invalid TURN relay URL");
        }
        let authority =
            url::Url::parse(&format!("https://{host}")).map_err(|_| "invalid TURN relay URL")?;
        if authority.host().is_none() || authority.port() == Some(0) || host.ends_with(':') {
            return Err("invalid TURN relay URL");
        }
        if !(32..=512).contains(&secret.len()) || !secret.bytes().all(|c| c.is_ascii_graphic()) {
            return Err("invalid TURN operator secret");
        }
        // HMAC-SHA1 is coturn REST's auth-secret interoperability format, not a password hash.
        Ok(Self {
            url: url.into(),
            key: hmac::Key::new(hmac::HMAC_SHA1_FOR_LEGACY_USE_ONLY, secret.as_bytes()),
        })
    }
    pub(super) fn issue(&self, user: i64, now: i64) -> Value {
        // Same user/bucket gets one identity; server-side user quotas remain effective.
        let expires = now - now.rem_euclid(300) + 3600;
        let username = format!("{expires}:rh{user}");
        let password = STANDARD.encode(hmac::sign(&self.key, username.as_bytes()).as_ref());
        json!({"url":self.url,"username":username,"credential":password,"expires_at":expires})
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_specific_operator_turn_endpoints_and_nonempty_secrets_are_configurable() {
        let sec = "a-strong-fixture-secret-at-least-thirty-two-characters";
        for v in [
            "turns:relay.example.test:5349?transport=tcp",
            "turn:[2001:db8::1]:3478",
            "turn:192.0.2.1:3478?transport=udp",
        ] {
            assert!(TurnRelay::new(v, sec).is_ok())
        }
        for v in [
            "stun:relay.invalid",
            "turn:https://elsewhere",
            "turn:me:pw@other:3478",
            "turn:host:0",
            "turn:",
            "turns:host?transport=udp",
            "turn:server:99999",
            "turn:x/y",
            "turn:x?transport=udp&token=bad",
            "turn:host\\other",
        ] {
            assert!(TurnRelay::new(v, sec).is_err())
        }
        assert!(TurnRelay::new("turn:relay.example.test", "short").is_err());
    }
    #[test]
    fn temporary_identity_changes_by_window_and_user_never_includes_the_shared_secret() {
        let key = "a-strong-fixture-secret-at-least-thirty-two-characters";
        let c = TurnRelay::new("turn:relay.example.test", key).unwrap();
        let a = c.issue(3, 10_000);
        assert_eq!(a, c.issue(3, 10_001));
        assert_ne!(a, c.issue(4, 10_001));
        assert_ne!(a, c.issue(3, 10_302));
        let expires = a["expires_at"].as_i64().unwrap();
        assert!((3300..=3600).contains(&(expires - 10_000)));
        assert!(!a.to_string().contains(key));
    }
}
