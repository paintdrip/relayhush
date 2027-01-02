use axum::{
    body::{to_bytes, Body},
    http::{Request, StatusCode},
    Router,
};
use relayhush_server::{app, Settings};
use serde_json::{json, Value};
use tower::ServiceExt;
async fn req(
    a: &Router,
    method: &str,
    path: &str,
    token: &str,
    value: Value,
) -> (StatusCode, Value) {
    let mut b = Request::builder()
        .method(method)
        .uri(path)
        .header("content-type", "application/json");
    if !token.is_empty() {
        b = b.header("authorization", format!("Bearer {token}"));
    }
    let response = a
        .clone()
        .oneshot(b.body(Body::from(value.to_string())).unwrap())
        .await
        .unwrap();
    let status = response.status();
    let body = to_bytes(response.into_body(), 1_000_000).await.unwrap();
    (status, serde_json::from_slice(&body).unwrap_or(Value::Null))
}
async fn register(a: &Router, name: &str) -> (i64, String) {
    let (s, v) = req(a, "POST", "/api/register", "", json!({"name":name})).await;
    assert_eq!(s, 200);
    (
        v["user_id"].as_i64().unwrap(),
        v["token"].as_str().unwrap().into(),
    )
}
async fn scoped_signal(a: &Router, base: &str, token: &str, mut payload: Value) -> Value {
    let (_, route) = req(a, "GET", &format!("{base}/route"), token, Value::Null).await;
    payload["lease"] = route["lease"].clone();
    payload["route_epoch"] = route["route_epoch"].clone();
    payload
}
async fn current_opt_in(a: &Router, base: &str, token: &str, lease: &Value) -> Value {
    let (_, route) = req(a, "GET", &format!("{base}/route"), token, Value::Null).await;
    json!({"direct":true,"lease":lease,"route_epoch":route["route_epoch"]})
}
async fn leave_current(a: &Router, base: &str, token: &str) {
    let (_, route) = req(a, "GET", &format!("{base}/route"), token, Value::Null).await;
    assert_eq!(
        req(
            a,
            "POST",
            &format!("{base}/leave"),
            token,
            json!({"lease":route["lease"]})
        )
        .await
        .0,
        200
    );
}
#[tokio::test]
async fn membership_and_single_use_invite() {
    let a = app(Settings::memory()).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (_, bob) = register(&a, "Bob").await;
    let (_, eve) = register(&a, "Eve").await;
    assert_ne!(alice, bob);
    assert_eq!(
        req(&a, "GET", "/api/spaces", "invalid", Value::Null)
            .await
            .0,
        401
    );
    let (s, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    assert_eq!(s, 200);
    let id = v["id"].as_i64().unwrap();
    let m = format!("/api/spaces/{id}/messages");
    let i = format!("/api/spaces/{id}/invite");
    assert_eq!(req(&a, "GET", &m, &bob, Value::Null).await.0, 403);
    assert_eq!(req(&a, "POST", &i, &bob, json!({})).await.0, 403);
    let (s, v) = req(&a, "POST", &i, &alice, json!({})).await;
    assert_eq!(s, 200);
    let code = v["code"].as_str().unwrap();
    assert_eq!(
        req(&a, "POST", "/api/join", &bob, json!({"code":code}))
            .await
            .0,
        200
    );
    assert_ne!(
        req(&a, "POST", "/api/join", &eve, json!({"code":code}))
            .await
            .0,
        200
    );
    assert_eq!(
        req(&a, "POST", &m, &alice, json!({"text":"hello"})).await.0,
        200
    );
    let (s, v) = req(&a, "GET", &m, &bob, Value::Null).await;
    assert_eq!(s, 200);
    assert_eq!(v[0]["text"], "hello");
    assert_eq!(req(&a, "GET", &m, &eve, Value::Null).await.0, 403);
}
#[tokio::test]
async fn signals_require_call_members_and_reject_direct() {
    let a = app(Settings::memory()).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (bid, bob) = register(&a, "Bob").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let base = format!("/api/spaces/{id}/call");
    let (_, v) = req(
        &a,
        "POST",
        &format!("/api/spaces/{id}/invite"),
        &alice,
        json!({}),
    )
    .await;
    req(&a, "POST", "/api/join", &bob, json!({"code":v["code"]})).await;
    let signal = format!("{base}/signal");
    let payload = json!({"recipient":bid,"kind":"candidate","payload":"candidate:1 1 UDP 1 1.2.3.4 1234 typ relay","nonce":"one"});
    assert_eq!(
        req(&a, "POST", &signal, &alice, payload.clone()).await.0,
        403
    );
    for t in [&alice, &bob] {
        assert_eq!(
            req(&a, "POST", &format!("{base}/join"), t, json!({}))
                .await
                .0,
            200
        );
    }
    let payload = scoped_signal(&a, &base, &alice, payload).await;
    let host = json!({"recipient":bid,"kind":"candidate","payload":"candidate:1 1 UDP 1 192.168.1.2 1234 typ host","nonce":"other"});
    assert_eq!(
        req(
            &a,
            "POST",
            &signal,
            &alice,
            scoped_signal(&a, &base, &alice, host).await
        )
        .await
        .0,
        400
    );
    let overlapping = json!({"recipient":bid,"kind":"candidate","payload":"candidate:1 1 UDP 1 1.2.3.4 1234 typ relay typ host","nonce":"overlap"});
    assert_eq!(
        req(
            &a,
            "POST",
            &signal,
            &alice,
            scoped_signal(&a, &base, &alice, overlapping).await
        )
        .await
        .0,
        400
    );
    let offer = json!({"recipient":bid,"kind":"offer","payload":"v=0\r\no=- 100 2 IN IP4 0.0.0.0\r\nc=IN IP4 0.0.0.0\r\na=rtcp:9 IN IP4 0.0.0.0\r\n","nonce":"placeholder"});
    assert_eq!(
        req(
            &a,
            "POST",
            &signal,
            &alice,
            scoped_signal(&a, &base, &alice, offer).await
        )
        .await
        .0,
        200
    );
    let leak = json!({"recipient":bid,"kind":"offer","payload":"v=0\r\na=rtcp:9 IN IP4 192.168.1.2\r\n","nonce":"direct-rtcp"});
    assert_eq!(
        req(
            &a,
            "POST",
            &signal,
            &alice,
            scoped_signal(&a, &base, &alice, leak).await
        )
        .await
        .0,
        400
    );
    assert_eq!(
        req(&a, "POST", &signal, &alice, payload.clone()).await.0,
        200
    );
    assert_eq!(req(&a, "POST", &signal, &alice, payload).await.0, 409);
    let (s, v) = req(
        &a,
        "GET",
        &format!("{base}/events?after=0"),
        &bob,
        Value::Null,
    )
    .await;
    assert_eq!(s, 200);
    assert_eq!(v[0]["kind"], "offer");
    assert_eq!(v[1]["kind"], "candidate");
}
#[tokio::test]
async fn persisted_chat_survives_restart() {
    let p = std::env::temp_dir().join(format!("relayhush-{}.db", rand::random::<u64>()));
    let a = app(Settings::file(p.clone())).unwrap();
    let (_, token) = register(&a, "Alice").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &token, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let m = format!("/api/spaces/{id}/messages");
    assert_eq!(
        req(&a, "POST", &m, &token, json!({"text":"persisted"}))
            .await
            .0,
        200
    );
    drop(a);
    let a = app(Settings::file(p.clone())).unwrap();
    let (s, v) = req(&a, "GET", &m, &token, Value::Null).await;
    assert_eq!(s, 200);
    assert_eq!(v[0]["text"], "persisted");
    drop(a);
    std::fs::remove_file(p).unwrap();
}
#[tokio::test]
async fn direct_consent_is_mutual_lease_bound_and_group_sticky() {
    let a = app(Settings::memory()).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (bid, bob) = register(&a, "Bob").await;
    let (_, eve) = register(&a, "Eve").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let base = format!("/api/spaces/{id}/call");
    for t in [&bob, &eve] {
        let (_, v) = req(
            &a,
            "POST",
            &format!("/api/spaces/{id}/invite"),
            &alice,
            json!({}),
        )
        .await;
        assert_eq!(
            req(&a, "POST", "/api/join", t, json!({"code":v["code"]}))
                .await
                .0,
            200
        );
    }
    let (_, al) = req(&a, "POST", &format!("{base}/join"), &alice, json!({})).await;
    let (_, bl) = req(&a, "POST", &format!("{base}/join"), &bob, json!({})).await;
    let (s, v) = req(&a, "GET", &format!("{base}/route"), &alice, Value::Null).await;
    assert_eq!(s, 200);
    assert_eq!(v["route"], "relay");
    let consent = format!("{base}/consent");
    let route = format!("{base}/route");
    let sign = format!("{base}/signal");
    assert_eq!(
        req(
            &a,
            "POST",
            &consent,
            &alice,
            current_opt_in(&a, &base, &alice, &al["lease"]).await
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(&a, "GET", &route, &bob, Value::Null).await.1["route"],
        "relay"
    );
    assert_eq!(req(&a,"POST",&sign,&alice,scoped_signal(&a,&base,&alice,json!({"recipient":bid,"kind":"candidate","payload":"candidate:1 1 UDP 1 192.168.1.2 1234 typ host","nonce":"one"})).await).await.0,400);
    assert_eq!(
        req(
            &a,
            "POST",
            &consent,
            &bob,
            current_opt_in(&a, &base, &bob, &bl["lease"]).await
        )
        .await
        .0,
        200
    );
    let (_, v) = req(&a, "GET", &route, &alice, Value::Null).await;
    assert_eq!(v["route"], "direct");
    let signal = json!({"recipient":bid,"kind":"candidate","payload":"candidate:1 1 UDP 1 192.168.1.2 1234 typ host","nonce":"two","lease":al["lease"],"route_epoch":v["route_epoch"]});
    assert_eq!(req(&a, "POST", &sign, &alice, signal.clone()).await.0, 200);
    assert_eq!(
        req(
            &a,
            "POST",
            &consent,
            &bob,
            json!({"direct":false,"lease":bl["lease"]})
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "relay"
    );
    assert_eq!(
        req(
            &a,
            "GET",
            &format!("{base}/events?after=0"),
            &bob,
            Value::Null
        )
        .await
        .1,
        json!([])
    );
    assert_eq!(req(&a, "POST", &sign, &alice, signal.clone()).await.0, 409);
    leave_current(&a, &base, &bob).await;
    let (_, bl2) = req(&a, "POST", &format!("{base}/join"), &bob, json!({})).await;
    assert_ne!(bl["lease"], bl2["lease"]);
    assert_eq!(
        req(
            &a,
            "POST",
            &consent,
            &bob,
            current_opt_in(&a, &base, &bob, &bl["lease"]).await
        )
        .await
        .0,
        409
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &consent,
            &bob,
            current_opt_in(&a, &base, &bob, &bl2["lease"]).await
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "relay"
    );
    req(
        &a,
        "POST",
        &consent,
        &alice,
        current_opt_in(&a, &base, &alice, &al["lease"]).await,
    )
    .await;
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "direct"
    );
    req(&a, "POST", &format!("{base}/join"), &eve, json!({})).await;
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "sfu"
    );
    leave_current(&a, &base, &eve).await;
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "sfu"
    );
    assert_eq!(req(&a, "POST", &sign, &alice, signal).await.0, 409);
    for t in [&alice, &bob] {
        leave_current(&a, &base, t).await;
    }
    req(&a, "POST", &format!("{base}/join"), &alice, json!({})).await;
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "relay"
    );
}
#[tokio::test]
async fn expired_lease_clears_consent_before_new_join() {
    let p = std::env::temp_dir().join(format!("relayhush-lease-{}.db", rand::random::<u64>()));
    let a = app(Settings::file(p.clone())).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (bid, bob) = register(&a, "Bob").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let base = format!("/api/spaces/{id}/call");
    let (_, v) = req(
        &a,
        "POST",
        &format!("/api/spaces/{id}/invite"),
        &alice,
        json!({}),
    )
    .await;
    req(&a, "POST", "/api/join", &bob, json!({"code":v["code"]})).await;
    let (_, al) = req(&a, "POST", &format!("{base}/join"), &alice, json!({})).await;
    let (_, bl) = req(&a, "POST", &format!("{base}/join"), &bob, json!({})).await;
    for (token, lease) in [(&alice, &al["lease"]), (&bob, &bl["lease"])] {
        assert_eq!(
            req(
                &a,
                "POST",
                &format!("{base}/consent"),
                token,
                current_opt_in(&a, &base, token, lease).await
            )
            .await
            .0,
            200
        );
    }
    let route = format!("{base}/route");
    assert_eq!(
        req(&a, "GET", &route, &alice, Value::Null).await.1["route"],
        "direct"
    );
    let db = rusqlite::Connection::open(&p).unwrap();
    db.execute("UPDATE calls SET expires=0 WHERE user=?1", [bid])
        .unwrap();
    drop(db);
    let (s, v) = req(&a, "GET", &route, &alice, Value::Null).await;
    assert_eq!(s, 200);
    assert_eq!(v["route"], "relay");
    assert_eq!(v["members"][0]["direct"], false);
    assert_eq!(req(&a, "GET", &route, &bob, Value::Null).await.0, 403);
    let (_, v) = req(&a, "POST", &format!("{base}/join"), &bob, json!({})).await;
    assert_ne!(v["lease"], bl["lease"]);
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/consent"),
            &bob,
            current_opt_in(&a, &base, &bob, &bl["lease"]).await
        )
        .await
        .0,
        409
    );
    drop(a);
    std::fs::remove_file(p).unwrap();
}
#[tokio::test]
async fn relay_epoch_and_lease_reject_stale_requests_after_peer_swap() {
    let a = app(Settings::memory()).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (bid, bob) = register(&a, "Bob").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let base = format!("/api/spaces/{id}/call");
    let (_, v) = req(
        &a,
        "POST",
        &format!("/api/spaces/{id}/invite"),
        &alice,
        json!({}),
    )
    .await;
    req(&a, "POST", "/api/join", &bob, json!({"code":v["code"]})).await;
    let (_, al) = req(&a, "POST", &format!("{base}/join"), &alice, json!({})).await;
    let (_, bl) = req(&a, "POST", &format!("{base}/join"), &bob, json!({})).await;
    let (_, r) = req(&a, "GET", &format!("{base}/route"), &alice, Value::Null).await;
    let old = json!({"recipient":bid,"kind":"candidate","payload":"candidate:1 1 UDP 1 1.2.3.4 1234 typ relay","nonce":"one","lease":al["lease"],"route_epoch":r["route_epoch"]});
    assert_eq!(
        req(&a, "POST", &format!("{base}/signal"), &alice, old.clone())
            .await
            .0,
        200
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/leave"),
            &bob,
            json!({"lease":"old"})
        )
        .await
        .0,
        409
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/heartbeat"),
            &bob,
            json!({"lease":bl["lease"]})
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/leave"),
            &bob,
            json!({"lease":bl["lease"]})
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/heartbeat"),
            &bob,
            json!({"lease":bl["lease"]})
        )
        .await
        .0,
        403
    );
    let (_, bl2) = req(&a, "POST", &format!("{base}/join"), &bob, json!({})).await;
    assert_ne!(bl["lease"], bl2["lease"]);
    let (_, r2) = req(&a, "GET", &format!("{base}/route"), &alice, Value::Null).await;
    assert_eq!(r2["route"], "relay");
    assert_ne!(r["route_epoch"], r2["route_epoch"]);
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/consent"),
            &alice,
            json!({"direct":true,"lease":al["lease"],"route_epoch":r["route_epoch"]})
        )
        .await
        .0,
        409
    );
    assert_eq!(
        req(&a, "POST", &format!("{base}/signal"), &alice, old)
            .await
            .0,
        409
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/leave"),
            &bob,
            json!({"lease":bl["lease"]})
        )
        .await
        .0,
        409
    );
}
#[cfg(feature = "sfu-gateway")]
#[tokio::test]
async fn sfu_token_requires_explicit_route_and_limited_grants() {
    use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
    use hmac::{Hmac, Mac};
    use sha2::Sha256;
    let mut settings = Settings::memory();
    let secret = "local-test-key-for-signing-only-012345";
    settings.livekit = Some(
        relayhush_server::LiveKit::new(
            "ws://127.0.0.1:8080".into(),
            "ws://127.0.0.1:7880".into(),
            "test-local".into(),
            secret.into(),
        )
        .unwrap(),
    );
    let a = app(settings).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let base = format!("/api/spaces/{id}/call");
    let (_, lease) = req(&a, "POST", &format!("{base}/join"), &alice, json!({})).await;
    let path = format!("{base}/token");
    assert_eq!(
        req(&a, "POST", &path, &alice, json!({"lease":lease["lease"]}))
            .await
            .0,
        409
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &path,
            &alice,
            json!({"lease":"old","mode":"sfu"})
        )
        .await
        .0,
        409
    );
    let (status, v) = req(
        &a,
        "POST",
        &path,
        &alice,
        json!({"lease":lease["lease"],"mode":"sfu"}),
    )
    .await;
    assert_eq!(status, 200);
    let parts: Vec<&str> = v["token"].as_str().unwrap().split('.').collect();
    assert_eq!(parts.len(), 3);
    let claims: Value = serde_json::from_slice(&URL_SAFE_NO_PAD.decode(parts[1]).unwrap()).unwrap();
    assert_eq!(
        claims["video"]["canPublishSources"],
        json!(["microphone", "screen_share", "screen_share_audio"])
    );
    assert_eq!(claims["video"]["canPublishData"], false);
    assert_eq!(claims["video"]["room"], format!("space-{id}"));
    let identity = claims["sub"].as_str().unwrap();
    let user = identity
        .split_once('.')
        .expect("SFU token must bind a distinct lease identity");
    assert!(user.0.starts_with("user-"));
    assert!(
        user.1.len() == 32
            && user
                .1
                .bytes()
                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
    );
    let old = v["token"].as_str().unwrap().to_owned();
    assert_eq!(
        req(&a, "GET", "/rtc/validate", &old, Value::Null).await.0,
        503,
        "valid current JWT can reach only the unavailable private signaling upstream"
    );
    assert_eq!(
        req(&a, "GET", "/rtc/validate", "not-a-livekit-jwt", Value::Null)
            .await
            .0,
        401
    );

    assert!(claims["exp"].as_i64().unwrap() - claims["nbf"].as_i64().unwrap() <= 125);
    let mut mac = Hmac::<Sha256>::new_from_slice(secret.as_bytes()).unwrap();
    mac.update(format!("{}.{}", parts[0], parts[1]).as_bytes());
    mac.verify_slice(&URL_SAFE_NO_PAD.decode(parts[2]).unwrap())
        .unwrap();
    assert_eq!(
        req(&a, "GET", &format!("{base}/route"), &alice, Value::Null)
            .await
            .1["route"],
        "sfu"
    );
    assert_eq!(
        req(&a, "POST", &path, &alice, json!({"lease":lease["lease"]}))
            .await
            .0,
        200
    );
    // No private SFU service on this deterministic fixture. Revocation is
    // durable even when RoomService cannot acknowledge it; never mint a fresh
    // identity in that room, never accept the still-signed old bearer.
    assert_eq!(
        req(&a, "POST", &format!("{base}/join"), &alice, json!({}))
            .await
            .0,
        503
    );
    assert_eq!(
        req(&a, "GET", "/rtc/validate", &old, Value::Null).await.0,
        403
    );
    assert_eq!(
        req(&a, "GET", "/rtc/v1/validate", &old, Value::Null)
            .await
            .0,
        403
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &path,
            &alice,
            json!({"lease":lease["lease"],"mode":"sfu"})
        )
        .await
        .0,
        503
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/leave"),
            &alice,
            json!({"lease":lease["lease"]})
        )
        .await
        .0,
        503
    );
    assert_eq!(
        req(&a, "GET", "/rtc/validate", &old, Value::Null).await.0,
        403
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &path,
            &alice,
            json!({"lease":lease["lease"],"mode":"sfu"})
        )
        .await
        .0,
        403
    );
}
#[tokio::test]
async fn friend_approval_dm_idempotence_and_revocation() {
    let a = app(Settings::memory()).unwrap();
    let (aid, alice) = register(&a, "Alice").await;
    let (bid, bob) = register(&a, "Bob").await;
    let (_, eve) = register(&a, "Eve").await;
    let dm = format!("/api/dms/{bid}");
    let rd = "/api/friends/request";
    let rs = "/api/friends/respond";
    assert_eq!(req(&a, "POST", &dm, &alice, json!({})).await.0, 403);
    for _ in 0..2 {
        assert_eq!(
            req(&a, "POST", rd, &alice, json!({"user_id":bid})).await.0,
            200
        );
    }
    let (_, v) = req(&a, "GET", "/api/friends", &alice, Value::Null).await;
    assert_eq!(v["outgoing"].as_array().unwrap().len(), 1);
    assert_eq!(v["outgoing"][0]["name"], "");
    let (_, v) = req(&a, "GET", "/api/friends", &bob, Value::Null).await;
    assert_eq!(v["incoming"][0]["name"], "Alice");
    assert_eq!(
        req(&a, "POST", rs, &eve, json!({"user_id":aid,"accept":true}))
            .await
            .0,
        409
    );
    assert_eq!(
        req(&a, "POST", rs, &bob, json!({"user_id":aid,"accept":true}))
            .await
            .0,
        200
    );
    let reverse_dm = format!("/api/dms/{aid}");
    let (a1, b1) = tokio::join!(
        req(&a, "POST", &dm, &alice, json!({})),
        req(&a, "POST", &reverse_dm, &bob, json!({}))
    );
    assert_eq!(a1.0, 200);
    assert_eq!(b1.0, 200);
    assert_eq!(a1.1["id"], b1.1["id"]);
    assert_eq!(a1.1["name"], "Bob");
    assert_eq!(b1.1["name"], "Alice");
    let id = a1.1["id"].as_i64().unwrap();
    let m = format!("/api/spaces/{id}/messages");
    let i = format!("/api/spaces/{id}/invite");
    let call = format!("/api/spaces/{id}/call/join");
    assert_eq!(
        req(&a, "POST", &m, &alice, json!({"text":"private"}))
            .await
            .0,
        200
    );
    assert_eq!(
        req(&a, "GET", &m, &bob, Value::Null).await.1[0]["text"],
        "private"
    );
    assert_eq!(req(&a, "GET", &m, &eve, Value::Null).await.0, 403);
    assert_eq!(req(&a, "POST", &i, &alice, json!({})).await.0, 403);
    assert_eq!(req(&a, "POST", &call, &eve, json!({})).await.0, 403);
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/remove",
            &alice,
            json!({"user_id":bid})
        )
        .await
        .0,
        200
    );
    assert_eq!(req(&a, "GET", &m, &bob, Value::Null).await.0, 403);
    assert_eq!(
        req(&a, "GET", "/api/spaces", &alice, Value::Null).await.1,
        json!([])
    );
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/block",
            &bob,
            json!({"user_id":aid})
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(&a, "POST", rd, &alice, json!({"user_id":bid})).await.0,
        200
    );
    assert_eq!(
        req(&a, "GET", "/api/friends", &bob, Value::Null).await.1["incoming"],
        json!([])
    );
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/unblock",
            &bob,
            json!({"user_id":aid})
        )
        .await
        .0,
        200
    );
    req(&a, "POST", rd, &alice, json!({"user_id":bid})).await;
    req(&a, "POST", rs, &bob, json!({"user_id":aid,"accept":true})).await;
    assert_eq!(req(&a, "POST", &dm, &alice, json!({})).await.1["id"], id);
    assert_eq!(
        req(&a, "GET", &m, &bob, Value::Null).await.1[0]["text"],
        "private"
    );
}
#[tokio::test]
async fn named_channels_inherit_parent_acl_without_invite_widening() {
    let a = app(Settings::memory()).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    let (_, bob) = register(&a, "Bob").await;
    let (_, eve) = register(&a, "Eve").await;
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let id = v["id"].as_i64().unwrap();
    let p = format!("/api/spaces/{id}/channels");
    let (_, v) = req(
        &a,
        "POST",
        &format!("/api/spaces/{id}/invite"),
        &alice,
        json!({}),
    )
    .await;
    req(&a, "POST", "/api/join", &bob, json!({"code":v["code"]})).await;
    assert_eq!(
        req(&a, "POST", &p, &bob, json!({"name":"chat","kind":"text"}))
            .await
            .0,
        403
    );
    let (a1, a2) = tokio::join!(
        req(&a, "POST", &p, &alice, json!({"name":"chat","kind":"text"})),
        req(&a, "POST", &p, &alice, json!({"name":"chat","kind":"text"}))
    );
    assert_eq!(a1.0, 200);
    assert_eq!(a2.0, 200);
    assert_eq!(a1.1["id"], a2.1["id"]);
    let text = a1.1["id"].as_i64().unwrap();
    let (_, v) = req(
        &a,
        "POST",
        &p,
        &alice,
        json!({"name":"voice","kind":"voice"}),
    )
    .await;
    let voice = v["id"].as_i64().unwrap();
    assert_eq!(
        req(&a, "GET", &p, &bob, Value::Null)
            .await
            .1
            .as_array()
            .unwrap()
            .len(),
        2
    );
    assert_eq!(req(&a, "GET", &p, &eve, Value::Null).await.0, 403);
    let m = format!("/api/spaces/{text}/messages");
    assert_eq!(
        req(&a, "POST", &m, &bob, json!({"text":"channel chat"}))
            .await
            .0,
        200
    );
    assert_eq!(req(&a, "GET", &m, &eve, Value::Null).await.0, 403);
    assert_eq!(
        req(
            &a,
            "GET",
            &format!("/api/spaces/{id}/messages"),
            &alice,
            Value::Null
        )
        .await
        .1,
        json!([])
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("/api/spaces/{text}/invite"),
            &alice,
            json!({})
        )
        .await
        .0,
        403
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("/api/spaces/{text}/call/join"),
            &bob,
            json!({})
        )
        .await
        .0,
        403
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("/api/spaces/{voice}/call/join"),
            &bob,
            json!({})
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("/api/spaces/{voice}/messages"),
            &alice,
            json!({"text":"wrong"})
        )
        .await
        .0,
        403
    );
    assert_eq!(
        req(&a, "GET", "/api/spaces", &bob, Value::Null)
            .await
            .1
            .as_array()
            .unwrap()
            .len(),
        1
    );
}
#[tokio::test]
async fn legacy_m2_database_migrates_without_losing_chat_or_membership() {
    use sha2::{Digest, Sha256};
    let p = std::env::temp_dir().join(format!("relayhush-migration-{}.db", rand::random::<u64>()));
    let db = rusqlite::Connection::open(&p).unwrap();
    db.execute_batch("CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,token_hash BLOB UNIQUE NOT NULL,expires INTEGER NOT NULL); CREATE TABLE spaces(id INTEGER PRIMARY KEY,name TEXT NOT NULL,owner INTEGER REFERENCES users(id)); CREATE TABLE members(space INTEGER REFERENCES spaces(id),user INTEGER REFERENCES users(id),PRIMARY KEY(space,user)); CREATE TABLE invites(code_hash BLOB PRIMARY KEY,space INTEGER REFERENCES spaces(id),expires INTEGER NOT NULL); CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,space INTEGER REFERENCES spaces(id),user INTEGER REFERENCES users(id),text TEXT NOT NULL,created INTEGER NOT NULL); CREATE TABLE calls(space INTEGER,user INTEGER,expires INTEGER,lease TEXT NOT NULL,direct INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(space,user)); CREATE TABLE call_routes(space INTEGER PRIMARY KEY,route TEXT NOT NULL,epoch TEXT NOT NULL); CREATE TABLE signals(id INTEGER PRIMARY KEY AUTOINCREMENT,space INTEGER,sender INTEGER,recipient INTEGER,kind TEXT,payload TEXT,nonce TEXT,created INTEGER,UNIQUE(space,sender,nonce));").unwrap();
    let token = "A".repeat(43);
    let hash = Sha256::digest(token.as_bytes()).to_vec();
    db.execute(
        "INSERT INTO users VALUES(1,'Legacy',?1,?2)",
        rusqlite::params![hash, i64::MAX],
    )
    .unwrap();
    db.execute_batch("INSERT INTO spaces VALUES(1,'Existing',1); INSERT INTO members VALUES(1,1); INSERT INTO messages VALUES(42,1,1,'legacy text',123);").unwrap();
    drop(db);
    let a = app(Settings::file(p.clone())).unwrap();
    let (s, v) = req(&a, "GET", "/api/spaces/1/messages", &token, Value::Null).await;
    assert_eq!(s, 200);
    assert_eq!(v[0]["id"], 42);
    assert_eq!(v[0]["text"], "legacy text");
    let (_, summary) = req(
        &a,
        "GET",
        "/api/spaces/1/messages?include_pins=true",
        &token,
        Value::Null,
    )
    .await;
    assert_eq!(summary["messages"], v);
    assert_eq!(summary["pinned"], json!([]));
    let (status, _) = req(
        &a,
        "POST",
        "/api/spaces/1/messages/42/pin",
        &token,
        json!({"pinned":true}),
    )
    .await;
    assert_eq!(status, 200);
    let (s, v) = req(
        &a,
        "POST",
        "/api/spaces/1/channels",
        &token,
        json!({"name":"New channel","kind":"text"}),
    )
    .await;
    assert_eq!(s, 200);
    let child = v["id"].as_i64().unwrap();
    assert_ne!(child, 1);
    drop(a);
    let a = app(Settings::file(p.clone())).unwrap();
    assert_eq!(
        req(&a, "GET", "/api/spaces/1/channels", &token, Value::Null)
            .await
            .1[0]["id"],
        child
    );
    assert_eq!(
        req(&a, "GET", "/api/spaces/1/messages", &token, Value::Null)
            .await
            .1[0]["text"],
        "legacy text"
    );
    let (status, summary) = req(
        &a,
        "GET",
        "/api/spaces/1/messages?include_pins=true",
        &token,
        Value::Null,
    )
    .await;
    assert_eq!(status, 200);
    assert_eq!(summary["messages"][0]["id"], 42);
    assert_eq!(summary["messages"][0]["pinned"], true);
    assert_eq!(
        summary["pinned"],
        json!([{"id":42,"preview":"legacy text","has_image":false}])
    );
    drop(a);
    std::fs::remove_file(p).unwrap();
}

