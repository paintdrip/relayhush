//! Only retire the local one-use link when the explicit copy operation accepted it.
pub(super) fn write_ready<T>(
    ready: &mut Option<T>,
    write: impl FnOnce(&T) -> bool,
) -> Option<bool> {
    let ok = write(ready.as_ref()?);
    if ok {
        *ready = None;
    }
    Some(ok)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn busy_clipboard_keeps_the_same_created_invitation_for_an_explicit_retry() {
        let mut ready = Some(String::from("first owned link"));
        assert_eq!(write_ready(&mut ready, |_| false), Some(false));
        assert_eq!(ready.as_deref(), Some("first owned link"));
        assert_eq!(
            write_ready(&mut ready, |value| value == "first owned link"),
            Some(true)
        );
        assert!(ready.is_none());
        assert_eq!(
            write_ready(&mut ready, |_| panic!("must not issue/copy a missing link")),
            None
        );
    }
}
