#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Three real production SFU peers; B independently controls A's microphone and scoped stream audio.
use relayhush_media::{ParticipantMix, VoiceSession, participant_gain_supported};
use std::{path::Path, time::Duration};
use tokio::time::{sleep, timeout};
fn mark(dir: &Path, name: &str) {
    std::fs::write(dir.join(name), b"ok").expect("mix marker");
}
async fn wait(dir: &Path, name: &str) {
    timeout(Duration::from_secs(60), async {
        while !dir.join(name).is_file() {
            sleep(Duration::from_millis(30)).await;
        }
    })
    .await
    .expect("mix phase deadline");
}
async fn subscribe_audio(session: &mut VoiceSession, publisher: &str) -> String {
    let track = timeout(Duration::from_secs(15), async {
        loop {
            if let Some(t) = session
                .available_app_audio()
                .into_iter()
                .find(|t| t.participant == publisher)
            {
                return t.track_sid;
            }
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .expect("actual separately tagged stream audio track");
    session
        .set_app_audio_listening(&track, true)
        .expect("explicit stream audio selection");
    track
}
#[tokio::test]
#[ignore = "requires isolated production three-peer PulseAudio + LiveKit network lab"]
async fn production_participant_mix_peer() {
    let role = std::env::var("RH_LAB_ROLE").expect("role");
    assert!(matches!(role.as_str(), "a" | "b" | "c"));
    let markers = std::env::var("RH_LAB_MARKERS").expect("markers");
    let dir = Path::new(&markers);
    let publisher = std::env::var("RH_LAB_PUBLISHER").expect("publisher identity");
    let mut peers: Vec<_> = std::env::var("RH_LAB_OTHER")
        .unwrap()
        .split(',')
        .map(str::to_string)
        .collect();
    peers.sort();
    let url = std::env::var("RH_LAB_URL").unwrap();
    let token = std::env::var("RH_LAB_TOKEN").unwrap();
    let mut session = VoiceSession::connect(&url, &token)
        .await
        .expect("production connect");
    assert!(session.is_muted());
    let output = session
        .playout_devices()
        .into_iter()
        .find(|d| d.name == "RH_LAB_OUT")
        .expect("virtual output");
    session.select_playout_device(&output.id).unwrap();
    if role != "c" {
        let mic = session
            .recording_devices()
            .into_iter()
            .find(|d| d.name == "RH_LAB_MIC")
            .expect("virtual mic");
        session.select_recording_device(&mic.id).await.unwrap();
    }
    timeout(Duration::from_secs(20), async {
        while session.participants() != peers {
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .unwrap();
    mark(dir, &format!("{role}-joined"));
    wait(dir, "start-group").await;
    if role != "c" {
        session.set_muted(false).await.unwrap();
    }
    mark(dir, &format!("{role}-ready"));
    if role == "a" {
        let mut permit = session.mute_handle().request_app_audio().unwrap();
        session.start_app_audio_with_permit(permit).await.unwrap();
        mark(dir, "a-stream-ready");
        let pcm: Vec<i16> = (0..480)
            .flat_map(|i| {
                let v = (5000.0 * (2.0 * std::f64::consts::PI * 1000.0 * i as f64 / 48000.0).sin())
                    as i16;
                [v, v]
            })
            .collect();
        let old_limit = std::time::Instant::now() - Duration::from_secs(1);
        assert!(
            !session
                .push_selected_app_audio_pcm(permit, pcm.clone(), old_limit, || true)
                .await
                .unwrap()
        );
        let mut interval = tokio::time::interval(Duration::from_millis(10));
        interval.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
        let mut resumed = false;
        let mut stopped = false;
        while !dir.join("finish-mix").is_file() {
            if dir.join("stop-stream").is_file() && !stopped {
                session.stop_app_audio().await.unwrap();
                stopped = true;
                mark(dir, "a-stream-stopped");
            }
            if dir.join("republish-stream").is_file() && !resumed {
                let former = permit;
                permit = session.mute_handle().request_app_audio().unwrap();
                session.stop_app_audio_with_permit(former).await.unwrap();
                session.start_app_audio_with_permit(permit).await.unwrap();
                session.stop_app_audio_with_permit(former).await.unwrap();
                assert!(session.push_app_audio_pcm(former, &pcm).await.is_err());
                resumed = true;
                mark(dir, "a-stream-republished");
            }
            if !stopped || resumed {
                let latest_start = std::time::Instant::now() + Duration::from_millis(100);
                session
                    .push_selected_app_audio_pcm(permit, pcm.clone(), latest_start, || true)
                    .await
                    .unwrap();
            }
            interval.tick().await;
        }
        // A producer that actually closed cannot be resumed by another frame on the same permit.
        let latest_start = std::time::Instant::now() + Duration::from_secs(1);
        assert!(
            session
                .push_selected_app_audio_pcm(permit, pcm.clone(), latest_start, || false)
                .await
                .is_err()
        );
        assert!(session.push_app_audio_pcm(permit, &pcm).await.is_err());
        session.stop_app_audio().await.unwrap();
    } else {
        wait(dir, "a-stream-ready").await;
        let old = subscribe_audio(&mut session, &publisher).await;
        mark(dir, &format!("{role}-listening"));
        let mut mix = ParticipantMix::default();
        for (phase, v, s, vm, sm) in [
            ("voice-gain", 40, 100, false, false),
            ("both-gain", 40, 35, false, false),
            ("voice-mute", 40, 35, true, false),
            ("stream-mute", 40, 35, false, true),
            ("deafen", 40, 35, false, true),
            ("undeafen", 40, 35, false, true),
            ("restore-stream", 40, 35, false, false),
        ] {
            wait(dir, phase).await;
            if role == "b" {
                mix = ParticipantMix {
                    voice_gain: v,
                    stream_gain: s,
                    voice_muted: vm,
                    stream_muted: sm,
                };
                // The unpatched RED control deliberately cannot apply intermediate volume.
                // It must fail the same external real spectra attenuation assertion, never fake gain.
                if participant_gain_supported() {
                    session.set_participant_mix(&publisher, mix).unwrap();
                }
                if phase == "deafen" {
                    session.set_deafened(true).await.unwrap();
                }
                if phase == "undeafen" {
                    session.set_deafened(false).await.unwrap();
                    assert!(session.is_muted());
                }
            }
            mark(dir, &format!("{role}-{phase}"));
            if phase == "both-gain" {
                // Receiver-only safety stop executes on another native control thread.
                // B's old delayed activation must not resurrect; C's receiver and both
                // microphone spectra remain independent during this test phase.
                wait(dir, "receiver-cancel").await;
                let stop = if role == "b" {
                    let guard = session.mute_handle();
                    let queued = guard
                        .request_app_audio_listening()
                        .expect("pending explicit listen");
                    let receipt = guard.cancel_app_audio_listening_now();
                    let safety_guard = guard.clone();
                    // Keep the owning Tokio reactor alive while the independent native safety
                    // control thread does its synchronous exact-track work.
                    let (done, ack) = tokio::sync::oneshot::channel();
                    let started = std::time::Instant::now();
                    std::thread::spawn(move || {
                        let _ = done.send(safety_guard.stop_app_audio_listening_now(receipt));
                    });
                    timeout(Duration::from_secs(2), ack)
                        .await
                        .expect("independent native safety receipt deadline")
                        .expect("independent native safety receipt channel")
                        .expect("actual local mute/unsubscribe");
                    println!(
                        "RECEIVER_LOCAL_STOP_ACK_MS {}",
                        started.elapsed().as_millis()
                    );
                    assert!(
                        session
                            .set_app_audio_listening_with_permit(&old, queued)
                            .is_err(),
                        "stale queued activation must reject"
                    );
                    assert!(
                        session.listening_app_audio().is_none(),
                        "receiver selection must be cleared after native stop"
                    );
                    Some(receipt)
                } else {
                    None
                };
                mark(dir, &format!("{role}-receiver-cancel"));
                wait(dir, "receiver-reselect").await;
                if let Some(receipt) = stop {
                    let guard = session.mute_handle();
                    let fresh = guard
                        .request_app_audio_listening()
                        .expect("new explicit consent");
                    session
                        .set_app_audio_listening_with_permit(&old, fresh)
                        .expect("new selected stream");
                    guard
                        .stop_app_audio_listening_now(receipt)
                        .expect("old cleanup must not mute newer selection");
                    assert_eq!(session.listening_app_audio().as_deref(), Some(old.as_str()));
                }
                mark(dir, &format!("{role}-receiver-reselect"));
                // The normal media worker deliberately does not process a deafen
                // command until the coordinator independently measures this phase.
                wait(dir, "priority-deafen").await;
                let requested = if role == "b" {
                    let guard = session.mute_handle();
                    let queued_resume = guard.output_intent(false).unwrap();
                    let stop = guard.output_intent(true).unwrap();
                    assert!(
                        guard.request_unmute().is_err(),
                        "priority stop must revoke outgoing microphone consent"
                    );
                    let independent = guard.clone();
                    let (tx, rx) = tokio::sync::oneshot::channel();
                    std::thread::spawn(move || {
                        let _ = tx.send(independent.silence_output_now(stop));
                    });
                    timeout(Duration::from_secs(2), rx)
                        .await
                        .expect("priority native stop deadline")
                        .expect("priority stop channel")
                        .expect("priority stop local receiver postcondition");
                    assert!(
                        session
                            .set_deafened_with_intent(queued_resume)
                            .await
                            .is_err(),
                        "old global resume must not open receiver"
                    );
                    Some(stop)
                } else {
                    None
                };
                mark(dir, &format!("{role}-priority-deafen"));
                wait(dir, "priority-resume").await;
                if let Some(stop) = requested {
                    session
                        .set_deafened_with_intent(stop)
                        .await
                        .expect("main worker finalizes user deafen");
                    assert!(session.is_deafened());
                    let guard = session.mute_handle();
                    let explicit = guard.output_intent(false).unwrap();
                    session
                        .set_deafened_with_intent(explicit)
                        .await
                        .expect("fresh explicit resume");
                    guard
                        .silence_output_now(stop)
                        .expect("stale native cleanup cannot stop an explicitly resumed listener");
                    assert!(
                        session.is_muted(),
                        "resuming speaker output must not reopen the mic"
                    );
                }
                mark(dir, &format!("{role}-priority-resume"));
                wait(dir, "priority-explicit-mic").await;
                if role == "b" {
                    session
                        .set_muted(false)
                        .await
                        .expect("explicit separate microphone action");
                }
                mark(dir, &format!("{role}-priority-explicit-mic"));
            }
        }
        wait(dir, "a-stream-stopped").await;
        mark(dir, &format!("{role}-stream-stopped"));
        wait(dir, "a-stream-republished").await;
        // Re-publication does not silently restart listening to the new SID.
        mark(dir, &format!("{role}-before-reselect"));
        wait(dir, "reselect-stream").await;
        let new = subscribe_audio(&mut session, &publisher).await;
        assert_ne!(new, old);
        mark(dir, &format!("{role}-reselected"));
        wait(dir, "zero-gain").await;
        if role == "b" && participant_gain_supported() {
            session
                .set_participant_mix(
                    &publisher,
                    ParticipantMix {
                        voice_gain: 0,
                        stream_gain: 0,
                        ..mix
                    },
                )
                .unwrap();
        }
        mark(dir, &format!("{role}-zero-gain"));
        wait(dir, "finish-mix").await;
    }
    session.disconnect().await.unwrap();
}