#[tokio::test]
async fn clicking_a_private_invitation_opens_instructions_without_any_script_or_external_assets() {
    let router = app(Settings::memory()).unwrap();
    let r = router
        .oneshot(
            Request::builder()
                .uri("/invite")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(r.status(), 200);
    assert_eq!(r.headers()["referrer-policy"], "no-referrer");
    assert_eq!(r.headers()["cache-control"], "no-store");
    assert!(r.headers()["content-security-policy"]
        .to_str()
        .unwrap()
        .contains("default-src 'none'"));
    let s = String::from_utf8(to_bytes(r.into_body(), 8192).await.unwrap().to_vec()).unwrap();
    assert!(
        s.contains("Relayhush")
            && s.contains("адресн")
            && !s.contains("<script")
            && !s.contains("src=")
    );
}

#[tokio::test]
async fn relay_configuration_is_issued_only_to_an_active_accepted_dm_caller_from_its_own_server() {
    use relayhush_server::TurnRelay;
    let mut config = Settings::memory();
    let secret = "private-test-material-longer-than-thirty-two-characters";
    config.turn =
        Some(TurnRelay::new("turn:relay.example.test:3478?transport=udp", secret).unwrap());
    let a = app(config).unwrap();
    let (alice, at) = register(&a, "Alice").await;
    let (bob, bt) = register(&a, "Bob").await;
    let (_, outsider) = register(&a, "C").await;
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/request",
            &at,
            json!({"user_id":bob})
        )
        .await
        .0,
        200
    );
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/respond",
            &bt,
            json!({"user_id":alice,"accept":true})
        )
        .await
        .0,
        200
    );
    let (ok, dm) = req(&a, "POST", &format!("/api/dms/{bob}"), &at, json!({})).await;
    assert_eq!(ok, 200);
    let base = format!("/api/spaces/{}/call", dm["id"]);
    let target = format!("{base}/relay");
    assert_ne!(
        req(&a, "POST", &target, &at, json!({"lease":"old"}))
            .await
            .0,
        200
    );
    let (_, joined) = req(&a, "POST", &format!("{base}/join"), &at, json!({})).await;
    for auth in ["", &outsider, &bt] {
        assert_ne!(
            req(&a, "POST", &target, auth, json!({"lease":joined["lease"]}))
                .await
                .0,
            200
        );
    }
    let (code, ice) = req(&a, "POST", &target, &at, json!({"lease":joined["lease"]})).await;
    assert_eq!(code, 200);
    assert_eq!(ice["url"], "turn:relay.example.test:3478?transport=udp");
    assert_eq!(ice["credential"].as_str().unwrap().len(), 28);
    assert!(ice["username"]
        .as_str()
        .unwrap()
        .starts_with(&ice["expires_at"].to_string()));
    assert!(!ice.to_string().contains(secret));
    assert!(!ice.to_string().contains(&at));
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/leave"),
            &at,
            json!({"lease":joined["lease"]})
        )
        .await
        .0,
        200
    );
    assert_ne!(
        req(&a, "POST", &target, &at, json!({"lease":joined["lease"]}))
            .await
            .0,
        200
    );
}

