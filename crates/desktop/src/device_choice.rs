//! A radio indicator represents a successful native selection for this call only.

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Direction {
    Input,
    Output,
}

#[derive(Clone, Default)]
pub struct DeviceChoice {
    call: Option<u64>,
    input: Option<String>,
    output: Option<String>,
}
impl DeviceChoice {
    pub fn begin(&mut self, call: u64) {
        *self = Self {
            call: Some(call),
            ..Self::default()
        };
    }
    pub fn clear(&mut self) {
        *self = Self::default();
    }
    pub fn is_current(&self, call: u64) -> bool {
        self.call == Some(call)
    }
    pub fn selected(&self, direction: Direction) -> Option<&str> {
        match direction {
            Direction::Input => self.input.as_deref(),
            Direction::Output => self.output.as_deref(),
        }
    }
    pub fn ack(&mut self, call: u64, direction: Direction, id: &str, succeeded: bool) -> bool {
        if !self.is_current(call) || !succeeded || id.is_empty() {
            return false;
        }
        let target = match direction {
            Direction::Input => &mut self.input,
            Direction::Output => &mut self.output,
        };
        *target = Some(id.to_owned());
        true
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn current_native_ack_only_and_independent_directions() {
        let mut selected = DeviceChoice::default();
        selected.begin(3);
        assert!(selected.selected(Direction::Input).is_none());
        assert!(!selected.ack(2, Direction::Input, "a", true));
        assert!(!selected.ack(3, Direction::Input, "a", false));
        assert!(selected.ack(3, Direction::Input, "a", true));
        assert!(selected.ack(3, Direction::Output, "b", true));
        assert!(!selected.ack(3, Direction::Input, "c", false));
        assert_eq!(selected.selected(Direction::Input), Some("a"));
        assert_eq!(selected.selected(Direction::Output), Some("b"));
    }
    #[test]
    fn an_old_click_cannot_select_a_device_in_the_next_call() {
        let mut selected = DeviceChoice::default();
        selected.begin(3);
        assert!(selected.ack(3, Direction::Input, "a", true));
        selected.clear();
        assert!(!selected.ack(3, Direction::Input, "a", true));
        selected.begin(5);
        assert!(!selected.is_current(3));
        assert!(selected.selected(Direction::Input).is_none());
        assert!(!selected.ack(3, Direction::Output, "b", true));
    }
}
