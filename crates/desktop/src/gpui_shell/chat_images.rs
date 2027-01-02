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

    pub(super) fn prepare_chat_image_paste(
        &mut self,
        room: i64,
        image: input::ImagePasteData,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) {
        let Some(generation) = self.session.begin_image_prepare(room) else {
            #[cfg(feature = "chat-clipboard-fixture-diagnostics")]
            crate::diagnostics::chat_clipboard(
                crate::diagnostics::ChatClipboardStage::BeginRejected,
            );
            return;
        };
        #[cfg(feature = "chat-clipboard-fixture-diagnostics")]
        crate::diagnostics::chat_clipboard(crate::diagnostics::ChatClipboardStage::PrepareStarted);
        cx.spawn_in(w, async move |this, cx| {
            let result = cx
                .background_executor()
                .spawn(async move { prepare_clipboard(image).map(Some) })
                .await;
            #[cfg(feature = "chat-clipboard-fixture-diagnostics")]
            {
                use crate::diagnostics::{ChatClipboardStage::*, chat_clipboard};
                chat_clipboard(match &result {
                    Ok(_) => Prepared,
                    Err(ImageProblem::Invalid) => Invalid,
                    Err(ImageProblem::TooLarge) => TooLarge,
                    Err(ImageProblem::ReadFailed) => ReadFailed,
                });
            }
            let _ = this.update_in(cx, |shell, _, cx| {
                shell.session.finish_image_prepare(room, generation, result);
                #[cfg(feature = "chat-clipboard-fixture-diagnostics")]
                {
                    use crate::diagnostics::{ChatClipboardStage::*, chat_clipboard};
                    let ui = &shell.session.image_ui;
                    chat_clipboard(if ui.generation() != generation || ui.preparing {
                        Dropped
                    } else if ui.notice.is_some() {
                        Notice
                    } else if ui.draft.is_some() {
                        Applied
                    } else {
                        Dropped
                    });
                }
                cx.notify();
            });
        })
        .detach();
    }
}

fn prepare_clipboard(image: input::ImagePasteData) -> Result<PreparedImage, ImageProblem> {
    match image {
        input::ImagePasteData::Png(raw) => chat_attachment::prepare(raw.as_slice()),
        input::ImagePasteData::OwnedBitmap(raw) => {
            #[cfg(feature = "chat-clipboard-fixture-diagnostics")]
            {
                use crate::diagnostics::{ChatClipboardStage::*, chat_clipboard};
                let header = raw
                    .get(30..34)
                    .and_then(|b| <[u8; 4]>::try_from(b).ok())
                    .map(u32::from_le_bytes);
                chat_clipboard(match header {
                    Some(0) => BmpRgb,
                    Some(3) => BmpBitfields,
                    Some(_) => BmpOtherCompression,
                    None => BmpUnreadableHeader,
                });
            }
            chat_attachment::prepare_clipboard_bmp(raw.as_slice())
        }
        #[cfg(windows)]
        input::ImagePasteData::NativeBitmap(snapshot) => {
            let mut clipboard = arboard::Clipboard::new().map_err(|_| ImageProblem::ReadFailed)?;
            // `get()` opens and holds the Windows clipboard; check again after
            // opening (which can retry) and before reading any image content.
            let image = snapshot
                .read(
                    relayhush_platform::clipboard_sequence,
                    || clipboard.get(),
                    |reader| reader.image().ok(),
                )
                .ok_or(ImageProblem::ReadFailed)?;
            chat_attachment::prepare_rgba(image.width, image.height, image.bytes.into_owned())
        }
    }
}
