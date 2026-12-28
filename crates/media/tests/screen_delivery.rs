use relayhush_media::LatestScreenFrame;
use std::time::{Duration, Instant};

#[test]
fn a_final_repaint_survives_cadence_without_a_later_capture_callback() {
    let now = Instant::now();
    let cadence = Duration::from_millis(100);
    let mut slot = LatestScreenFrame::default();
    let mut output = Vec::new();
    slot.replace(1u8);
    let mut send = |value: &u8| -> Result<bool, ()> {
        output.push(*value);
        Ok(true)
    };
    assert_eq!(slot.deliver(now, cadence, &mut send), Ok(true));
    slot.replace(2);
    assert_eq!(
        slot.deliver(now + Duration::from_millis(1), cadence, &mut send),
        Ok(false)
    );
    assert_eq!(slot.deliver(now + cadence, cadence, &mut send), Ok(true));
    assert!(!slot.has_pending());
    assert_eq!(output, [1, 2]);
}

#[test]
fn backpressure_keeps_only_the_newest_frame_and_source_stop_discards_it() {
    let now = Instant::now();
    let cadence = Duration::from_millis(40);
    let mut slot = LatestScreenFrame::default();
    slot.replace(7u8);
    assert_eq!(
        slot.deliver(now, cadence, |_| Ok::<_, ()>(false)),
        Ok(false)
    );
    slot.replace(8);
    slot.replace(9);
    assert_eq!(
        slot.deliver(now + cadence, cadence, |v| {
            assert_eq!(*v, 9);
            Ok::<_, ()>(false)
        }),
        Ok(false)
    );
    assert_eq!(
        slot.deliver(now + cadence * 2, cadence, |v| {
            assert_eq!(*v, 9);
            Ok::<_, ()>(true)
        }),
        Ok(true)
    );
    slot.replace(42);
    slot.clear();
    assert_eq!(
        slot.deliver(now + cadence * 3, cadence, |_| panic!(
            "revoked pixels sent"
        )),
        Ok::<_, ()>(false)
    );
}
