//! Logical pixels, not physical monitor pixels. Keep the message pane usable at small widths.
pub(super) fn contact_action_label(action: &str, name: &str, member: i64) -> String {
    format!("{action}: {name} (#{member})")
}
pub(super) fn split_preference(caption: &str) -> Option<(&str, &str)> {
    caption
        .split_once(": ")
        .filter(|(k, v)| !k.is_empty() && !v.is_empty())
}
#[derive(Copy, Clone, PartialEq, Eq, Debug)]
pub(super) enum Layout {
    Columns,
    NavigationOnly,
    ChatOnly,
}
impl Layout {
    pub(super) fn resolve(w: f32, navigation: bool, wide_collapsed: bool) -> Self {
        let layout = Self::at(w, navigation);
        if layout == Self::Columns && wide_collapsed {
            Self::ChatOnly
        } else {
            layout
        }
    }
    pub(super) fn shows_chat(self) -> bool {
        self != Self::NavigationOnly
    }
    pub(super) fn at(w: f32, navigation: bool) -> Self {
        if w >= 760. {
            Self::Columns
        } else if navigation {
            Self::NavigationOnly
        } else {
            Self::ChatOnly
        }
    }
}
#[derive(Copy, Clone)]
pub(super) struct Colors {
    pub rail: u32,
    pub nav: u32,
    pub canvas: u32,
    pub field: u32,
    pub hover: u32,
    pub text: u32,
    pub subtle: u32,
    pub accent: u32,
    pub on_accent: u32,
    pub line: u32,
    pub control: u32,
    pub danger: u32,
    #[cfg(feature = "voice")]
    pub live: u32,
}
impl Colors {
    pub(super) const fn for_dark(d: bool) -> Self {
        if d {
            Self {
                rail: 0x1d2021,
                nav: 0x242526,
                canvas: 0x282828,
                field: 0x32302f,
                hover: 0x3c3836,
                text: 0xf2e5bc,
                subtle: 0xc2b39b,
                accent: 0xe9b86b,
                on_accent: 0x282828,
                line: 0x504945,
                control: 0x948674,
                danger: 0xfb9281,
                #[cfg(feature = "voice")]
                live: 0xb8bb7a,
            }
        } else {
            Self {
                rail: 0xe4d7ba,
                nav: 0xf0e3c6,
                canvas: 0xf9eed6,
                field: 0xfff6e1,
                hover: 0xe2d3b2,
                text: 0x342e29,
                subtle: 0x554b40,
                accent: 0x835512,
                on_accent: 0xfff8e8,
                line: 0xbbae90,
                control: 0x7f715a,
                danger: 0x923b2c,
                #[cfg(feature = "voice")]
                live: 0x4e5e22,
            }
        }
    }
}
include!("layout_test.rs");
