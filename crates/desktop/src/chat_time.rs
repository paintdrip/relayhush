//! Chat timestamps remain UTC in transport; GPUI presents local calendar time.
#[cfg(feature = "gpui-shell")]
use chrono::{DateTime, Datelike, Local, TimeZone, Timelike, Utc};
#[cfg(feature = "gpui-shell")]
use relayhush_desktop::{Language, language};

#[cfg(feature = "gpui-shell")]
pub(super) fn label(utc: i64) -> String {
    let Some(stamp) = DateTime::<Utc>::from_timestamp(utc, 0) else {
        return "—".into();
    };
    format_local(stamp.with_timezone(&Local), Local::now(), language())
}

#[cfg(feature = "gpui-shell")]
fn format_local<Tz: TimeZone>(stamp: DateTime<Tz>, today: DateTime<Tz>, lang: Language) -> String {
    let time = format!("{:02}:{:02}", stamp.hour(), stamp.minute());
    let date = stamp.date_naive();
    let today = today.date_naive();
    if date == today {
        time
    } else if today.pred_opt() == Some(date) {
        format!(
            "{}, {time}",
            if lang == Language::Russian {
                "Вчера"
            } else {
                "Yesterday"
            }
        )
    } else if lang == Language::Russian {
        format!(
            "{:02}.{:02}.{:04}, {time}",
            stamp.day(),
            stamp.month(),
            stamp.year()
        )
    } else {
        format!(
            "{:04}-{:02}-{:02}, {time}",
            stamp.year(),
            stamp.month(),
            stamp.day()
        )
    }
}

// Only the historical no-GPUI technical fallback keeps its original
// dependency-free, explicitly labelled UTC clock. Never approximate old
// timestamps using today's timezone offset.
#[cfg(not(feature = "gpui-shell"))]
pub(super) fn label(utc: i64) -> String {
    let minute = utc.div_euclid(60).rem_euclid(1440);
    format!("{:02}:{:02} UTC", minute / 60, minute % 60)
}

#[cfg(all(test, feature = "gpui-shell"))]
mod tests {
    use super::*;
    use chrono::{FixedOffset, TimeZone};
    use relayhush_desktop::Language;

    #[test]
    fn local_midnight_and_previous_day_use_calendar_dates() {
        let zone = FixedOffset::east_opt(3 * 3600).unwrap();
        let today = zone.with_ymd_and_hms(2027, 1, 2, 0, 30, 0).unwrap();
        let recent = zone.with_ymd_and_hms(2027, 1, 2, 0, 5, 0).unwrap();
        let yesterday = zone.with_ymd_and_hms(2027, 1, 1, 23, 55, 0).unwrap();
        let earlier = zone.with_ymd_and_hms(2026, 12, 31, 22, 10, 0).unwrap();
        assert_eq!(format_local(recent, today, Language::Russian), "00:05");
        assert_eq!(
            format_local(yesterday, today, Language::Russian),
            "Вчера, 23:55"
        );
        assert_eq!(
            format_local(yesterday, today, Language::English),
            "Yesterday, 23:55"
        );
        assert_eq!(
            format_local(earlier, today, Language::Russian),
            "31.12.2026, 22:10"
        );
        assert_eq!(
            format_local(earlier, today, Language::English),
            "2026-12-31, 22:10"
        );
    }
}

#[cfg(all(test, not(feature = "gpui-shell")))]
mod legacy_tests {
    use super::label;

    #[test]
    fn legacy_utc_clock_preserves_epoch_and_midnight() {
        assert_eq!(label(0), "00:00 UTC");
        assert_eq!(label(-1), "23:59 UTC");
        assert_eq!(label(-60), "23:59 UTC");
        assert_eq!(label(86_400), "00:00 UTC");
        assert_eq!(label(86_399), "23:59 UTC");
    }

    #[test]
    fn legacy_utc_clock_does_not_apply_local_daylight_saving_offsets() {
        // UTC seconds straddling a US daylight-saving transition and a
        // repeated autumn hour are always shown as actual UTC.
        assert_eq!(label(1_772_953_140), "06:59 UTC");
        assert_eq!(label(1_772_953_200), "07:00 UTC");
        assert_eq!(label(1_793_509_200), "05:00 UTC");
        assert_eq!(label(1_793_512_800), "06:00 UTC");
    }
}
