//! Member signaling is authenticated at the control server, never exposed
//! directly by the upstream self-hosted LiveKit signaling listener.
use super::{calling, forbidden, now, unauthorized, ApiError, ApiResult, ApiState, LiveKit};
use axum::{
    extract::{
        ws::{Message as Down, WebSocket, WebSocketUpgrade},
        FromRequestParts, Request, State,
    },
    http::{header, HeaderMap, StatusCode},
    response::{IntoResponse, Response},
};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use futures_util::{SinkExt, StreamExt};
use hmac::{Hmac, Mac};
use relayhush_core::sfu_member_identity;
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::time::Duration;
use tokio_tungstenite::{
    connect_async_with_config,
    tungstenite::{
        client::IntoClientRequest,
        protocol::{Message as Up, WebSocketConfig},
    },
    MaybeTlsStream, WebSocketStream,
};
use url::Url;

const MAX_REQUEST: usize = 96 * 1024;
const MAX_FRAME: usize = 2 * 1024 * 1024;
const IO_TIMEOUT: Duration = Duration::from_secs(3);

fn unavailable() -> ApiError {
    ApiError(
        StatusCode::SERVICE_UNAVAILABLE,
        "SFU signaling or revocation unavailable",
    )
}

impl LiveKit {
    /// Public client URL is the Relayhush gateway origin. The upstream is
    /// deliberately a separate loopback listener without public signaling.
    pub fn new(
        url: String,
        upstream: String,
        key: String,
        secret: String,
    ) -> Result<Self, &'static str> {
        fn origin(value: &str, private: bool) -> bool {
            let Ok(a) = Url::parse(value) else {
                return false;
            };
            let loopback = a
                .host_str()
                .is_some_and(|h| h == "127.0.0.1" || h == "[::1]");
            (if private {
                a.scheme() == "ws" && loopback && a.port().is_some()
            } else {
                a.scheme() == "wss" || a.scheme() == "ws" && loopback
            }) && a.path() == "/"
                && a.query().is_none()
                && a.fragment().is_none()
                && a.username().is_empty()
                && a.password().is_none()
        }
        if !origin(&url, false)
            || !origin(&upstream, true)
            || url.trim_end_matches('/') == upstream.trim_end_matches('/')
            || key.is_empty()
            || key.len() > 128
            || secret.len() < 32
            || secret.len() > 256
        {
            return Err("invalid or non-private LiveKit upstream/gateway configuration");
        }
        Ok(Self {
            url: url.trim_end_matches('/').to_owned(),
            upstream: upstream.trim_end_matches('/').to_owned(),
            key,
            secret,
        })
    }
}
fn room(space: i64) -> String {
    format!("space-{space}")
}
fn identity(user: i64, lease: &str) -> String {
    let digest = Sha256::digest(lease.as_bytes());
    let suffix: String = digest[..16].iter().map(|b| format!("{b:02x}")).collect();
    format!("user-{user}.{suffix}")
}
fn signed(lk: &LiveKit, claims: Value) -> ApiResult<String> {
    let header = URL_SAFE_NO_PAD.encode(br#"{"alg":"HS256","typ":"JWT"}"#);
    let payload = URL_SAFE_NO_PAD.encode(claims.to_string());
    let data = format!("{header}.{payload}");
    let mut mac =
        Hmac::<Sha256>::new_from_slice(lk.secret.as_bytes()).map_err(|_| unavailable())?;
    mac.update(data.as_bytes());
    Ok(format!(
        "{data}.{}",
        URL_SAFE_NO_PAD.encode(mac.finalize().into_bytes())
    ))
}

/// Persist the issued identity before allowing the signed token to leave.
pub(super) fn mint(
    c: &Connection,
    lk: &LiveKit,
    space: i64,
    user: i64,
    t: i64,
) -> ApiResult<Value> {
    if pending(c, space)? {
        return Err(unavailable());
    }
    let lease: String = c.query_row(
        "SELECT lease FROM calls WHERE space=?1 AND user=?2 AND expires>?3",
        params![space, user, t],
        |r| r.get(0),
    )?;
    let id = identity(user, &lease);
    let name = room(space);
    c.execute("INSERT INTO sfu_admissions(identity,space,user,revoked) VALUES(?1,?2,?3,0) ON CONFLICT(identity) DO NOTHING",params![id,space,user])?;
    if !c.query_row(
        "SELECT revoked=0 FROM sfu_admissions WHERE identity=?1",
        [&id],
        |r| r.get::<_, bool>(0),
    )? {
        return Err(forbidden());
    }
    let token = signed(
        lk,
        json!({"iss":lk.key,"sub":id,"nbf":t-5,"exp":t+120,"video":{"roomJoin":true,"room":name,"canPublish":true,"canSubscribe":true,"canPublishData":false,"canUpdateOwnMetadata":false,"canPublishSources":["microphone","screen_share","screen_share_audio"]}}),
    )?;
    Ok(json!({"url":lk.url,"token":token}))
}

#[derive(Clone, Debug)]
struct Admission {
    identity: String,
    space: i64,
    user: i64,
}
fn claims(lk: &LiveKit, token: &str, t: i64) -> ApiResult<Admission> {
    if token.is_empty() || token.len() > 8192 {
        return Err(unauthorized());
    }
    let mut parts = token.split('.');
    let (Some(h), Some(p), Some(s), None) =
        (parts.next(), parts.next(), parts.next(), parts.next())
    else {
        return Err(unauthorized());
    };
    let raw = URL_SAFE_NO_PAD.decode(s).map_err(|_| unauthorized())?;
    let mut mac =
        Hmac::<Sha256>::new_from_slice(lk.secret.as_bytes()).map_err(|_| unavailable())?;
    mac.update(format!("{h}.{p}").as_bytes());
    mac.verify_slice(&raw).map_err(|_| unauthorized())?;
    fn decode(part: &str) -> ApiResult<Value> {
        serde_json::from_slice(&URL_SAFE_NO_PAD.decode(part).map_err(|_| unauthorized())?)
            .map_err(|_| unauthorized())
    }
    let head = decode(h)?;
    if head["alg"] != "HS256"
        || head
            .as_object()
            .is_none_or(|o| o.keys().any(|k| k != "alg" && k != "typ"))
        || head.get("typ").is_some_and(|x| x != "JWT")
    {
        return Err(unauthorized());
    }
    let v = decode(p)?;
    if v["iss"] != lk.key
        || v["exp"].as_i64().is_none_or(|e| e <= t)
        || v.get("nbf")
            .is_some_and(|n| n.as_i64().is_none_or(|n| n > t + 5))
    {
        return Err(unauthorized());
    }
    let id = v["sub"].as_str().ok_or_else(unauthorized)?;
    let (user, Some(_)) = sfu_member_identity(id).ok_or_else(unauthorized)? else {
        return Err(forbidden());
    };
    let video = &v["video"];
    let name = video["room"].as_str().ok_or_else(unauthorized)?;
    let space: i64 = name
        .strip_prefix("space-")
        .and_then(|x| x.parse().ok())
        .filter(|x| *x > 0 && room(*x) == name)
        .ok_or_else(forbidden)?;
    if video["roomJoin"] != true || video.get("roomAdmin").is_some_and(|x| x != false) {
        return Err(forbidden());
    }
    Ok(Admission {
        identity: id.to_owned(),
        space,
        user,
    })
}
fn admitted(c: &Connection, a: &Admission, t: i64) -> ApiResult<()> {
    calling(c, a.space, a.user, t)?;
    let lease: String = c.query_row(
        "SELECT lease FROM calls WHERE space=?1 AND user=?2 AND expires>?3",
        params![a.space, a.user, t],
        |r| r.get(0),
    )?;
    if identity(a.user, &lease) != a.identity
        || !c
            .query_row(
                "SELECT 1 FROM users WHERE id=?1 AND expires>?2",
                params![a.user, t],
                |r| r.get::<_, i64>(0),
            )
            .optional()?
            .is_some()
        || !c
            .query_row(
                "SELECT revoked=0 FROM sfu_admissions WHERE identity=?1 AND space=?2 AND user=?3",
                params![a.identity, a.space, a.user],
                |r| r.get::<_, bool>(0),
            )
            .optional()?
            .unwrap_or(false)
    {
        return Err(forbidden());
    }
    Ok(())
}
pub(super) use super::sfu_persistence::{mark, mark_expired, pending};

fn agent() -> ureq::Agent {
    ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .timeout_global(Some(IO_TIMEOUT))
            .max_redirects(0)
            .proxy(None)
            .http_status_as_error(false)
            .build(),
    )
}
fn http_origin(lk: &LiveKit) -> ApiResult<String> {
    lk.upstream
        .strip_prefix("ws://")
        .map(|x| format!("http://{x}"))
        .ok_or_else(unavailable)
}
fn admin_request(
    lk: &LiveKit,
    method: &str,
    space: i64,
    id: &str,
) -> ApiResult<(StatusCode, Value)> {
    let t = now();
    if !matches!(method, "RemoveParticipant" | "GetParticipant") {
        return Err(unavailable());
    }
    let token = signed(
        lk,
        json!({"iss":lk.key,"sub":"relayhush-room-admin","nbf":t-5,"exp":t+15,"video":{"room":room(space),"roomAdmin":true}}),
    )?;
    let url = format!("{}/twirp/livekit.RoomService/{method}", http_origin(lk)?);
    let mut response = agent()
        .post(&url)
        .header("Authorization", format!("Bearer {token}"))
        .send_json(json!({"room":room(space),"identity":id}))
        .map_err(|_| unavailable())?;
    let status = response.status();
    let value = response
        .body_mut()
        .with_config()
        .limit(16384)
        .read_json()
        .map_err(|_| unavailable())?;
    Ok((status, value))
}
fn absent(status: StatusCode, v: &Value) -> bool {
    let msg = v["msg"].as_str().unwrap_or("").to_ascii_lowercase();
    status == StatusCode::NOT_FOUND
        && v["code"] == "not_found"
        && (msg.contains("participant") || msg.contains("room"))
}
fn remove(lk: &LiveKit, space: i64, id: &str) -> ApiResult<()> {
    let (status, value) = admin_request(lk, "RemoveParticipant", space, id)?;
    // Only the exact authenticated Twirp reply can acknowledge removal.
    // Read back the same participant: an HTTP 200 without a positive absence
    // confirmation is not enough to clear the durable retry obligation.
    if !(status.is_success() && value.as_object().is_some_and(|o| o.is_empty())
        || absent(status, &value))
    {
        return Err(unavailable());
    }
    let (status, actual) = admin_request(lk, "GetParticipant", space, id)?;
    absent(status, &actual)
        .then_some(())
        .ok_or_else(unavailable)
}
/// A single bounded idempotent deletion. Persistent pending rows survive
/// failures and process restarts. Called from spawn_blocking, never media/UI.
fn flush_one_with(
    c: &Connection,
    space: Option<i64>,
    remove: &mut impl FnMut(i64, &str) -> ApiResult<()>,
) -> ApiResult<()> {
    let next=c.query_row("SELECT identity,space FROM sfu_admissions WHERE revoked=1 AND (?1 IS NULL OR space=?1) ORDER BY last_attempt,rowid LIMIT 1",[space],|r|Ok((r.get::<_,String>(0)?,r.get::<_,i64>(1)?))).optional()?;
    if let Some((id, space)) = next {
        c.execute(
            "UPDATE sfu_admissions SET last_attempt=?2 WHERE identity=?1 AND revoked=1",
            params![id, now()],
        )?;
        remove(space, &id)?;
        c.execute(
            "DELETE FROM sfu_admissions WHERE identity=?1 AND revoked=1",
            [id],
        )?;
    }
    Ok(())
}