#[tokio::test]
async fn management_capability_follows_the_actual_owner_without_exposing_other_user_ids() {
    let a = app(Settings::memory()).unwrap();
    let (_, owner) = register(&a, "Fixture owner").await;
    let (_, member) = register(&a, "Fixture member").await;
    let (rc, group) = req(
        &a,
        "POST",
        "/api/spaces",
        &owner,
        json!({"name":"Fixture group"}),
    )
    .await;
    assert_eq!(rc, 200);
    assert_eq!(group["can_manage"], true);
    let id = group["id"].as_i64().unwrap();
    let (_, iv) = req(
        &a,
        "POST",
        &format!("/api/spaces/{id}/invite"),
        &owner,
        json!({}),
    )
    .await;
    let (rc, joined) = req(&a, "POST", "/api/join", &member, json!({"code":iv["code"]})).await;
    assert_eq!(rc, 200);
    assert_eq!(joined["can_manage"], false);
    for (token, expected) in [(&owner, true), (&member, false)] {
        let (rc, list) = req(&a, "GET", "/api/spaces", token, Value::Null).await;
        assert_eq!(rc, 200);
        let row = list
            .as_array()
            .unwrap()
            .iter()
            .find(|r| r["id"] == id)
            .unwrap();
        assert_eq!(row["can_manage"], expected);
        assert!(row.get("owner_id").is_none());
    }
}

