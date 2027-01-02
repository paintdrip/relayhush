//! Only a status from the selected, authenticated control origin can revoke a session.
use crate::Request;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ControlError {
    Http(u16),
    Connection,
    InvalidBody,
    InvalidJson,
    Incompatible,
}
impl std::fmt::Display for ControlError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Http(code) => write!(f, "Server rejected request (HTTP {code})"),
            Self::Connection => f.write_str("Connection failed (check URL, server and TLS)"),
            Self::InvalidBody => f.write_str("Invalid or oversized response"),
            Self::InvalidJson => f.write_str("Invalid JSON response"),
            Self::Incompatible => f.write_str("Unexpected response; check server version"),
        }
    }
}
impl std::error::Error for ControlError {}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AuthDisposition {
    Unchanged,
    Call,
    Session,
}
impl ControlError {
    pub fn status(self) -> Option<u16> {
        if let Self::Http(code) = self {
            Some(code)
        } else {
            None
        }
    }
    pub fn auth_disposition(
        self,
        request: Option<&Request>,
        authenticated: bool,
        active_room: Option<i64>,
    ) -> AuthDisposition {
        if !authenticated || matches!(request, None | Some(Request::Register(_))) {
            return AuthDisposition::Unchanged;
        }
        match self {
            Self::Http(401) => AuthDisposition::Session,
            Self::Http(403 | 404) => {
                let room = match request {
                    Some(
                        Request::SendImage(id, ..)
                        | Request::FetchImage(id, ..)
                        | Request::PinnedContext(id, _)
                        | Request::PinnedMessages(id),
                    ) if self == Self::Http(403) => Some(*id),
                    Some(
                        Request::CallMembers(id)
                        | Request::CallJoin(id)
                        | Request::CallToken(id, _)
                        | Request::CallHeartbeat(id, _)
                        | Request::Messages(id)
                        | Request::ChatSnapshot(id)
                        | Request::Send(id, _),
                    ) => Some(*id),
                    _ => None,
                };
                if active_room.is_some() && room == active_room {
                    AuthDisposition::Call
                } else {
                    AuthDisposition::Unchanged
                }
            }
            _ => AuthDisposition::Unchanged,
        }
    }
}
