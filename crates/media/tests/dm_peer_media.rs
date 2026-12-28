#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Real peer Worker, authenticated application-server lease and relay-only TURN test.
use relayhush_media::ParticipantMix;
use relayhush_media::direct_worker::{Command, State, Status, Worker};
use std::{
    io::{self, Write},
    path::Path,
    thread::sleep,
    time::{Duration, Instant},
};

fn milestone(label: &str) {
    println!("DM_MILESTONE_{label}");
    io::stdout().flush().expect("flush safe milestone");
}
fn mark(dir: &Path, name: &str) {
    std::fs::write(dir.join(name), b"ok").expect("dm marker");
}
fn wait(dir: &Path, name: &str) {
    let deadline = Instant::now() + Duration::from_secs(40);
    while !dir.join(name).is_file() {
        assert!(Instant::now() < deadline, "dm phase deadline");
        sleep(Duration::from_millis(50));
    }
}
fn status(worker: &Worker, predicate: impl Fn(Status) -> bool, allow_terminal: bool) -> Status {
    let deadline = Instant::now() + Duration::from_secs(40);
    loop {
        assert!(Instant::now() < deadline, "DM_WORKER_STATUS_TIMEOUT");
        if let Ok(s) = worker.statuses.recv_timeout(Duration::from_millis(300)) {
            milestone(match s.state {
                State::Waiting => "STATUS_WAITING",
                State::Negotiating => "STATUS_NEGOTIATING",
                State::Connected => "STATUS_CONNECTED",
                State::SfuRequired => "STATUS_SFU_REQUIRED",
                State::Stopped => "STATUS_STOPPED",
                State::RelayUnavailable => "STATUS_PRIVATE_RELAY_UNAVAILABLE",
                State::Failed => "STATUS_FAILED",
            });
            if predicate(s) {
                return s;
            }
            assert!(
                allow_terminal
                    || !matches!(
                        s.state,
                        State::Failed
                            | State::Stopped
                            | State::SfuRequired
                            | State::RelayUnavailable
                    ),
                "DM_WORKER_TERMINAL_EARLY"
            );
        }
    }
}
#[test]
#[ignore = "requires disposable isolated TURN and authenticated Relayhush server"]
fn production_dm_worker() {
    milestone("W0_TEST_ENTERED");
    let role = std::env::var("RH_LAB_ROLE").expect("role");
    assert!(matches!(role.as_str(), "a" | "b"));
    let marker_dir = std::env::var("RH_LAB_MARKERS").expect("marker path");
    let dir = Path::new(&marker_dir);
    let origin = std::env::var("RH_LAB_URL").expect("local relayhush URL");
    let token = std::env::var("RH_LAB_TOKEN").expect("own token");
    let user = std::env::var("RH_LAB_USER")
        .expect("own user")
        .parse::<i64>()
        .expect("user ID");
    let peer = std::env::var("RH_LAB_OTHER")
        .expect("peer")
        .parse::<i64>()
        .expect("peer ID");
    let space = std::env::var("RH_LAB_SPACE")
        .expect("private DM")
        .parse::<i64>()
        .expect("space ID");
    for name in [
        "RH_TURN_USER",
        "RH_TURN_PASSWORD",
        "RH_TURN_URL",
        "RELAYHUSH_TURN_SHARED_SECRET",
    ] {
        assert!(
            std::env::var_os(name).is_none(),
            "no relay config, password or master belongs in a client environment"
        );
    }
    milestone("W1_ENV_READ");
    let mix_lab = std::env::var("RH_LAB_PARTICIPANT_MIX").is_ok_and(|value| value == "1");
    let priority_lab = std::env::var("RH_LAB_PRIORITY_DEAFEN").is_ok_and(|value| value == "1");
    let callback_dir = dir.to_path_buf();
    let callback_role = role.clone();
    let feedback = move |before: Status, after: Status| {
        if priority_lab && callback_role == "a" && before.deafened != after.deafened {
            let name = if after.deafened {
                "a-deafen-feedback"
            } else {
                "a-undeafen-feedback"
            };
            std::fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(callback_dir.join(name))
                .expect("exactly one confirmed local feedback");
        }
    };
    let worker = if mix_lab {
        assert!(relayhush_media::participant_gain_supported());
        let initial = (role == "a").then_some((
            peer,
            ParticipantMix {
                voice_gain: 40,
                ..ParticipantMix::default()
            },
        ));
        Worker::spawn_with_feedback_and_mix(&origin, token, user, space, vec![], feedback, initial)
    } else {
        Worker::spawn_with_feedback(&origin, token, user, space, vec![], feedback)
    }
    .expect("DM_WORKER_SPAWN");
    milestone("W2_WORKER_CREATED");
    let current = status(&worker, |s| s.state == State::Connected, false);
    assert!(!current.direct && current.muted && current.peer_id == Some(peer));
    milestone("W3_CONNECTED");
    let deadline = Instant::now() + Duration::from_secs(10);
    let mic = loop {
        assert!(Instant::now() < deadline, "DM_VIRTUAL_INPUT_UNAVAILABLE");
        if let Ok(d) = worker
            .recording_devices
            .recv_timeout(Duration::from_millis(300))
            && let Some(mic) = d.devices.into_iter().find(|dev| dev.name == "RH_LAB_MIC")
        {
            break mic;
        }
    };
    milestone("W4_MIC_ENUMERATED");
    worker
        .control()
        .select_recording_device(&mic.id)
        .expect("DM_MIC_SELECT");
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        assert!(Instant::now() < deadline, "DM_MIC_SELECT_NOT_CONFIRMED");
        if let Ok(d) = worker
            .recording_devices
            .recv_timeout(Duration::from_millis(300))
            && d.selected == Some(mic.id.clone())
        {
            break;
        }
    }
    milestone("W5_MIC_SELECT_CONFIRMED");
    let deadline = Instant::now() + Duration::from_secs(10);
    let output = loop {
        assert!(Instant::now() < deadline, "DM_VIRTUAL_OUTPUT_UNAVAILABLE");
        if let Ok(d) = worker
            .playout_devices
            .recv_timeout(Duration::from_millis(300))
            && let Some(output) = d.devices.into_iter().find(|dev| dev.name == "RH_LAB_OUT")
        {
            break output;
        }
    };
    worker
        .control()
        .select_playout_device(&output.id)
        .expect("DM_OUTPUT_SELECT");
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        assert!(Instant::now() < deadline, "DM_OUTPUT_SELECT_NOT_CONFIRMED");
        if let Ok(d) = worker
            .playout_devices
            .recv_timeout(Duration::from_millis(300))
            && d.selected == Some(output.id.clone())
        {
            break;
        }
    }
    mark(dir, &format!("{role}-connected"));
    milestone("W6_MARKER_WRITTEN");
    wait(dir, "start-dm");
    worker
        .send(Command::Mute(false))
        .expect("DM_UNMUTE_COMMAND");
    let active = status(&worker, |s| s.state == State::Connected && !s.muted, false);
    assert!(!active.direct && active.peer_id == Some(peer));
    mark(dir, &format!("{role}-active"));
    if mix_lab && role == "a" {
        for (phase, target, gain, muted, applied) in [
            ("dm-wrong-target", peer + 1_000_000, 100, false, false),
            ("dm-gain-full", peer, 100, false, true),
            ("dm-gain-restore", peer, 40, false, true),
            ("dm-local-mute", peer, 40, true, true),
            ("dm-local-unmute", peer, 40, false, true),
            ("dm-gain-reset", peer, 100, false, true),
        ] {
            wait(dir, phase);
            let mix = ParticipantMix {
                voice_gain: gain,
                voice_muted: muted,
                ..ParticipantMix::default()
            };
            worker
                .control()
                .set_participant_mix_for(target, mix)
                .expect("DM local mix queue");
            let ack = worker
                .participant_mix
                .recv_timeout(Duration::from_secs(8))
                .expect("DM local mix ack");
            assert_eq!(ack.peer_id, target);
            assert_eq!(ack.mix, mix);
            assert_eq!(ack.applied, applied);
            mark(dir, &format!("{phase}-acked"));
        }
    }
    wait(dir, "dm-voice-verified");
    if role == "a" {
        worker.send(Command::Mute(true)).expect("DM_MUTE_COMMAND");
        let muted = status(&worker, |s| s.state == State::Connected && s.muted, false);
        assert!(!muted.direct);
        mark(dir, "a-muted");
    }
    wait(dir, "dm-mute-verified");
    if role == "a" {
        worker
            .send(Command::Mute(false))
            .expect("DM_REACTIVATE_COMMAND");
        let active = status(&worker, |s| s.state == State::Connected && !s.muted, false);
        assert!(!active.direct);
        mark(dir, "a-reactivated");
    }
    wait(dir, "dm-reactivation-verified");
    let mut deafen_status = None;
    if role == "a" {
        let command = if priority_lab {
            Command::UserDeafen(true, active)
        } else {
            Command::Deafen(true)
        };
        worker.send(command).expect("DM_DEAFEN_COMMAND");
        mark(dir, "a-deafen-queued");
        let muted = status(
            &worker,
            |s| s.state == State::Connected && s.muted && s.deafened,
            false,
        );
        assert!(!muted.direct);
        deafen_status = Some(muted);
        mark(dir, "a-deafened");
    }
    wait(dir, "dm-deafen-verified");
    if role == "a" {
        let command = if priority_lab {
            Command::UserDeafen(false, deafen_status.expect("confirmed deafen status"))
        } else {
            Command::Deafen(false)
        };
        worker.send(command).expect("DM_UNDEAFEN_COMMAND");
        mark(dir, "a-undeafen-requested");
    }
    wait(dir, "dm-undeafen-verified");
    if role == "a" {
        worker
            .send(Command::Mute(false))
            .expect("DM_UNMUTE_AFTER_DEAFEN_COMMAND");
        let active = status(&worker, |s| s.state == State::Connected && !s.muted, false);
        assert!(!active.direct);
        mark(dir, "a-active-after-deafen");
    }
    wait(dir, "dm-revoked");
    let terminal = status(
        &worker,
        |s| matches!(s.state, State::Failed | State::Stopped),
        true,
    );
    assert!(terminal.muted && terminal.peer_id.is_none() && !terminal.direct);
    mark(dir, &format!("{role}-revoked"));
    // The test process remains alive while the harness samples the real output silence;
    // the Worker must have dropped its media session, not merely the test process exited.
    wait(dir, "dm-silence-verified");
}
