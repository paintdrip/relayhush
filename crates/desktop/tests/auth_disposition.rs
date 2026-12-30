//! Normal first-party control API responses, not network/physical media evidence.
use relayhush_desktop::{AuthDisposition, ControlError, Request};

#[test]
fn definite_session_rejection_precedes_every_active_call_roster_or_poll_error() {
    for req in [
        Request::Friends,
        Request::CallMembers(8),
        Request::Messages(9),
        Request::Me,
    ] {
        assert_eq!(
            ControlError::Http(401).auth_disposition(Some(&req), true, Some(8)),
            AuthDisposition::Session
        );
    }
    assert_eq!(
        ControlError::Http(401).auth_disposition(
            Some(&Request::Register("fixture".into())),
            false,
            None
        ),
        AuthDisposition::Unchanged
    );
}
#[test]
fn a_different_rooms_denial_does_not_eject_a_valid_account_or_other_call() {
    for code in [403, 404] {
        assert_eq!(
            ControlError::Http(code).auth_disposition(
                Some(&Request::CallMembers(8)),
                true,
                Some(8)
            ),
            AuthDisposition::Call
        );
        assert_eq!(
            ControlError::Http(code).auth_disposition(Some(&Request::Messages(9)), true, Some(8)),
            AuthDisposition::Unchanged
        );
        assert_eq!(
            ControlError::Http(code).auth_disposition(Some(&Request::Friends), true, Some(8)),
            AuthDisposition::Unchanged
        );
    }
    assert_eq!(
        ControlError::Connection.auth_disposition(Some(&Request::CallMembers(8)), true, Some(8)),
        AuthDisposition::Unchanged
    );
    assert_eq!(
        ControlError::Http(503).auth_disposition(Some(&Request::CallMembers(8)), true, Some(8)),
        AuthDisposition::Unchanged
    );
}
