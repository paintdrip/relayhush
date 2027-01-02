//! Ephemeral clipboard sequence guard; never logs or persists snapshots.
use std::num::NonZeroU32;

#[derive(Clone, Copy)]
pub(super) struct ClipboardSnapshot(NonZeroU32);
impl ClipboardSnapshot {
    pub fn new(sequence: u32) -> Option<Self> {
        NonZeroU32::new(sequence).map(Self)
    }
    pub fn matches(self, sequence: u32) -> bool {
        self.0.get() == sequence
    }
    /// A native read guard is acquired before the second sequence check. On
    /// Windows arboard::get owns its clipboard open until reader.image(). A
    /// changed sequence while acquiring the lock must never consume the newer
    /// content. Delayed rendering/change during the read also fails closed.
    pub fn read<T, R>(
        self,
        mut sequence: impl FnMut() -> u32,
        lock: impl FnOnce() -> R,
        read: impl FnOnce(R) -> Option<T>,
    ) -> Option<T> {
        if !self.matches(sequence()) {
            return None;
        }
        let locked = lock();
        if !self.matches(sequence()) {
            return None;
        }
        let value = read(locked)?;
        self.matches(sequence()).then_some(value)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;
    #[test]
    fn original_snapshot_is_required_before_lock_and_before_and_after_read() {
        assert!(ClipboardSnapshot::new(0).is_none());
        let expected = ClipboardSnapshot::new(7).unwrap();
        let value = Cell::new(8);
        let locks = Cell::new(0);
        let reads = Cell::new(0);
        assert_eq!(
            expected.read(
                || value.get(),
                || {
                    locks.set(locks.get() + 1);
                },
                |()| {
                    reads.set(reads.get() + 1);
                    Some(42)
                }
            ),
            None
        );
        assert_eq!((locks.get(), reads.get()), (0, 0));
        value.set(7);
        assert_eq!(
            expected.read(
                || value.get(),
                || {
                    locks.set(locks.get() + 1);
                    value.set(8);
                },
                |()| {
                    reads.set(reads.get() + 1);
                    Some(42)
                }
            ),
            None
        );
        assert_eq!((locks.get(), reads.get()), (1, 0)); // changed while opening; no read of newer clipboard
        value.set(7);
        assert_eq!(
            expected.read(
                || value.get(),
                || (),
                |()| {
                    value.set(9);
                    Some(42)
                }
            ),
            None
        );
        value.set(7);
        assert_eq!(
            expected.read(|| value.get(), || (), |()| Some(42)),
            Some(42)
        );
        assert!(!expected.matches(0));
    }
}
