#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn disambiguates_contact_actions_from_conversation_titles_and_namesakes() {
        let n = contact_action_label("Открыть личный чат", "Jules", 2);
        assert_eq!(n, "Открыть личный чат: Jules (#2)");
        assert_ne!(n, "Jules");
        assert_ne!(n, contact_action_label("Открыть личный чат", "Jules", 3));
        assert_ne!(n, contact_action_label("Действия", "Jules", 2));
    }
    #[test]
    fn native_options_keep_the_complete_accessible_caption_but_separate_visual_values() {
        assert_eq!(split_preference("Язык: Русский"), Some(("Язык", "Русский")));
        assert_eq!(split_preference("Mute toggle: Ctrl+F9"), Some(("Mute toggle", "Ctrl+F9")));
        assert_eq!(split_preference("Back"), None);
        assert_eq!(split_preference("Theme: "), None);
    }
    #[test]
    fn navigation_never_strands_the_composer_at_small_sizes() {
        assert_eq!(Layout::at(520., false), Layout::ChatOnly);
        assert_eq!(Layout::at(520., true), Layout::NavigationOnly);
        assert_eq!(Layout::at(800., false), Layout::Columns);
        assert_eq!(Layout::at(1440., true), Layout::Columns);
    }
    #[test]
    fn both_schemes_keep_small_text_legible_on_every_primary_surface() {
        fn lum(c:u32)->f64 {let f=|v:u32| {let a=f64::from(v&255)/255.; if a<=0.04045 {a/12.92} else {((a+0.055)/1.055).powf(2.4)}};0.2126*f(c>>16)+0.7152*f(c>>8)+0.0722*f(c)}
        for p in [Colors::for_dark(true),Colors::for_dark(false)] {for b in [p.rail,p.nav,p.canvas,p.field,p.hover] {for fg in [p.text,p.subtle] {let (l,r)=(lum(b),lum(fg)); assert!((l.max(r)+0.05)/(l.min(r)+0.05)>=4.5,"{fg:06x} on {b:06x}");}}}
    }
    #[test]
    fn secondary_control_boundary_is_visible_in_both_themes() {
        fn contrast(a:u32,b:u32)->f64 {
            let lum=|c:u32| {let f=|v:u32| {let n=f64::from(v&255)/255.; if n<=0.04045 {n/12.92} else {((n+0.055)/1.055).powf(2.4)}};0.2126*f(c>>16)+0.7152*f(c>>8)+0.0722*f(c)};
            let (x,y)=(lum(a),lum(b));(x.max(y)+0.05)/(x.min(y)+0.05)
        }
        for p in [Colors::for_dark(true),Colors::for_dark(false)] {
            for b in [p.rail,p.nav,p.canvas,p.field,p.hover] {
                assert!(contrast(p.control,b)>=3.0,"control outline must be identifiable on {b:06x}");
            }
        }
    }

}
