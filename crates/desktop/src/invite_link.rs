//! Explicit, one-use invitation handling. Parsed locally; no clipboard reads, network, logs or persisted codes.
use crate::Endpoint;

pub const INVALID_LINK: &str = "Invalid invitation; paste the whole link from the space owner";
pub const WRONG_SERVER: &str =
    "Invitation is for another server. Disconnect first to switch servers";
pub const RECOVERY_LINK: &str =
    "Use the server address, not an invitation, to sign in to an existing account";
pub const INVALID_OR_EXPIRED: &str =
    "Invitation expired, already used, or invalid. Ask the owner for a new link";
const MAX_LINK: usize = 2048;

/// The control server validates the trimmed UTF-8 byte length, not glyph count.
pub const INVALID_DISPLAY_NAME: &str = "Enter a name between 1 and 64 UTF-8 bytes";
pub fn valid_display_name(name: &str) -> bool {
    let name = name.trim();
    !name.is_empty() && name.len() <= 64 && !name.chars().any(char::is_control)
}

// 32 random server bytes encoded URL_SAFE_NO_PAD, as issued by the server.
fn code_ok(code: &str) -> bool {
    code.len() == 43
        && code
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_'))
}
fn strict_origin(raw: &str) -> Result<Endpoint, &'static str> {
    let authority = raw
        .split_once("://")
        .map(|(_, a)| a.trim_end_matches('/'))
        .ok_or("Invalid server URL")?;
    if raw.len() > MAX_LINK
        || raw.chars().any(|c| c.is_control() || c.is_whitespace())
        || authority.is_empty()
        || authority.contains(['@', '/', '\\', '%', '?', '#'])
        || raw.ends_with("//")
    {
        return Err("Invalid server URL");
    }
    Endpoint::parse(raw)
}
/// Intentionally no Debug/Display: links contain a one-time credential.
pub struct Invitation {
    endpoint: Endpoint,
    code: String,
}
impl Invitation {
    pub fn from_code(endpoint: &Endpoint, code: &str) -> Result<Self, &'static str> {
        if !code_ok(code) {
            return Err(INVALID_LINK);
        }
        Ok(Self {
            endpoint: endpoint.clone(),
            code: code.into(),
        })
    }
    pub fn parse(raw: &str) -> Result<Self, &'static str> {
        let raw = raw.trim();
        if raw.len() > MAX_LINK {
            return Err(INVALID_LINK);
        }
        let (origin, code) = raw.split_once("/invite#").ok_or(INVALID_LINK)?;
        if origin.ends_with('/') {
            return Err(INVALID_LINK);
        }
        let endpoint = strict_origin(origin).map_err(|_| INVALID_LINK)?;
        Self::from_code(&endpoint, code)
    }
    pub fn endpoint(&self) -> &Endpoint {
        &self.endpoint
    }
    pub fn to_link(&self) -> String {
        format!("{}/invite#{}", self.endpoint.origin(), self.code)
    }
    pub fn code_on(&self, endpoint: &Endpoint) -> Result<String, &'static str> {
        if *endpoint == self.endpoint {
            Ok(self.code.clone())
        } else {
            Err(WRONG_SERVER)
        }
    }
    pub fn join_code_for(endpoint: &Endpoint, input: &str) -> Result<String, &'static str> {
        let input = input.trim();
        if code_ok(input) {
            Ok(input.into())
        } else {
            Self::parse(input)?.code_on(endpoint)
        }
    }
}
/// Only a plain, separately entered origin can receive an existing recovery token.
pub enum SignInDestination {
    Server(Endpoint),
    Invite(Invitation),
}
impl SignInDestination {
    pub fn parse(raw: &str) -> Result<Self, &'static str> {
        let raw = raw.trim();
        if raw.contains("/invite") || raw.contains('#') {
            Ok(Self::Invite(Invitation::parse(raw)?))
        } else {
            Ok(Self::Server(strict_origin(raw)?))
        }
    }
    pub fn endpoint(&self) -> &Endpoint {
        match self {
            Self::Server(e) => e,
            Self::Invite(i) => i.endpoint(),
        }
    }
    pub fn for_account_recovery(self) -> Result<Endpoint, &'static str> {
        match self {
            Self::Server(e) => Ok(e),
            Self::Invite(_) => Err(RECOVERY_LINK),
        }
    }
    pub fn for_new_account(self) -> (Endpoint, Option<Invitation>) {
        match self {
            Self::Server(e) => (e, None),
            Self::Invite(i) => (i.endpoint.clone(), Some(i)),
        }
    }
}
