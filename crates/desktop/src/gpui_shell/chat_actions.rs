//! Local message-action disclosure and input scope; no transport side effects.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct ChatScope {
    pub account: i64,
    pub room: i64,
    epoch: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct RowKey {
    pub scope: ChatScope,
    pub message: i64,
}
#[derive(Clone, Copy)]
pub(super) enum MessageCommand {
    Copy,
    Pin(bool),
}
#[derive(Default)]
pub(super) struct ChatActions {
    current: Option<ChatScope>,
    epoch: u64,
    sequence: u64,
    open: Option<(RowKey, u64)>,
}
impl ChatActions {
    pub fn sync(&mut self, context: Option<(i64, i64)>) -> bool {
        if self.current.map(|scope| (scope.account, scope.room)) == context {
            return false;
        }
        self.epoch = self.epoch.wrapping_add(1);
        self.open = None;
        self.current = context.map(|(account, room)| ChatScope {
            account,
            room,
            epoch: self.epoch,
        });
        true
    }
    pub fn scope(&self) -> Option<ChatScope> {
        self.current
    }
    pub fn accepts_scope(&self, scope: ChatScope) -> bool {
        self.current == Some(scope)
    }
    pub fn row(&self, message: i64) -> Option<RowKey> {
        self.current.map(|scope| RowKey { scope, message })
    }
    pub fn toggle(&mut self, row: RowKey) -> bool {
        if !self.accepts_scope(row.scope) {
            return false;
        }
        self.sequence = self.sequence.wrapping_add(1);
        self.open = if self.open.is_some_and(|(key, _)| key == row) {
            None
        } else {
            Some((row, self.sequence))
        };
        true
    }
    pub fn ticket(&self, row: RowKey) -> Option<u64> {
        self.open
            .filter(|(key, _)| *key == row)
            .map(|(_, ticket)| ticket)
    }
    pub fn allows(&self, row: RowKey, ticket: Option<u64>) -> bool {
        self.accepts_scope(row.scope) && ticket.is_none_or(|value| self.open == Some((row, value)))
    }
    pub fn open_row(&self) -> Option<RowKey> {
        self.open.map(|(row, _)| row)
    }
    pub fn close(&mut self) -> Option<RowKey> {
        self.open.take().map(|(row, _)| row)
    }
}
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn actual_layout_visibility_invalidates_hidden_scope_but_not_wide_sidebar() {
        use super::super::style::Layout;
        let mut state = ChatActions::default();
        let context = |(width, nav, collapsed)| {
            Layout::resolve(width, nav, collapsed)
                .shows_chat()
                .then_some((4, 8))
        };
        state.sync(context((1100., true, false)));
        let first = state.row(1).unwrap();
        assert!(state.toggle(first));
        let ticket = state.ticket(first).unwrap();
        state.sync(context((1100., true, true)));
        assert!(state.allows(first, Some(ticket))); // hiding wide sidebar does not hide chat
        state.sync(context((620., true, true)));
        assert!(!state.accepts_scope(first.scope) && state.open_row().is_none()); // resize to NavigationOnly
        state.sync(context((620., false, true)));
        let narrow = state.row(1).unwrap();
        assert!(!state.allows(first, None));
        assert!(state.toggle(narrow));
        state.sync(context((620., true, true)));
        state.sync(context((620., false, true)));
        assert!(!state.accepts_scope(narrow.scope) && state.open_row().is_none());
    }

    #[test]
    fn one_menu_and_late_action_or_paste_never_cross_view() {
        let mut state = ChatActions::default();
        state.sync(Some((4, 8)));
        let first = state.row(1).unwrap();
        let second = state.row(2).unwrap();
        assert!(state.toggle(first));
        let old_ticket = state.ticket(first).unwrap();
        assert!(state.allows(first, Some(old_ticket)));
        assert!(state.toggle(second));
        assert!(state.ticket(first).is_none() && !state.allows(first, Some(old_ticket)));
        assert!(state.toggle(second));
        assert!(state.ticket(second).is_none());
        state.sync(None);
        state.sync(Some((4, 8)));
        assert!(!state.allows(first, None));
        assert!(!state.accepts_scope(first.scope));
        let fresh = state.row(1).unwrap();
        assert!(state.toggle(fresh));
        let ticket = state.ticket(fresh).unwrap();
        state.sync(Some((9, 8)));
        assert!(!state.allows(fresh, Some(ticket)));
        assert!(!state.accepts_scope(fresh.scope));
    }
}
