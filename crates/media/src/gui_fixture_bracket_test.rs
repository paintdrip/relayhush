//! Test fixture only. Two bounded statistics snapshots from existing authorized
//! mic subscriptions at receiver C. Ordinary rooms only read counters. An explicitly
//! separate private synthetic rerun can also observe current decoded audio, without opening an input or changing signaling.
use super::{Room, Signals, delta, read};
use std::{
    path::{Path, PathBuf},
    sync::Arc,
    time::Duration,
};

#[path = "gui_fixture_tone_observer.rs"]
mod tone_observer;

async fn marker(path: &Path, finish: &Path, guard: &Signals) -> bool {
    loop {
        if guard.revoked() || guard.output.blocked() || finish.is_file() {
            return false;
        }
        if path.is_file() {
            return true;
        }
        tokio::time::sleep(Duration::from_millis(15)).await;
    }
}

pub(super) fn listen(room: Arc<Room>, guard: Arc<Signals>, dir: PathBuf, a: String, b: String) {
    tokio::spawn(async move {
        let finish = dir.join("finish-stream");
        let _ = tokio::time::timeout(Duration::from_secs(475), async {
            for seq in 1..=64 {
                let file = |tag: &str| dir.join(format!("rtc-{seq}-{tag}"));
                if !marker(&file("begin"), &finish, &guard).await {
                    break;
                }
                if dir.join("enable-private-decoder-overlap").is_file() {
                    tone_observer::launch(
                        room.clone(),
                        guard.clone(),
                        &dir,
                        seq,
                        a.clone(),
                        b.clone(),
                    );
                }
                let (a0, b0) = tokio::join!(read(&room, &a), read(&room, &b));
                if guard.revoked() || guard.output.blocked() {
                    break;
                }
                if std::fs::write(file("ack"), b"1").is_err() {
                    break;
                }
                if tokio::time::timeout(
                    Duration::from_secs(7),
                    marker(&file("end"), &finish, &guard),
                )
                .await
                    != Ok(true)
                {
                    break;
                }
                let (a1, b1) = tokio::join!(read(&room, &a), read(&room, &b));
                if guard.revoked() || guard.output.blocked() {
                    break;
                }
                let rows = serde_json::json!({"a":delta(&a0,&a1),"b":delta(&b0,&b1)});
                let tmp = file("pending");
                if std::fs::write(&tmp, rows.to_string()).is_err()
                    || std::fs::rename(tmp, file("result")).is_err()
                {
                    break;
                }
            }
        })
        .await;
    });
}
