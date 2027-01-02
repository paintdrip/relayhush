//! At most one local draft and one explicitly opened image; no disk cache.
use relayhush_desktop::{
    chat_attachment::{ImagePixels, ImageProblem, PreparedImage},
    tr,
};
use std::sync::Arc;

pub(super) fn problem(error: ImageProblem) -> String {
    match error {
        ImageProblem::TooLarge => tr(
            "PNG is too large (8 MB, up to 4096 px and 12 MP)",
            "PNG слишком большой (8 МБ, до 4096 px и 12 Мп)",
        ),
        ImageProblem::Invalid => tr(
            "Choose a valid static PNG image",
            "Выберите корректное статическое PNG-изображение",
        ),
        ImageProblem::ReadFailed => tr(
            "Could not read the PNG file or clipboard",
            "Не удалось прочитать PNG или буфер обмена",
        ),
    }
    .into()
}
fn render(mut image: ImagePixels) -> Option<Arc<gpui::RenderImage>> {
    let (pixels, remainder) = image.rgba.as_chunks_mut::<4>();
    if !remainder.is_empty() {
        return None;
    }
    for pixel in pixels {
        pixel.swap(0, 2);
    }
    let pixels = image::RgbaImage::from_raw(image.width, image.height, image.rgba)?;
    Some(Arc::new(gpui::RenderImage::new(vec![image::Frame::new(
        pixels,
    )])))
}
pub(super) struct Draft {
    pub png: Arc<Vec<u8>>,
    pub preview: Arc<gpui::RenderImage>,
}
pub(super) struct View {
    pub room: i64,
    pub id: i64,
    pub thumbnail: bool,
    pub image: Arc<gpui::RenderImage>,
}
#[derive(Default)]
pub(super) struct ImageUi {
    generation: u64,
    pub preparing: bool,
    pub draft: Option<Draft>,
    pub viewer: Option<View>,
    pub notice: Option<String>,
}
impl ImageUi {
    pub fn clear(&mut self) {
        self.cancel();
        self.viewer = None;
    }
    pub fn cancel(&mut self) {
        self.generation = self.generation.wrapping_add(1);
        self.preparing = false;
        self.draft = None;
        self.notice = None;
    }
    pub fn generation(&self) -> u64 {
        self.generation
    }
    pub fn can_confirm(&self, generation: u64) -> bool {
        self.generation == generation && !self.preparing && self.draft.is_some()
    }
    pub fn cancel_if(&mut self, generation: u64) {
        if self.generation == generation {
            self.cancel();
        }
    }
    pub fn begin(&mut self) -> u64 {
        self.generation = self.generation.wrapping_add(1);
        self.preparing = true;
        self.notice = None;
        self.generation
    }
    pub fn finish(&mut self, generation: u64, result: Result<Option<PreparedImage>, ImageProblem>) {
        if generation != self.generation {
            return;
        }
        self.preparing = false;
        match result {
            Ok(Some(prepared)) => {
                if let Some(preview) = render(prepared.preview) {
                    self.draft = Some(Draft {
                        png: prepared.png,
                        preview,
                    });
                } else {
                    self.notice = Some(problem(ImageProblem::Invalid));
                }
            }
            Ok(None) => {} // cancel selection preserves the previous draft
            Err(error) => self.notice = Some(problem(error)),
        }
    }
    pub fn open(&mut self, room: i64, id: i64, thumbnail: bool, pixels: ImagePixels) {
        if let Some(image) = render(pixels) {
            self.viewer = Some(View {
                room,
                id,
                thumbnail,
                image,
            });
            self.notice = None;
        } else {
            self.notice = Some(problem(ImageProblem::Invalid));
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn canceled_or_previous_room_pick_does_not_restore_draft() {
        let mut ui = ImageUi::default();
        let first = ui.begin();
        ui.clear();
        let fresh = ui.begin();
        ui.finish(first, Err(ImageProblem::TooLarge));
        assert!(ui.preparing && ui.notice.is_none());
        ui.finish(fresh, Ok(None));
        assert!(!ui.preparing && ui.draft.is_none());
    }
}
