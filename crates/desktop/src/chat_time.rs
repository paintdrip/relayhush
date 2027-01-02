//! Chat timestamps remain UTC in transport; only presentation is local.
use chrono::{DateTime, Datelike, Local, TimeZone, Timelike, Utc};
use relayhush_desktop::{Language, language};

pub(super) fn label(utc: i64) -> String {
    let Some(stamp) = DateTime::<Utc>::from_timestamp(utc, 0) else {
        return "—".into();
    };
    format_local(stamp.with_timezone(&Local), Local::now(), language())
}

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

#[cfg(test)]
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
