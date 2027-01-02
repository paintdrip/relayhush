//! An OS receipt, not a successful function call, can retire a one-use invitation.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Receipt {
    Confirmed,
    Refused,
    Unconfirmed,
}
impl Receipt {
    pub(super) fn message(self) -> &'static str {
        match self {
            Self::Confirmed => "Invitation copied. Create a new one for the next person.",
            Self::Refused => "Couldn't copy the invitation. Try Copy invitation again.",
            Self::Unconfirmed => {
                "Clipboard result not confirmed. If the link doesn’t paste, choose Copy again."
            }
        }
    }
}
/// `None` from the backend means its public API did not report whether it succeeded.
/// A user can retry the same in-memory invite; this function never reads a clipboard.
pub(crate) fn write_ready<T>(
    ready: &mut Option<T>,
    write: impl FnOnce(&T) -> Option<bool>,
) -> Option<Receipt> {
    let receipt = match write(ready.as_ref()?) {
        Some(true) => Receipt::Confirmed,
        Some(false) => Receipt::Refused,
        None => Receipt::Unconfirmed,
    };
    if receipt == Receipt::Confirmed {
        *ready = None;
    }
    Some(receipt)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_positive_receipt_retires_an_invitation() {
        let mut ready = Some(String::from("first owned link"));
        assert_eq!(
            write_ready(&mut ready, |_| Some(false)),
            Some(Receipt::Refused)
        );
        assert_eq!(ready.as_deref(), Some("first owned link"));
        for _ in 0..2 {
            assert_eq!(
                write_ready(&mut ready, |_| None),
                Some(Receipt::Unconfirmed)
            );
            assert_eq!(ready.as_deref(), Some("first owned link"));
        }
        assert_eq!(
            write_ready(&mut ready, |value| Some(value == "first owned link")),
            Some(Receipt::Confirmed)
        );
        assert!(ready.is_none());
        assert_eq!(
            write_ready(&mut ready, |_| panic!("no new link on copy")),
            None
        );
    }
}