#[cfg(not(feature = "sfu-gateway"))]
#[tokio::test]
async fn text_only_cannot_configure_or_issue_native_signaling() {
    assert!(relayhush_server::LiveKit::new(
        "ws://127.0.0.1:8080".into(),
        "ws://127.0.0.1:7880".into(),
        "test".into(),
        "0".repeat(32)
    )
    .is_err());
    let a = app(Settings::memory()).unwrap();
    let (_, alice) = register(&a, "Alice").await;
    assert_ne!(
        req(&a, "GET", "/rtc/validate", &alice, Value::Null).await.0,
        200
    );
    let (_, v) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Games"})).await;
    let base = format!("/api/spaces/{}/call", v["id"].as_i64().unwrap());
    let (_, lease) = req(&a, "POST", &format!("{base}/join"), &alice, json!({})).await;
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{base}/token"),
            &alice,
            json!({"lease":lease["lease"],"mode":"sfu"})
        )
        .await
        .0,
        503
    );
}

#[tokio::test]
async fn profile_rename_preserves_account_and_updates_historical_messages() {
    let a = app(Settings::memory()).unwrap();
    let (id, alice) = register(&a, "Alice").await;
    let (peer, bob) = register(&a, "Bob").await;
    let (_, room) = req(&a, "POST", "/api/spaces", &alice, json!({"name":"Room"})).await;
    let room = room["id"].as_i64().unwrap();
    let (_, invite) = req(
        &a,
        "POST",
        &format!("/api/spaces/{room}/invite"),
        &alice,
        json!({}),
    )
    .await;
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/join",
            &bob,
            json!({"code":invite["code"]})
        )
        .await
        .0,
        200
    );
    let messages = format!("/api/spaces/{room}/messages");
    assert_eq!(
        req(&a, "POST", &messages, &alice, json!({"text":"hello"}))
            .await
            .0,
        200
    );
    assert_eq!(
        req(&a, "PATCH", "/api/me", "", json!({"name":"New"}))
            .await
            .0,
        401
    );
    for invalid in [" ", "bad\nname", &"x".repeat(65)] {
        assert_eq!(
            req(&a, "PATCH", "/api/me", &alice, json!({"name":invalid}))
                .await
                .0,
            400
        );
    }
    let (status, renamed) = req(
        &a,
        "PATCH",
        "/api/me",
        &alice,
        json!({"name":"  Новое имя  ","user_id":peer}),
    )
    .await;
    assert_eq!(status, 200);
    assert_eq!(renamed, json!({"user_id":id,"name":"Новое имя"}));
    assert_eq!(
        req(&a, "GET", "/api/me", &alice, Value::Null).await.1,
        renamed
    );
    assert_eq!(
        req(&a, "GET", "/api/me", &bob, Value::Null).await.1["name"],
        "Bob"
    );
    let (status, history) = req(&a, "GET", &messages, &bob, Value::Null).await;
    assert_eq!(status, 200);
    assert_eq!(history[0]["user_id"], id);
    assert_eq!(history[0]["name"], "Новое имя");
}

