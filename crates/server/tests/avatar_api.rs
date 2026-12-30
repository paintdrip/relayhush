use axum::{
    body::{to_bytes, Body},
    http::{Request, StatusCode},
    Router,
};
use relayhush_server::{app, Settings};
use serde_json::{json, Value};
use tower::ServiceExt;
const MINT_PNG: &[u8] = &[
    137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 8, 0, 0, 0, 6, 8, 2, 0,
    0, 0, 113, 103, 72, 172, 0, 0, 0, 29, 116, 69, 88, 116, 78, 111, 116, 101, 0, 109, 101, 116,
    97, 100, 97, 116, 97, 32, 109, 117, 115, 116, 32, 98, 101, 32, 114, 101, 109, 111, 118, 101,
    100, 192, 52, 61, 38, 0, 0, 0, 17, 73, 68, 65, 84, 120, 156, 99, 16, 219, 82, 129, 21, 49, 12,
    164, 4, 0, 159, 85, 60, 97, 178, 26, 196, 226, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130,
];
const BLUE_PNG: &[u8] = &[
    137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 8, 0, 0, 0, 6, 8, 2, 0,
    0, 0, 113, 103, 72, 172, 0, 0, 0, 29, 116, 69, 88, 116, 78, 111, 116, 101, 0, 109, 101, 116,
    97, 100, 97, 116, 97, 32, 109, 117, 115, 116, 32, 98, 101, 32, 114, 101, 109, 111, 118, 101,
    100, 192, 52, 61, 38, 0, 0, 0, 17, 73, 68, 65, 84, 120, 156, 99, 208, 8, 184, 131, 21, 49, 12,
    164, 4, 0, 141, 36, 63, 193, 204, 236, 157, 73, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130,
];
async fn request(
    a: &Router,
    method: &str,
    path: &str,
    token: &str,
    content: &str,
    body: Vec<u8>,
) -> (StatusCode, Vec<u8>, Option<String>, Option<String>) {
    let mut b = Request::builder()
        .method(method)
        .uri(path)
        .header("content-type", content);
    if !token.is_empty() {
        b = b.header("authorization", format!("Bearer {token}"));
    }
    let r = a
        .clone()
        .oneshot(b.body(Body::from(body)).unwrap())
        .await
        .unwrap();
    let status = r.status();
    let kind = r
        .headers()
        .get("content-type")
        .map(|v| v.to_str().unwrap().to_owned());
    let cache = r
        .headers()
        .get("cache-control")
        .map(|v| v.to_str().unwrap().to_owned());
    let body = to_bytes(r.into_body(), 3 * 1024 * 1024)
        .await
        .unwrap()
        .to_vec();
    (status, body, kind, cache)
}
async fn json_req(a: &Router, method: &str, path: &str, token: &str, v: Value) -> Value {
    let (status, b, _, _) = request(
        a,
        method,
        path,
        token,
        "application/json",
        serde_json::to_vec(&v).unwrap(),
    )
    .await;
    assert_eq!(status, 200, "{path}");
    serde_json::from_slice(&b).unwrap()
}
async fn register(a: &Router, name: &str) -> (i64, String) {
    let v = json_req(a, "POST", "/api/register", "", json!({"name":name})).await;
    (
        v["user_id"].as_i64().unwrap(),
        v["token"].as_str().unwrap().to_owned(),
    )
}
async fn upload(a: &Router, token: &str, png: &[u8]) -> StatusCode {
    request(
        a,
        "POST",
        "/api/me/avatar",
        token,
        "image/png",
        png.to_vec(),
    )
    .await
    .0
}
async fn get(
    a: &Router,
    token: &str,
    id: i64,
) -> (StatusCode, Vec<u8>, Option<String>, Option<String>) {
    request(
        a,
        "GET",
        &format!("/api/avatars/{id}"),
        token,
        "application/json",
        vec![],
    )
    .await
}
#[tokio::test]
async fn avatar_change_reset_and_acl() {
    let a = app(Settings::memory()).unwrap();
    let (alice_id, alice) = register(&a, "Alice").await;
    let (bob_id, bob) = register(&a, "Bob").await;
    let (_, eve) = register(&a, "Eve").await;
    assert_eq!(upload(&a, "", MINT_PNG).await, 401);
    assert_eq!(get(&a, &alice, alice_id).await.0, 404);
    assert_eq!(upload(&a, &alice, MINT_PNG).await, 204);
    let (status, first, kind, cache) = get(&a, &alice, alice_id).await;
    assert_eq!(status, 200);
    assert_eq!(kind.as_deref(), Some("image/png"));
    assert_eq!(cache.as_deref(), Some("no-store"));
    assert_ne!(first, MINT_PNG);
    assert_eq!(&first[16..24], &[0, 0, 0, 128, 0, 0, 0, 128]);
    assert!(!first.windows(4).any(|p| p == b"tEXt"));
    assert_eq!(get(&a, "", alice_id).await.0, 401);
    assert_eq!(get(&a, &bob, alice_id).await.0, 404);
    assert_eq!(get(&a, &eve, alice_id).await.0, 404);
    assert_eq!(
        request(
            &a,
            "POST",
            &format!("/api/avatars/{alice_id}"),
            &bob,
            "image/png",
            BLUE_PNG.to_vec()
        )
        .await
        .0,
        404
    );
    assert_eq!(get(&a, &alice, alice_id).await.1, first);
    json_req(
        &a,
        "POST",
        "/api/friends/request",
        &alice,
        json!({"user_id":bob_id}),
    )
    .await;
    assert_eq!(get(&a, &bob, alice_id).await.0, 404);
    json_req(
        &a,
        "POST",
        "/api/friends/respond",
        &bob,
        json!({"user_id":alice_id,"accept":true}),
    )
    .await;
    assert_eq!(get(&a, &bob, alice_id).await.1, first);
    assert_eq!(upload(&a, &alice, BLUE_PNG).await, 204);
    let changed = get(&a, &bob, alice_id).await.1;
    assert_ne!(changed, first);
    json_req(
        &a,
        "POST",
        &format!("/api/dms/{bob_id}"),
        &alice,
        Value::Null,
    )
    .await;
    json_req(
        &a,
        "POST",
        "/api/friends/remove",
        &alice,
        json!({"user_id":bob_id}),
    )
    .await;
    assert_eq!(get(&a, &bob, alice_id).await.0, 404); // stale DM does not grant visibility
    let group = json_req(&a, "POST", "/api/spaces", &alice, json!({"name":"Private"})).await;
    let group_id = group["id"].as_i64().unwrap();
    let invite = json_req(
        &a,
        "POST",
        &format!("/api/spaces/{group_id}/invite"),
        &alice,
        Value::Null,
    )
    .await;
    json_req(
        &a,
        "POST",
        "/api/join",
        &bob,
        json!({"code":invite["code"]}),
    )
    .await;
    assert_eq!(get(&a, &bob, alice_id).await.1, changed);
    assert_eq!(get(&a, &eve, alice_id).await.0, 404);
    json_req(
        &a,
        "POST",
        "/api/friends/block",
        &bob,
        json!({"user_id":alice_id}),
    )
    .await;
    assert_eq!(get(&a, &bob, alice_id).await.0, 404);
    json_req(
        &a,
        "POST",
        "/api/friends/unblock",
        &bob,
        json!({"user_id":alice_id}),
    )
    .await;
    assert_eq!(get(&a, &bob, alice_id).await.0, 200);
    assert_eq!(
        request(
            &a,
            "DELETE",
            "/api/me/avatar",
            &alice,
            "application/json",
            vec![]
        )
        .await
        .0,
        204
    );
    assert_eq!(get(&a, &alice, alice_id).await.0, 404);
    assert_eq!(get(&a, &bob, alice_id).await.0, 404);
}
#[tokio::test]
async fn reject_unsupported_corrupt_and_oversize_uploads_without_replacing() {
    let a = app(Settings::memory()).unwrap();
    let (id, alice) = register(&a, "Alice").await;
    assert_eq!(upload(&a, &alice, MINT_PNG).await, 204);
    let before = get(&a, &alice, id).await.1;
    assert_eq!(
        request(
            &a,
            "POST",
            "/api/me/avatar",
            &alice,
            "image/svg+xml",
            b"<svg/>".to_vec()
        )
        .await
        .0,
        415
    );
    assert_eq!(upload(&a, &alice, b"not png").await, 400);
    assert_eq!(upload(&a, &alice, &vec![0; 2 * 1024 * 1024 + 1]).await, 413);
    let mut invalid = MINT_PNG.to_vec();
    invalid[16..20].copy_from_slice(&4096u32.to_be_bytes());
    assert_eq!(upload(&a, &alice, &invalid).await, 400);
    assert_eq!(get(&a, &alice, id).await.1, before);
}