/// Periodic retry processes one entry to bound work across all rooms.
pub(super) fn flush_one(c: &Connection, lk: &LiveKit, space: Option<i64>) -> ApiResult<()> {
    flush_one_with(c, space, &mut |room, id| remove(lk, room, id))
}

/// A user explicitly rejoining after an SFU restart must not consume only
/// one stale identity per click. Drain a small room's healthy revocations
/// together, but retain any failed or remaining obligation and deny admission.
fn flush_room_with(
    c: &Connection,
    space: i64,
    mut evict: impl FnMut(i64, &str) -> ApiResult<()>,
) -> ApiResult<()> {
    let start = std::time::Instant::now();
    for _ in 0..16 {
        if !pending(c, space)? {
            return Ok(());
        }
        if start.elapsed() >= Duration::from_secs(1) {
            return Err(unavailable());
        }
        flush_one_with(c, Some(space), &mut evict)?;
    }
    if pending(c, space)? {
        Err(unavailable())
    } else {
        Ok(())
    }
}

pub(super) fn flush_room(c: &Connection, lk: &LiveKit, space: i64) -> ApiResult<()> {
    flush_room_with(c, space, |room, id| remove(lk, room, id))
}

fn credential(headers: &HeaderMap, query: Option<&str>) -> ApiResult<(String, String)> {
    if query.is_some_and(|q| q.len() > MAX_REQUEST) {
        return Err(unauthorized());
    }
    let mut access = None;
    let mut clean = url::form_urlencoded::Serializer::new(String::new());
    let mut count = 0;
    for (name, value) in url::form_urlencoded::parse(query.unwrap_or_default().as_bytes()) {
        count += 1;
        if count > 64 {
            return Err(unauthorized());
        }
        if name == "access_token" {
            if access.replace(value.into_owned()).is_some() {
                return Err(unauthorized());
            }
        } else {
            clean.append_pair(&name, &value);
        }
    }
    let mut hs = headers.get_all(header::AUTHORIZATION).iter();
    let head = hs
        .next()
        .map(|h| {
            h.to_str()
                .ok()
                .and_then(|s| s.strip_prefix("Bearer "))
                .map(str::to_owned)
                .ok_or_else(unauthorized)
        })
        .transpose()?;
    if hs.next().is_some() || head.is_some() && access.is_some() {
        return Err(unauthorized());
    }
    Ok((head.or(access).ok_or_else(unauthorized)?, clean.finish()))
}
async fn retain_revoked_race(state: &ApiState, a: &Admission) {
    // A validated upgrade can race with leave and its first successful
    // RemoveParticipant. If the upstream accepted late, no answer is passed
    // to the revoked client; queue the exact old identity for another removal.
    let db = state.db.clone();
    let a = a.clone();
    let _=tokio::task::spawn_blocking(move||{
        if let Ok(c)=db.lock() {
            if admitted(&c,&a,now()).is_err() {
                let _=c.execute("INSERT INTO sfu_admissions(identity,space,user,revoked) VALUES(?1,?2,?3,1) ON CONFLICT(identity) DO UPDATE SET revoked=1",params![a.identity,a.space,a.user]);
            }
        }
    }).await;
}
async fn new_signal_allowed(state: &ApiState, a: &Admission) -> bool {
    let db = state.db.clone();
    let a = a.clone();
    tokio::task::spawn_blocking(move || {
        db.lock().is_ok_and(|c| {
            admitted(&c, &a, now()).is_ok() && matches!(pending(&c, a.space), Ok(false))
        })
    })
    .await
    .unwrap_or(false)
}
async fn active(state: &ApiState, a: &Admission) -> bool {
    let db = state.db.clone();
    let a = a.clone();
    tokio::task::spawn_blocking(move || db.lock().is_ok_and(|c| admitted(&c, &a, now()).is_ok()))
        .await
        .unwrap_or(false)
}
fn target(lk: &LiveKit, path: &str, query: &str, http: bool) -> ApiResult<String> {
    if !matches!(
        path,
        "/rtc" | "/rtc/v1" | "/rtc/validate" | "/rtc/v1/validate"
    ) {
        return Err(forbidden());
    }
    let base = if http {
        http_origin(lk)?
    } else {
        lk.upstream.clone()
    };
    Ok(format!(
        "{base}{path}{}{}",
        if query.is_empty() { "" } else { "?" },
        query
    ))
}
async fn validate_upstream(
    lk: LiveKit,
    path: String,
    query: String,
    token: String,
) -> ApiResult<StatusCode> {
    tokio::task::spawn_blocking(move || {
        let url = target(&lk, &path, &query, true)?;
        let r = agent()
            .get(&url)
            .header("Authorization", format!("Bearer {token}"))
            .call()
            .map_err(|_| unavailable())?;
        Ok(r.status())
    })
    .await
    .map_err(|_| unavailable())?
}

