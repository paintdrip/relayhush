/// Compute the new scroll offset from old measured child bounds, never a row-height estimate.
/// The common history window must be a suffix of the old rows and a prefix of the new ones.
/// `inside_y` is the old anchor row's visual top relative to the viewport (often negative).
pub(super) fn rolling_offset(
    old: &[i64],
    new: &[i64],
    old_top: usize,
    inside_y: f32,
    viewport_y: f32,
    mut top_at: impl FnMut(usize) -> Option<f32>,
) -> Option<f32> {
    let removed = match old.iter().position(|id| Some(id) == new.first()) {
        Some(position) => position,
        None if old
            .last()
            .zip(new.first())
            .is_some_and(|(previous, first)| previous < first) =>
        {
            return Some(0.);
        }
        None => return None,
    };
    if removed == 0 || !old[removed..].iter().zip(new).all(|(a, b)| a == b) {
        return None;
    }
    let anchor = *old.get(old_top)?;
    if old_top < removed {
        return Some(0.);
    }
    if !new.contains(&anchor) {
        return None;
    }
    let first = top_at(0)?;
    let retained = top_at(removed)?;
    let anchor_top = top_at(old_top)?;
    let new_anchor_top = first + (anchor_top - retained);
    Some((viewport_y + inside_y - new_anchor_top).min(0.))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn new_window_uses_current_manual_anchor_not_a_previous_pin_target() {
        let old = [11, 12, 13, 14, 15];
        let new = [12, 13, 14, 15, 16];
        let measured = [120., 184., 251., 379., 402.];
        // Nonzero viewport origin and a new manually scrolled anchor.
        assert_eq!(
            rolling_offset(&old, &new, 3, -8., 100., |index| measured
                .get(index)
                .copied()),
            Some(-223.)
        );
        assert_eq!(
            rolling_offset(&old, &[21, 22], 3, -8., 100., |_| None),
            Some(0.)
        );
        assert_eq!(
            rolling_offset(&old, &[12, 15, 14], 3, -8., 100., |index| measured
                .get(index)
                .copied()),
            None
        );
    }
    #[test]
    fn rolling_window_preserves_visible_stable_id_and_measured_inside_row_offset() {
        let old: Vec<i64> = (1..=100).collect();
        let new: Vec<i64> = (3..=102).collect();
        // Actual layout positions: unequal first/second rows plus inter-row gaps.
        let tops = [20., 63., 190., 225., 370.];
        assert_eq!(
            rolling_offset(&old, &new, 4, -21., 0., |i| tops.get(i).copied()),
            Some(-221.)
        );
        // The visible top no longer exists, so show the first surviving row, not a phantom ID.
        assert_eq!(
            rolling_offset(&old, &new, 1, -7., 0., |i| tops.get(i).copied()),
            Some(0.)
        );
        assert_eq!(
            rolling_offset(&old, &old, 4, -21., 0., |i| tops.get(i).copied()),
            None
        );
        assert_eq!(rolling_offset(&old, &new, 4, -21., 0., |_| None), None);
    }
}