#[tokio::test]
async fn narrow_raster_is_center_cropped_and_avatar_survives_server_restart() {
    use image::ImageEncoder;
    // synthetic narrow banner, a normal valid PNG rather than a malformed bomb
    let mut raw = Vec::new();
    image::codecs::png::PngEncoder::new(&mut raw)
        .write_image(
            &vec![128; 2048 * 3],
            2048,
            1,
            image::ExtendedColorType::Rgb8,
        )
        .unwrap();
    let folder = std::env::temp_dir().join(format!(
        "relayhush-avatar-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    std::fs::create_dir(&folder).unwrap();
    let db = folder.join("avatar.sqlite");
    let a = app(Settings::file(db.clone())).unwrap();
    let (id, alice) = register(&a, "Fixture").await;
    assert_eq!(upload(&a, &alice, &raw).await, 204);
    let png = get(&a, &alice, id).await.1;
    assert_eq!(&png[16..24], &[0, 0, 0, 128, 0, 0, 0, 128]);
    drop(a);
    let a = app(Settings::file(db)).unwrap();
    assert_eq!(get(&a, &alice, id).await.1, png);
    assert_eq!(
        request(
            &a,
            "DELETE",
            "/api/me/avatar",
            &alice,
            "application/json",
            vec![]
        )
        .await
        .0,
        204
    );
    assert_eq!(get(&a, &alice, id).await.0, 404);
    drop(a);
    std::fs::remove_dir_all(folder).unwrap();
}
