//! Explicit same-consumer process transport evidence; not the ordinary GUI or an installation mode.
use relayhush_desktop::{Controller, Endpoint, Reply, Request, Worker};
use relayhush_media::{
    DiagnosticTransportProof, ScreenGeometry, VoiceSession, diagnostic::LocalIsolation,
};
use serde::Deserialize;
use std::{
    path::{Path, PathBuf},
    time::Duration,
};
use tokio::time::{Instant, sleep, timeout};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Fixture {
    role: String,
    endpoint: String,
    token: String,
    user: i64,
    peer: i64,
    space: i64,
    host_identity: u64,
    local_identity: u64,
    loopback_only: bool,
}
struct Api {
    worker: Worker,
    control: Controller,
    endpoint: Endpoint,
    token: String,
}
impl Api {
    fn ask(&mut self, req: Request) -> Result<Reply, &'static str> {
        let ticket = self.control.begin(req.clone()).ok_or("API_BUSY")?;
        self.worker
            .try_request(ticket, req, self.endpoint.clone(), Some(self.token.clone()))
            .map_err(|_| "API_QUEUE")?;
        let (actual, result) = self
            .worker
            .results
            .recv_timeout(Duration::from_secs(10))
            .map_err(|_| "API_TIMEOUT")?;
        if actual != ticket || !self.control.accept(actual) {
            return Err("API_STALE");
        };
        result.map_err(|_| "API_REJECTED")
    }
}
fn marker(root: &Path, label: &str) -> Result<(), &'static str> {
    let path = root.join(label);
    std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "MARKER_WRITE")?;
    Ok(())
}
async fn wait(root: &Path, label: &str) -> Result<(), &'static str> {
    timeout(Duration::from_secs(25), async {
        while !root.join(label).is_file() {
            sleep(Duration::from_millis(40)).await;
        }
    })
    .await
    .map_err(|_| "MARKER_TIMEOUT")
}
fn tone(freq: f64, offset: usize) -> Vec<i16> {
    (0..480)
        .map(|i| {
            (6000.0 * (std::f64::consts::TAU * freq * (offset + i) as f64 / 48000.0).sin()) as i16
        })
        .collect()
}
fn amplitude(samples: &[i16], hz: f64) -> f64 {
    if samples.is_empty() {
        return 0.0;
    }
    let p = std::f64::consts::TAU * hz / 48000.0;
    let a = samples
        .iter()
        .enumerate()
        .map(|(i, &v)| f64::from(v) * (p * i as f64).cos())
        .sum::<f64>();
    let b = samples
        .iter()
        .enumerate()
        .map(|(i, &v)| f64::from(v) * (p * i as f64).sin())
        .sum::<f64>();
    2.0 * a.hypot(b) / samples.len() as f64
}
fn check_proof(proof: DiagnosticTransportProof, role: &str) -> bool {
    proof.local_ice_dtls
        && proof.opus_sent > 0
        && proof.opus_received > 0
        && if role == "a" {
            proof.vp8_sent > 0
        } else {
            proof.vp8_received > 0
        }
}