#[tokio::test]
async fn desktop_presence_is_visible_only_to_confirmed_friends() {
    async fn modern(a: &Router, path: &str, token: &str) -> (StatusCode, Value) {
        let response = a
            .clone()
            .oneshot(
                Request::builder()
                    .method("GET")
                    .uri(path)
                    .header("authorization", format!("Bearer {token}"))
                    .header("x-relayhush-presence", "1")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        let status = response.status();
        let data = to_bytes(response.into_body(), 1_000_000).await.unwrap();
        (status, serde_json::from_slice(&data).unwrap())
    }
    let a = app(Settings::memory()).unwrap();
    let (aid, alice) = register(&a, "Alice").await;
    let (bid, bob) = register(&a, "Bob").await;
    let (_, eve) = register(&a, "Eve").await;
    assert_eq!(modern(&a, "/api/me", &alice).await.0, 200);
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/request",
            &alice,
            json!({"user_id":bid})
        )
        .await
        .0,
        200
    );
    let (_, incoming) = modern(&a, "/api/friends", &bob).await;
    assert!(incoming["incoming"][0].get("online").is_none());
    let (_, outgoing) = modern(&a, "/api/friends", &alice).await;
    assert!(outgoing["outgoing"][0].get("online").is_none());
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/respond",
            &bob,
            json!({"user_id":aid,"accept":true})
        )
        .await
        .0,
        200
    );
    let (_, both) = modern(&a, "/api/friends", &bob).await;
    assert_eq!(both["friends"][0]["online"], true);
    assert!(both["friends"][0].get("last_seen").is_none());
    let (_, back) = modern(&a, "/api/friends", &alice).await;
    assert_eq!(back["friends"][0]["online"], true);
    let (_, old) = req(&a, "GET", "/api/friends", &alice, Value::Null).await;
    assert!(old["friends"][0].get("online").is_none());
    let (_, outsider) = modern(&a, "/api/friends", &eve).await;
    assert_eq!(outsider["friends"], json!([]));
    assert_eq!(
        modern(&a, "/api/friends", "A".repeat(43).as_str()).await.0,
        401
    );
    assert_eq!(
        req(
            &a,
            "POST",
            "/api/friends/block",
            &alice,
            json!({"user_id":bid})
        )
        .await
        .0,
        200
    );
    let (_, blocked) = modern(&a, "/api/friends", &alice).await;
    assert_eq!(blocked["friends"], json!([]));
    assert!(blocked["blocked"][0].get("online").is_none());
    assert_eq!(
        modern(&a, "/api/friends", &bob).await.1["friends"],
        json!([])
    );
}
