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
    body: Value,
) -> (StatusCode, Value) {
    let resp = a
        .clone()
        .oneshot(
            Request::builder()
                .method(method)
                .uri(path)
                .header("content-type", "application/json")
                .header("authorization", format!("Bearer {token}"))
                .body(Body::from(body.to_string()))
                .unwrap(),
        )
        .await
        .unwrap();
    let status = resp.status();
    let bytes = to_bytes(resp.into_body(), 1024 * 1024).await.unwrap();
    (status, serde_json::from_slice(&bytes).unwrap())
}
async fn ok(a: &Router, method: &str, path: &str, token: &str, body: Value) -> Value {
    let (status, v) = req(a, method, path, token, body).await;
    assert_eq!(status, 200, "{method} {path}");
    v
}
async fn register(a: &Router, name: &str) -> String {
    ok(a, "POST", "/api/register", "", json!({"name":name})).await["token"]
        .as_str()
        .unwrap()
        .into()
}
#[tokio::test]
async fn reactions_toggle_and_pins_are_synchronized_only_inside_the_authorized_room() {
    let a = app(Settings::memory()).unwrap();
    let owner = register(&a, "Owner").await;
    let member = register(&a, "Member").await;
    let outsider = register(&a, "Outsider").await;
    let group = ok(&a, "POST", "/api/spaces", &owner, json!({"name":"Fixture"})).await["id"]
        .as_i64()
        .unwrap();
    let group_path = format!("/api/spaces/{group}");
    let invite = ok(
        &a,
        "POST",
        &format!("{group_path}/invite"),
        &owner,
        json!({}),
    )
    .await;
    ok(
        &a,
        "POST",
        "/api/join",
        &member,
        json!({"code":invite["code"]}),
    )
    .await;
    let channel = ok(
        &a,
        "POST",
        &format!("{group_path}/channels"),
        &owner,
        json!({"name":"Text","kind":"text"}),
    )
    .await["id"]
        .as_i64()
        .unwrap();
    let path = format!("/api/spaces/{channel}/messages");
    let message = ok(&a, "POST", &path, &member, json!({"text":"Fixture chat"})).await["id"]
        .as_i64()
        .unwrap();
    let reaction = format!("{path}/{message}/reaction");
    let pin = format!("{path}/{message}/pin");
    let list = format!("{path}/pinned");
    assert_eq!(
        req(
            &a,
            "POST",
            &reaction,
            &outsider,
            json!({"emoji":"👍","selected":true})
        )
        .await
        .0,
        403
    );
    assert_eq!(
        req(
            &a,
            "POST",
            &reaction,
            &owner,
            json!({"emoji":"long or arbitrary","selected":true})
        )
        .await
        .0,
        400
    );
    for token in [&owner, &member, &member] {
        ok(
            &a,
            "POST",
            &reaction,
            token,
            json!({"emoji":"👍","selected":true}),
        )
        .await;
    }
    for token in [&owner, &member] {
        let messages = ok(&a, "GET", &path, token, json!({})).await;
        assert_eq!(
            messages[0]["reactions"],
            json!([{"emoji":"👍","count":2,"mine":true}])
        );
    }
    ok(
        &a,
        "POST",
        &reaction,
        &member,
        json!({"emoji":"👍","selected":false}),
    )
    .await;
    let messages = ok(&a, "GET", &path, &member, json!({})).await;
    assert_eq!(
        messages[0]["reactions"],
        json!([{"emoji":"👍","count":1,"mine":false}])
    );
    assert_eq!(
        req(&a, "POST", &pin, &member, json!({"pinned":true}))
            .await
            .0,
        403
    );
    ok(&a, "POST", &pin, &owner, json!({"pinned":true})).await;
    let messages = ok(&a, "GET", &path, &member, json!({})).await;
    assert_eq!(messages[0]["pinned"], true);
    let pinned = ok(&a, "GET", &list, &member, json!({})).await;
    assert_eq!(pinned[0]["id"], message);
    assert_eq!(req(&a, "GET", &list, &outsider, json!({})).await.0, 403);
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{group_path}/messages/{message}/pin"),
            &owner,
            json!({"pinned":true})
        )
        .await
        .0,
        404
    );
    ok(&a, "POST", &pin, &owner, json!({"pinned":false})).await;
    assert_eq!(ok(&a, "GET", &list, &member, json!({})).await, json!([]));
}