pub(super) async fn signal(State(state): State<ApiState>, request: Request) -> Response {
    match forward(state, request).await {
        Ok(r) => r,
        Err(e) => e.into_response(),
    }
}
async fn forward(state: ApiState, request: Request) -> ApiResult<Response> {
    let lk = state.livekit.clone().ok_or_else(unavailable)?;
    let (mut parts, _) = request.into_parts();
    let path = parts.uri.path().to_owned();
    let (token, query) = credential(&parts.headers, parts.uri.query())?;
    let a = claims(&lk, &token, now())?;
    if !new_signal_allowed(&state, &a).await {
        return Err(forbidden());
    }
    if path.ends_with("/validate") {
        let status = validate_upstream(lk, path, query, token).await?;
        if !active(&state, &a).await {
            return Err(forbidden());
        }
        return Ok(if status.is_success() {
            (status, "success").into_response()
        } else {
            (status, "signaling unavailable").into_response()
        });
    }
    let upgrade = WebSocketUpgrade::from_request_parts(&mut parts, &state)
        .await
        .map_err(|_| ApiError(StatusCode::BAD_REQUEST, "WebSocket required"))?;
    let permit = state
        .gateway_slots
        .clone()
        .try_acquire_owned()
        .map_err(|_| ApiError(StatusCode::TOO_MANY_REQUESTS, "SFU gateway busy"))?;
    let mut upstream = target(&lk, &path, &query, false)?
        .into_client_request()
        .map_err(|_| unavailable())?;
    upstream.headers_mut().insert(
        header::AUTHORIZATION,
        format!("Bearer {token}")
            .parse()
            .map_err(|_| unauthorized())?,
    );
    let config = WebSocketConfig::default()
        .max_message_size(Some(MAX_FRAME))
        .max_frame_size(Some(MAX_FRAME));
    let (mut ws, _) = tokio::time::timeout(
        IO_TIMEOUT,
        connect_async_with_config(upstream, Some(config), false),
    )
    .await
    .map_err(|_| unavailable())?
    .map_err(|_| unavailable())?;
    if !active(&state, &a).await {
        let _ = tokio::time::timeout(IO_TIMEOUT, ws.close(None)).await;
        retain_revoked_race(&state, &a).await;
        return Err(forbidden());
    }
    Ok(upgrade
        .max_message_size(MAX_FRAME)
        .max_frame_size(MAX_FRAME)
        .on_upgrade(move |client| async move {
            let _permit = permit;
            bridge(client, ws, state, a).await;
        }))
}
async fn bridge(
    mut down: WebSocket,
    mut up: WebSocketStream<MaybeTlsStream<tokio::net::TcpStream>>,
    state: ApiState,
    a: Admission,
) {
    let mut tick = tokio::time::interval(Duration::from_millis(500));
    if !active(&state, &a).await {
        let _ = tokio::time::timeout(IO_TIMEOUT, up.close(None)).await;
        retain_revoked_race(&state, &a).await;
        return;
    }
    loop {
        tokio::select! {
            _=tick.tick()=>if !active(&state,&a).await{break},
            message=down.next()=>{
                let Some(Ok(message))=message else{break};
                let out=match message{Down::Text(t)=>Up::Text(t.as_str().into()),Down::Binary(b)=>Up::Binary(b),Down::Ping(_)|Down::Pong(_)=>continue,Down::Close(_)=>break};
                if !matches!(tokio::time::timeout(IO_TIMEOUT,up.send(out)).await,Ok(Ok(()))){break}
            }
            message=up.next()=>{
                let Some(Ok(message))=message else{break};
                let out=match message{Up::Text(t)=>Down::Text(t.as_str().into()),Up::Binary(b)=>Down::Binary(b),Up::Ping(_)|Up::Pong(_)=>continue,Up::Close(_)=>break,Up::Frame(_)=>break};
                if !matches!(tokio::time::timeout(IO_TIMEOUT,down.send(out)).await,Ok(Ok(()))){break}
            }
        }
    }
    let _ = tokio::time::timeout(IO_TIMEOUT, up.close(None)).await;
    let _ = tokio::time::timeout(IO_TIMEOUT, down.send(Down::Close(None))).await;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejoin_drains_all_stale_leases_but_never_clears_failed_evictions() {
        let c = Connection::open_in_memory().unwrap();
        c.execute_batch("CREATE TABLE sfu_admissions(identity TEXT PRIMARY KEY,space INTEGER NOT NULL,user INTEGER NOT NULL,revoked INTEGER NOT NULL,last_attempt INTEGER NOT NULL DEFAULT 0);
          INSERT INTO sfu_admissions(identity,space,user,revoked) VALUES('a',1,1,1),('b',1,2,1),('c',1,3,0),('d',2,4,1);").unwrap();
        let mut removed = Vec::new();
        let res = flush_room_with(&c, 1, |_, id| {
            removed.push(id.to_owned());
            if id == "b" {
                Err(unavailable())
            } else {
                Ok(())
            }
        });
        assert!(res.is_err());
        assert_eq!(removed, ["a", "b"]);
        assert!(pending(&c, 1).unwrap());
        flush_room_with(&c, 1, |_, id| {
            assert_eq!(id, "b");
            Ok(())
        })
        .unwrap();
        assert!(!pending(&c, 1).unwrap());
        assert!(pending(&c, 2).unwrap());
        assert_eq!(
            c.query_row(
                "SELECT revoked FROM sfu_admissions WHERE identity='c'",
                [],
                |r| r.get::<_, i64>(0)
            )
            .unwrap(),
            0
        );
    }
}
