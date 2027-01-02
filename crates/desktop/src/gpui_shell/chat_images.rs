use super::*;
use relayhush_desktop::chat_attachment::{self, ImageProblem, PreparedImage};

impl Shell {
    pub(super) fn pick_chat_image(&mut self, room: i64, w: &mut Window, cx: &mut Context<Self>) {
        let Some(generation) = self.session.begin_image_prepare(room) else {
            return;
        };
        #[cfg(windows)]
        {
            let Some(owner) = relayhush_platform::avatar_picker::active_owner() else {
                self.session
                    .finish_image_prepare(room, generation, Err(ImageProblem::ReadFailed));
                return;
            };
            let (send, result) = async_channel::bounded(1);
            let title = tr("Choose a PNG image", "Выберите PNG-изображение");
            if std::thread::Builder::new()
                .name("relayhush-chat-image-picker".into())
                .spawn(move || {
                    let selected = relayhush_platform::avatar_picker::choose_png(owner, title)
                        .map_err(|_| ImageProblem::ReadFailed)
                        .and_then(|path| {
                            path.map(|path| chat_attachment::prepare_path(&path))
                                .transpose()
                        });
                    let _ = send.send_blocking(selected);
                })
                .is_err()
            {
                self.session
                    .finish_image_prepare(room, generation, Err(ImageProblem::ReadFailed));
                return;
            }
            cx.spawn_in(w, async move |this, cx| {
                let selected = result.recv().await.unwrap_or(Err(ImageProblem::ReadFailed));
                let _ = this.update_in(cx, |shell, _, cx| {
                    shell
                        .session
                        .finish_image_prepare(room, generation, selected);
                    cx.notify();
                });
            })
            .detach();
        }
        #[cfg(not(windows))]
        {
            let selected = cx.prompt_for_paths(gpui::PathPromptOptions {
                files: true,
                directories: false,
                multiple: false,
                prompt: Some(tr("Choose a PNG image", "Выберите PNG-изображение").into()),
            });
            cx.spawn_in(w, async move |this, cx| {
                let result = match selected.await {
                    Ok(Ok(Some(mut paths))) if paths.len() == 1 => {
                        let path = paths.pop().unwrap();
                        cx.background_executor()
                            .spawn(async move { chat_attachment::prepare_path(&path).map(Some) })
                            .await
                    }
                    Ok(Ok(None)) => Ok(None),
                    _ => Err(ImageProblem::ReadFailed),
                };
                let _ = this.update_in(cx, |shell, _, cx| {
                    shell.session.finish_image_prepare(room, generation, result);
                    cx.notify();
                });
            })
            .detach();
        }
    }

    pub(super) fn paste_chat_image(&mut self, room: i64, w: &mut Window, cx: &mut Context<Self>) {
        let Some(generation) = self.session.begin_image_prepare(room) else {
            return;
        };
        let raw = cx.read_from_clipboard().and_then(|item| {
            item.into_entries().find_map(|entry| match entry {
                gpui::ClipboardEntry::Image(image) if image.format == gpui::ImageFormat::Png => {
                    Some(image.bytes)
                }
                _ => None,
            })
        });
        cx.spawn_in(w, async move |this, cx| {
            let result = cx
                .background_executor()
                .spawn(async move { prepare_clipboard(raw).map(Some) })
                .await;
            let _ = this.update_in(cx, |shell, _, cx| {
                shell.session.finish_image_prepare(room, generation, result);
                cx.notify();
            });
        })
        .detach();
    }
}

fn prepare_clipboard(raw: Option<Vec<u8>>) -> Result<PreparedImage, ImageProblem> {
    if let Some(raw) = raw {
        return chat_attachment::prepare(&raw);
    }
    // Windows screenshot clipboard may supply a native bitmap instead of a
    // serialized PNG. The existing pinned arboard image-data dependency reads
    // its RGBA pixels; enforce exact dimensions and encode PNG before upload.
    #[cfg(windows)]
    {
        let mut clipboard = arboard::Clipboard::new().map_err(|_| ImageProblem::ReadFailed)?;
        let image = clipboard
            .get_image()
            .map_err(|_| ImageProblem::ReadFailed)?;
        return chat_attachment::prepare_rgba(image.width, image.height, image.bytes.into_owned());
    }
    #[cfg(not(windows))]
    Err(ImageProblem::Invalid)
}
