//! First-party 24-unit outline drawings. No icon fonts, remote images or fallback glyphs.
use gpui::{AssetSource, SharedString};
use std::borrow::Cow;
pub(super) struct Assets;
const DRAWINGS: &[(&str, &str)] = &[
    ("expand", "M6 9l6 6 6-6"),
    (
        "keyboard",
        "M3 5h18v14H3zM6 9h1m3 0h1m3 0h1m3 0h1M6 12h1m3 0h1m3 0h1m3 0h1M7 15h10",
    ),
    ("home", "M3 11 12 4l9 7M5 10v10h5v-6h4v6h5V10"),
    ("room", "M9 4 7 20m10-16-2 16M4 9h16M3 15h16"),
    ("voice", "M4 10h4l5-4v12l-5-4H4z M17 9q3 3 0 6m2-9q6 6 0 12"),
    (
        "people",
        "M4 19v-1a5 5 0 0 1 10 0v1M6 8a3 3 0 1 0 6 0a3 3 0 1 0-6 0m10 4q4 0 4 5m-5-11q5 1 2 5",
    ),
    (
        "settings",
        "m10 3-.8 2.4-2.2 1L4.6 6 3.2 8.6l1.8 2v2.8l-1.8 2L4.6 18l2.4-.4 2.2 1L10 21h4l.8-2.4 2.2-1 2.4.4 1.4-2.6-1.8-2v-2.8l1.8-2L19.4 6l-2.4.4-2.2-1L14 3z M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
    ),
    (
        "mic",
        "M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11v1a7 7 0 0 0 14 0v-1m-7 8v3m-3 0h6",
    ),
    (
        "mic-off",
        "m3 3 18 18M9 8v4a3 3 0 0 0 4.7 2.5m1.3-4V6a3 3 0 0 0-4.9-2.3M5 11v1a7 7 0 0 0 11.6 5.3M19 11v1m-7 7v3m-3 0h6",
    ),
    (
        "headphones",
        "M4 14v-2a8 8 0 0 1 16 0v2M4 13h3v7H5a2 2 0 0 1-2-2v-3a2 2 0 0 1 1-2zm16 0h-3v7h2a2 2 0 0 0 2-2v-3a2 2 0 0 0-1-2z",
    ),
    ("screen", "M3 4h18v13H3zM12 17v4m-4 0h8"),
    ("window", "M3 4h18v16H3zM3 8h18M6 6h.1m3 0h.1"),
    ("leave", "M3 15q9-10 18 0l-2 3-4-2v-3m-6 0v3l-4 2z"),
    ("join", "M3 10h11m-4-4 4 4-4 4m4-11h5v17h-5"),
    ("send", "m3 4 18 8-18 8 3-8-3-8zm3 8h13"),
    ("menu", "M4 6h16M4 12h16M4 18h16"),
    ("plus", "M12 4v16M4 12h16"),
    ("back", "m14 5-7 7 7 7"),
    ("next", "m9 5 7 7-7 7"),
    ("download", "M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"),
    ("mark", "M3 14v-4m4 8V6m5 15V3m5 13V8m4 5v-2"),
    ("chat", "M3 4h18v13H9l-5 4v-4H3z"),
    (
        "paperclip",
        "m21 10-10 10a5 5 0 0 1-7-7L14 3a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8",
    ),
    ("pin", "M15 3l6 6-4 1-3 3v4l-3-3-6 7 3-7-3-3h4l3-3z"),
    ("clipboard", "M8 5H5v16h14V5h-3M8 3h8v4H8zM8 11h8m-8 4h8"),
    ("check", "M4 4h16v16H4zM7 12l3 3 7-7"),
    ("checkbox", "M4 4h16v16H4z"),
    ("warning", "M12 3 2 20h20zM12 9v5m0 3v.1"),
    (
        "key",
        "M15 3a6 6 0 0 0-5.8 7.5L3 17v4h4v-3h3v-3l1.5-1.2A6 6 0 1 0 15 3zM16 8h.1",
    ),
    ("swap", "M4 8h15m-4-4 4 4-4 4M20 16H5m4-4-4 4 4 4"),
    ("file", "M5 3h9l5 5v13H5zM14 3v6h5M8 16h8"),
    ("trash", "M4 7h16M9 7V4h6v3m3 0-1 14H7L6 7m4 3v7m4-7v7"),
];
impl AssetSource for Assets {
    fn load(&self, path: &str) -> gpui::Result<Option<Cow<'static, [u8]>>> {
        let Some((_, d)) = DRAWINGS.iter().find(|(k, _)| *k == path) else {
            return Ok(None);
        };
        Ok(Some(Cow::Owned(format!(r#"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><path d="{d}" fill="none" stroke="black" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>"#).into_bytes())))
    }
    fn list(&self, _: &str) -> gpui::Result<Vec<SharedString>> {
        Ok(DRAWINGS
            .iter()
            .map(|(k, _)| SharedString::from(*k))
            .collect())
    }
}