#[tokio::test]
async fn image_attachment_is_canonical_bounded_and_only_for_current_room_members() {
    use image::{ExtendedColorType, ImageEncoder};
    let a = app(Settings::memory()).unwrap();
    let owner = register(&a, "Owner").await;
    let member = register(&a, "Member").await;
    let outsider = register(&a, "Outsider").await;
    let group = ok(&a, "POST", "/api/spaces", &owner, json!({"name":"Private"})).await["id"]
        .as_i64()
        .unwrap();
    let space = format!("/api/spaces/{group}");
    let invite = ok(&a, "POST", &format!("{space}/invite"), &owner, json!({})).await;
    ok(
        &a,
        "POST",
        "/api/join",
        &member,
        json!({"code":invite["code"]}),
    )
    .await;
    let path = format!("{space}/messages/image");
    async fn binary(
        a: &Router,
        method: &str,
        path: &str,
        token: &str,
        mime: &str,
        data: Vec<u8>,
    ) -> (StatusCode, Vec<u8>, Option<String>, Option<String>) {
        let response = a
            .clone()
            .oneshot(
                Request::builder()
                    .method(method)
                    .uri(path)
                    .header("authorization", format!("Bearer {token}"))
                    .header("content-type", mime)
                    .body(Body::from(data))
                    .unwrap(),
            )
            .await
            .unwrap();
        let status = response.status();
        let mime = response
            .headers()
            .get("content-type")
            .map(|v| v.to_str().unwrap().to_owned());
        let cache = response
            .headers()
            .get("cache-control")
            .map(|v| v.to_str().unwrap().to_owned());
        let bytes = to_bytes(response.into_body(), 8 * 1024 * 1024)
            .await
            .unwrap()
            .to_vec();
        (status, bytes, mime, cache)
    }
    let mut png = Vec::new();
    image::codecs::png::PngEncoder::new(&mut png)
        .write_image(&vec![128; 32 * 24 * 4], 32, 24, ExtendedColorType::Rgba8)
        .unwrap();
    assert_eq!(
        binary(&a, "POST", &path, &outsider, "image/png", png.clone())
            .await
            .0,
        403
    );
    assert_eq!(
        binary(
            &a,
            "POST",
            &path,
            &owner,
            "application/octet-stream",
            png.clone()
        )
        .await
        .0,
        415
    );
    assert_eq!(
        binary(
            &a,
            "POST",
            &path,
            &owner,
            "image/png",
            b"not a PNG".to_vec()
        )
        .await
        .0,
        400
    );
    assert_eq!(
        binary(
            &a,
            "POST",
            &path,
            &owner,
            "image/png",
            vec![0; 8 * 1024 * 1024 + 1]
        )
        .await
        .0,
        413
    );
    let response = binary(&a, "POST", &path, &owner, "image/png", png.clone()).await;
    assert_eq!(response.0, 200);
    let message: Value = serde_json::from_slice(&response.1).unwrap();
    assert_eq!(message["image"]["width"], 32);
    assert_eq!(message["image"]["height"], 24);
    let id = message["id"].as_i64().unwrap();
    let full = format!("{space}/messages/{id}/image");
    let thumb = format!("{space}/messages/{id}/thumbnail");
    for url in [&full, &thumb] {
        let result = binary(&a, "GET", url, &member, "", vec![]).await;
        assert_eq!(result.0, 200);
        assert_eq!(result.2.as_deref(), Some("image/png"));
        assert_eq!(result.3.as_deref(), Some("no-store"));
        assert!(image::load_from_memory(&result.1).is_ok());
        assert_eq!(binary(&a, "GET", url, &outsider, "", vec![]).await.0, 403);
    }
    let history = ok(&a, "GET", &format!("{space}/messages"), &member, json!({})).await;
    assert_eq!(history[0]["image"]["width"], 32);
    let other = ok(&a, "POST", "/api/spaces", &owner, json!({"name":"Other"})).await["id"]
        .as_i64()
        .unwrap();
    assert_eq!(
        binary(
            &a,
            "GET",
            &format!("/api/spaces/{other}/messages/{id}/image"),
            &owner,
            "",
            vec![]
        )
        .await
        .0,
        404
    );
    // Two accepted binary bodies retain both response slots until their data
    // are sent/dropped; rejecting a third prevents unbounded held 8 MiB bodies.
    async fn hold(a: &Router, path: &str, token: &str) -> axum::response::Response {
        a.clone()
            .oneshot(
                Request::builder()
                    .method("GET")
                    .uri(path)
                    .header("authorization", format!("Bearer {token}"))
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap()
    }
    let first = hold(&a, &full, &owner).await;
    let second = hold(&a, &full, &member).await;
    assert_eq!(first.status(), 200);
    assert_eq!(second.status(), 200);
    assert_eq!(hold(&a, &full, &owner).await.status(), 503);
    drop(first);
    let restored = hold(&a, &full, &owner).await;
    assert_eq!(restored.status(), 200);
    let held_bytes = to_bytes(second.into_body(), 8 * 1024 * 1024).await.unwrap();
    assert_eq!(hold(&a, &full, &member).await.status(), 503);
    drop(held_bytes);
    assert_eq!(hold(&a, &full, &member).await.status(), 200);
    drop(restored);
    let owner_id = ok(&a, "GET", "/api/me", &owner, json!({})).await["user_id"]
        .as_i64()
        .unwrap();
    let member_id = ok(&a, "GET", "/api/me", &member, json!({})).await["user_id"]
        .as_i64()
        .unwrap();
    ok(
        &a,
        "POST",
        "/api/friends/request",
        &owner,
        json!({"user_id":member_id}),
    )
    .await;
    ok(
        &a,
        "POST",
        "/api/friends/respond",
        &member,
        json!({"user_id":owner_id,"accept":true}),
    )
    .await;
    let dm = ok(
        &a,
        "POST",
        &format!("/api/dms/{member_id}"),
        &owner,
        json!({}),
    )
    .await["id"]
        .as_i64()
        .unwrap();
    let dm_path = format!("/api/spaces/{dm}/messages");
    let dm_upload = binary(
        &a,
        "POST",
        &format!("{dm_path}/image"),
        &owner,
        "image/png",
        png,
    )
    .await;
    assert_eq!(dm_upload.0, 200);
    let dm_message: Value = serde_json::from_slice(&dm_upload.1).unwrap();
    let dm_url = format!("{dm_path}/{}/image", dm_message["id"].as_i64().unwrap());
    assert_eq!(binary(&a, "GET", &dm_url, &member, "", vec![]).await.0, 200);
    ok(
        &a,
        "POST",
        "/api/friends/remove",
        &owner,
        json!({"user_id":member_id}),
    )
    .await;
    assert_eq!(binary(&a, "GET", &dm_url, &member, "", vec![]).await.0, 403);
    assert_eq!(binary(&a, "GET", &dm_url, &owner, "", vec![]).await.0, 403);
}