pub fn run(args: &[String]) -> Result<(), &'static str> {
    if args.len() != 1
        || !std::env::var("RELAYHUSH_ISOLATED_MEDIA_EVIDENCE").is_ok_and(|v| v == "1")
    {
        return Err("EXPLICIT_FIXTURE_REQUIRED");
    }
    let file = PathBuf::from(&args[0]);
    let meta = std::fs::symlink_metadata(&file).map_err(|_| "FIXTURE_MISSING")?;
    if !meta.is_file() || meta.file_type().is_symlink() || meta.len() > 16 * 1024 {
        return Err("FIXTURE_INVALID");
    };
    let file = file.canonicalize().map_err(|_| "FIXTURE_INVALID")?;
    let root = file.parent().ok_or("FIXTURE_INVALID")?.to_path_buf();
    let fixture: Fixture =
        serde_json::from_slice(&std::fs::read(&file).map_err(|_| "FIXTURE_READ")?)
            .map_err(|_| "FIXTURE_INVALID")?;
    if !matches!(fixture.role.as_str(), "a" | "b")
        || fixture.user <= 0
        || fixture.peer <= 0
        || fixture.peer == fixture.user
        || fixture.space <= 0
        || fixture.token.is_empty()
        || fixture.token.len() > 512
    {
        return Err("FIXTURE_INVALID");
    }
    // Reject DNS names, arbitrary schemes/ports/paths, credentials and proxies before any request.
    let url = url::Url::parse(&fixture.endpoint).map_err(|_| "NONLOCAL_ENDPOINT")?;
    if url.scheme() != "http"
        || url.host_str() != Some("127.0.0.1")
        || url.port().is_none_or(|p| p == 0)
    {
        return Err("NONLOCAL_ENDPOINT");
    }
    let endpoint = Endpoint::parse(&fixture.endpoint).map_err(|_| "NONLOCAL_ENDPOINT")?;
    let isolation = LocalIsolation::verify(
        fixture.host_identity,
        fixture.local_identity,
        fixture.loopback_only,
    )
    .map_err(|_| "NO_UPLINK_PROOF_REQUIRED")?;
    println!("EXACT_DESKTOP_DIAGNOSTIC_ISOLATION_VERIFIED_DEVICE_FREE");
    let runtime = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .map_err(|_| "RUNTIME")?;
    runtime.block_on(run_async(fixture, root, endpoint, isolation))
}
async fn run_async(
    f: Fixture,
    root: PathBuf,
    endpoint: Endpoint,
    isolation: LocalIsolation,
) -> Result<(), &'static str> {
    let role = f.role.as_str();
    let me = if role == "a" { 400.0 } else { 700.0 };
    let other = if role == "a" { 700.0 } else { 400.0 };
    let mut api = Api {
        worker: Worker::spawn(|| {}),
        control: Controller::default(),
        endpoint,
        token: f.token,
    };
    match api.ask(Request::Me)? {
        Reply::Account(a) if a.user_id == f.user => {}
        _ => return Err("ACCOUNT_SCOPE"),
    }
    let lease = match api.ask(Request::CallJoin(f.space))? {
        Reply::CallJoined(l) if !l.lease.is_empty() => l.lease,
        _ => return Err("LEASE"),
    };
    let grant = match api.ask(Request::CallToken(f.space, lease.clone()))? {
        Reply::CallToken(t) => t,
        _ => return Err("MEDIA_GRANT"),
    };
    let mut session =
        VoiceSession::connect_isolated_diagnostic(&grant.url, &grant.token, &isolation)
            .await
            .map_err(|_| "SFU_CONNECT")?;
    if !session.is_muted()
        || !session.recording_devices().is_empty()
        || !session.playout_devices().is_empty()
    {
        return Err("DEVICE_BOUNDARY");
    }
    let peer = timeout(Duration::from_secs(15), async {
        loop {
            let identities = session.participants();
            if identities.len() == 1
                && relayhush_core::sfu_member_identity(&identities[0])
                    .is_some_and(|(uid, suffix)| uid == f.peer && suffix.is_some())
            {
                break identities[0].clone();
            }
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .map_err(|_| "AUTHENTICATED_ROSTER")?;
    marker(&root, &format!("{role}-joined"))?;
    wait(&root, "start").await?;
    let permit = session
        .mute_handle()
        .request_unmute()
        .map_err(|_| "MIC_PERMIT")?;
    session
        .unmute_with_permit(permit)
        .await
        .map_err(|_| "MIC_PUBLISH")?;
    let screen = if role == "a" {
        Some(
            session
                .start_screen_share(
                    ScreenGeometry::new(320, 240, 10).map_err(|_| "SCREEN_GEOMETRY")?,
                )
                .await
                .map_err(|_| "SCREEN_PUBLISH")?,
        )
    } else {
        None
    };
    marker(&root, &format!("{role}-published"))?;
    let start = Instant::now();
    let mut offset = 0usize;
    let mut next_screen = Instant::now();
    let mut remote_mic = None;
    let mut received = Vec::new();
    let mut remote_screen = None;
    let mut green = false;
    let mut red = false;
    let mut proof = DiagnosticTransportProof::default();
    let mut last_stats = Instant::now();
    loop {
        if start.elapsed() > Duration::from_secs(25) {
            return Err("REAL_DECODE_OR_RTP_TIMEOUT");
        }
        session
            .push_isolated_diagnostic_pcm(permit, &tone(me, offset))
            .await
            .map_err(|_| "MIC_PUSH")?;
        offset = offset.wrapping_add(480);
        if let Some(p) = screen
            && Instant::now() >= next_screen
        {
            let color = if (start.elapsed().as_millis() / 700).is_multiple_of(2) {
                [16, 230, 16, 255]
            } else {
                [16, 16, 230, 255]
            };
            session
                .push_screen_bgra(p, &color.repeat(320 * 240), 320 * 4)
                .map_err(|_| "SCREEN_PUSH")?;
            next_screen = Instant::now() + Duration::from_millis(100);
        }
        if remote_mic.is_none() {
            remote_mic = session
                .isolated_diagnostic_remote_microphone(&peer)
                .map_err(|_| "REMOTE_MIC")?;
        }
        if let Some(receiver) = &mut remote_mic
            && received.len() < 96000
            && let Ok(Some(mut pcm)) = timeout(Duration::from_millis(4), receiver.next_pcm()).await
        {
            received.append(&mut pcm);
        }
        if role == "b"
            && remote_screen.is_none()
            && let Some(s) = session
                .available_screens()
                .into_iter()
                .find(|s| s.participant == peer)
        {
            remote_screen = Some(
                session
                    .open_screen_receiver(&s.track_sid)
                    .await
                    .map_err(|_| "SCREEN_SUBSCRIBE")?,
            );
        }
        if let Some(receiver) = &mut remote_screen
            && let Ok(Ok(Some(frame))) =
                timeout(Duration::from_millis(4), receiver.next_frame()).await
        {
            if (frame.width, frame.height) != (320, 240) {
                return Err("SCREEN_GEOMETRY_DECODE");
            };
            let px = &frame.bgra[(120 * 320 + 160) * 4..];
            green |= px[1] > 170 && px[2] < 60 && px[0] < 60;
            red |= px[2] > 170 && px[1] < 60 && px[0] < 60;
        }
        if last_stats.elapsed() > Duration::from_secs(2)
            && received.len() >= 48000
            && (role == "a" || (green && red))
        {
            if let Ok(p) = session
                .isolated_diagnostic_transport_proof(&isolation)
                .await
            {
                proof = p
            };
            last_stats = Instant::now();
        }
        let decoded = received.len() >= 48000
            && amplitude(&received, other) > 40.0
            && amplitude(&received, other) > 2.0 * amplitude(&received, me);
        let verified = decoded && (role == "a" || (green && red)) && check_proof(proof, role);
        let ready = root.join(format!("{role}-verified"));
        if verified && !ready.exists() {
            marker(&root, &format!("{role}-verified"))?;
        }
        if ready.exists() && root.join("a-verified").is_file() && root.join("b-verified").is_file()
        {
            break;
        }
        sleep(Duration::from_millis(8)).await;
    }
    let decoded_amp = amplitude(&received, other);
    let mut revoked_silent = false;
    if role == "a" {
        if !matches!(
            api.ask(Request::CallLeave(f.space, lease.clone()))?,
            Reply::CallLeft
        ) {
            return Err("LEASE_CLOSE");
        }
        if api
            .ask(Request::CallHeartbeat(f.space, lease.clone()))
            .is_ok()
        {
            return Err("LEASE_NOT_REVOKED");
        }
        session
            .mute_handle()
            .stop_all_now()
            .map_err(|_| "LOCAL_REVOKE")?;
        if session
            .push_isolated_diagnostic_pcm(permit, &tone(me, 0))
            .await
            .is_ok()
            || screen.is_some_and(|p| {
                session
                    .push_screen_bgra(p, &vec![0; 320 * 240 * 4], 320 * 4)
                    .is_ok()
            })
        {
            return Err("REVOKED_SOURCE_ACCEPTED");
        }
        session.disconnect().await.map_err(|_| "CLOSE")?;
        marker(&root, "a-revoked")?;
    } else {
        wait(&root, "a-revoked").await?;
        // Drain in-flight decoder data, then verify no new remote voice/screen content.
        let until = Instant::now() + Duration::from_millis(700);
        while Instant::now() < until {
            if let Some(r) = &mut remote_mic {
                let _ = timeout(Duration::from_millis(25), r.next_pcm()).await;
            }
            if let Some(r) = &mut remote_screen {
                let _ = timeout(Duration::from_millis(25), r.next_frame()).await;
            }
            sleep(Duration::from_millis(20)).await;
        }
        let until = Instant::now() + Duration::from_secs(2);
        let mut tail = Vec::new();
        let mut new_screen = false;
        while Instant::now() < until {
            if let Some(r) = &mut remote_mic
                && let Ok(Some(mut pcm)) = timeout(Duration::from_millis(40), r.next_pcm()).await
            {
                tail.append(&mut pcm);
            }
            if let Some(r) = &mut remote_screen
                && matches!(
                    timeout(Duration::from_millis(25), r.next_frame()).await,
                    Ok(Ok(Some(_)))
                )
            {
                new_screen = true;
            }
            sleep(Duration::from_millis(20)).await;
        }
        if amplitude(&tail, other) > 70.0 || new_screen {
            return Err("REMOTE_REVOKE_NOT_SILENT");
        };
        revoked_silent = true;
        session
            .mute_handle()
            .stop_all_now()
            .map_err(|_| "LOCAL_REVOKE")?;
        if session
            .push_isolated_diagnostic_pcm(permit, &tone(me, 0))
            .await
            .is_ok()
        {
            return Err("REVOKED_SOURCE_ACCEPTED");
        }
        if !matches!(
            api.ask(Request::CallLeave(f.space, lease))?,
            Reply::CallLeft
        ) {
            return Err("LEASE_CLOSE");
        };
        session.disconnect().await.map_err(|_| "CLOSE")?;
    }
    let evidence = serde_json::json!({"role":role,"actual_server_lease":true,"device_free":true,"local_ice_dtls":proof.local_ice_dtls,"opus_sent_packets":proof.opus_sent,"opus_received_packets":proof.opus_received,"vp8_sent_packets":proof.vp8_sent,"vp8_received_packets":proof.vp8_received,"decoded_audio_amplitude":decoded_amp,"decoded_changing_screen":role=="b"&&green&&red,"revoked_local_source_blocked":true,"remote_revoke_silent":revoked_silent});
    let path = root.join(format!("{role}-evidence.json"));
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)
        .map_err(|_| "EVIDENCE_WRITE")?;
    use std::io::Write;
    file.write_all(evidence.to_string().as_bytes())
        .map_err(|_| "EVIDENCE_WRITE")?;
    println!("EXACT_DESKTOP_ISOLATED_OPUS_VP8_AUTH_REVOKE_PASS role={role}");
    Ok(())
}
