//! Worker completions wake the actual member UI. There is no renderer or audio handle in the native sender.
use std::time::Duration;

#[derive(Clone)]
pub(crate) enum ServiceUi {
    Legacy(eframe::egui::Context),
    #[cfg(feature = "gpui-shell")]
    Native(async_channel::Sender<()>),
}

impl From<&eframe::egui::Context> for ServiceUi {
    fn from(ctx: &eframe::egui::Context) -> Self {
        Self::Legacy(ctx.clone())
    }
}
impl ServiceUi {
    #[cfg(feature = "gpui-shell")]
    pub(crate) fn native() -> (Self, async_channel::Receiver<()>) {
        let (tx, rx) = async_channel::bounded(1);
        (Self::Native(tx), rx)
    }
    pub(crate) fn legacy(&self) -> Option<&eframe::egui::Context> {
        match self {
            Self::Legacy(ctx) => Some(ctx),
            #[cfg(feature = "gpui-shell")]
            Self::Native(_) => None,
        }
    }
    pub(crate) fn request_repaint(&self) {
        match self {
            Self::Legacy(ctx) => ctx.request_repaint(),
            #[cfg(feature = "gpui-shell")]
            Self::Native(tx) => {
                // All job results live in their existing queues. Full means that the
                // native view will drain them; Closed means its owner has gone away.
                let _ = tx.try_send(());
            }
        }
    }
    pub(crate) fn request_repaint_after(&self, delay: Duration) {
        if delay.is_zero() {
            self.request_repaint();
        } else if let Some(ctx) = self.legacy() {
            ctx.request_repaint_after(delay);
        }
        // GPUI owns the existing authenticated refresh/lease clock in Shell::new.
        // Old view polling hints must not install a 10 Hz redraw loop for an idle call.
    }
}

#[cfg(all(test, feature = "gpui-shell"))]
mod tests {
    use super::*;
    #[test]
    fn native_wake_coalesces_bursts_and_rearms_when_consumed_without_a_frame() {
        let (ui, rx) = ServiceUi::native();
        assert!(ui.legacy().is_none());
        let background = ui.clone();
        std::thread::spawn(move || {
            for _ in 0..2048 {
                background.request_repaint();
            }
        })
        .join()
        .unwrap();
        assert_eq!(rx.len(), 1);
        assert!(rx.try_recv().is_ok());
        ui.request_repaint_after(Duration::from_millis(100));
        assert!(rx.is_empty());
        ui.request_repaint_after(Duration::ZERO);
        assert!(rx.try_recv().is_ok());
        drop(rx);
        ui.request_repaint(); // A closed window can't block a worker or revive a view.
    }
}
