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

#[tokio::test]
async fn old_pins_have_bounded_room_context_and_atomic_opt_in_previews() {
    use image::{ExtendedColorType, ImageEncoder};
    let root = std::env::temp_dir().join(format!(
        "rh-pin-context-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    std::fs::create_dir(&root).unwrap();
    struct Cleanup(std::path::PathBuf);
    impl Drop for Cleanup {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }
    let _cleanup = Cleanup(root.clone());
    let db = root.join("fixture.sqlite");
    let a = app(Settings::file(db.clone())).unwrap();
    let owner = register(&a, "Owner").await;
    let member = register(&a, "Member").await;
    let outsider = register(&a, "Outsider").await;
    let group = ok(
        &a,
        "POST",
        "/api/spaces",
        &owner,
        json!({"name":"Fixture group"}),
    )
    .await["id"]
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
    let mut ids = Vec::new();
    for (name, kind) in [("Main", "text"), ("Other", "text"), ("Voice", "voice")] {
        ids.push(
            ok(
                &a,
                "POST",
                &format!("{group_path}/channels"),
                &owner,
                json!({"name":name,"kind":kind}),
            )
            .await["id"]
                .as_i64()
                .unwrap(),
        );
    }
    let path = format!("/api/spaces/{}/messages", ids[0]);
    let other_path = format!("/api/spaces/{}/messages", ids[1]);
    let voice_path = format!("/api/spaces/{}/messages", ids[2]);
    let long = "🦊".repeat(90) + &"Я\0e\u{301}".repeat(10);
    let mut room_ids = Vec::new();
    let mut other_id = 0;
    for index in 0..151 {
        let text = if index == 25 {
            long.clone()
        } else {
            format!("Message {index}")
        };
        room_ids.push(
            ok(&a, "POST", &path, &member, json!({"text":text})).await["id"]
                .as_i64()
                .unwrap(),
        );
        if index % 7 == 0 {
            other_id = ok(
                &a,
                "POST",
                &other_path,
                &owner,
                json!({"text":"Other room only"}),
            )
            .await["id"]
                .as_i64()
                .unwrap();
        }
    }
    let old = room_ids[25];
    let last = room_ids[150];
    let old_pin = format!("{path}/{old}/pin");
    let context = format!("{path}/{old}/pinned-context");
    ok(&a, "POST", &old_pin, &owner, json!({"pinned":true})).await;
    // Use actual image upload API; summary is boolean only, never raw image data.
    let mut png = Vec::new();
    image::codecs::png::PngEncoder::new(&mut png)
        .write_image(&vec![128; 8 * 8 * 4], 8, 8, ExtendedColorType::Rgba8)
        .unwrap();
    let response = a
        .clone()
        .oneshot(
            Request::builder()
                .method("POST")
                .uri(format!("{path}/image"))
                .header("authorization", format!("Bearer {owner}"))
                .header("content-type", "image/png")
                .body(Body::from(png))
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(response.status(), 200);
    let image_message: Value =
        serde_json::from_slice(&to_bytes(response.into_body(), 1024 * 1024).await.unwrap())
            .unwrap();
    let image_id = image_message["id"].as_i64().unwrap();
    let image_pin = format!("{path}/{image_id}/pin");
    ok(&a, "POST", &image_pin, &owner, json!({"pinned":true})).await;
    let latest = ok(&a, "GET", &path, &member, json!({})).await;
    assert_eq!(latest.as_array().unwrap().len(), 100);
    assert!(!latest.as_array().unwrap().iter().any(|m| m["id"] == old));
    let opt = format!("{path}?include_pins=true");
    let composite = ok(&a, "GET", &opt, &member, json!({})).await;
    assert!(
        composite.is_object(),
        "explicit opt-in must return composite history"
    );
    assert_eq!(composite["messages"], latest);
    assert_eq!(
        composite["pinned"],
        json!([
            {"id":image_id,"preview":"","has_image":true},
            {"id":old,"preview":long.chars().take(96).collect::<String>(),"has_image":false},
        ])
    );
    assert_eq!(
        ok(
            &a,
            "GET",
            &format!("{path}?include_pins=false"),
            &member,
            json!({})
        )
        .await,
        latest
    );
    assert_eq!(ok(&a, "GET", &path, &member, json!({})).await, latest);
    let response = ok(&a, "GET", &context, &member, json!({})).await;
    assert_eq!(response["anchor_id"], old);
    let messages = response["messages"].as_array().unwrap();
    let actual_ids: Vec<i64> = messages.iter().map(|m| m["id"].as_i64().unwrap()).collect();
    assert_eq!(actual_ids, room_ids[5..46]);
    assert_eq!(messages[20]["text"], long);
    assert_eq!(messages[20]["pinned"], true);
    let image_context = ok(
        &a,
        "GET",
        &format!("{path}/{image_id}/pinned-context"),
        &member,
        json!({}),
    )
    .await;
    let tail = image_context["messages"].as_array().unwrap();
    assert_eq!(tail.len(), 21);
    assert_eq!(tail.last().unwrap()["id"], image_id);
    assert_eq!(tail.last().unwrap()["image"]["width"], 8);
    assert_eq!(tail.last().unwrap()["image"].as_object().unwrap().len(), 3);
    assert_eq!(req(&a, "GET", &context, &outsider, json!({})).await.0, 403);
    assert_eq!(req(&a, "GET", &opt, &outsider, json!({})).await.0, 403);
    for denied in [
        format!("{other_path}/{old}/pinned-context"),
        format!("{path}/{other_id}/pinned-context"),
        format!("{path}/{last}/pinned-context"),
        format!("{path}/9223372036854775807/pinned-context"),
    ] {
        assert_eq!(req(&a, "GET", &denied, &member, json!({})).await.0, 404);
    }
    for invalid in ["0", "-1", "bad"] {
        assert_eq!(
            req(
                &a,
                "GET",
                &format!("{path}/{invalid}/pinned-context"),
                &member,
                json!({})
            )
            .await
            .0,
            400
        );
    }
    assert_eq!(
        req(
            &a,
            "GET",
            &format!("{voice_path}/{old}/pinned-context"),
            &member,
            json!({})
        )
        .await
        .0,
        403
    );
    assert_eq!(
        req(
            &a,
            "GET",
            &format!("{voice_path}?include_pins=true"),
            &member,
            json!({})
        )
        .await
        .0,
        403
    );
    ok(&a, "POST", &old_pin, &owner, json!({"pinned":false})).await;
    assert_eq!(req(&a, "GET", &context, &member, json!({})).await.0, 404);
    assert_eq!(
        ok(&a, "GET", &opt, &member, json!({})).await["pinned"],
        json!([{"id":image_id,"preview":"","has_image":true}])
    );
    // No production deletion API: delete only this temporary fixture's row after pin.
    let c = rusqlite::Connection::open(&db).unwrap();
    c.execute_batch("PRAGMA foreign_keys=ON").unwrap();
    c.execute("DELETE FROM messages WHERE id=?1", [image_id])
        .unwrap();
    drop(c);
    assert_eq!(
        req(
            &a,
            "GET",
            &format!("{path}/{image_id}/pinned-context"),
            &member,
            json!({})
        )
        .await
        .0,
        404
    );
    assert_eq!(
        ok(&a, "GET", &opt, &member, json!({})).await["pinned"],
        json!([])
    );
    for id in &room_ids[..30] {
        ok(
            &a,
            "POST",
            &format!("{path}/{id}/pin"),
            &owner,
            json!({"pinned":true}),
        )
        .await;
    }
    assert_eq!(
        req(
            &a,
            "POST",
            &format!("{path}/{}/pin", room_ids[30]),
            &owner,
            json!({"pinned":true})
        )
        .await
        .0,
        429
    );
    let summary = ok(&a, "GET", &opt, &member, json!({})).await;
    assert_eq!(summary["pinned"].as_array().unwrap().len(), 30);
    let beginning = ok(
        &a,
        "GET",
        &format!("{path}/{}/pinned-context", room_ids[0]),
        &member,
        json!({}),
    )
    .await;
    assert_eq!(beginning["messages"].as_array().unwrap().len(), 21);
    assert_eq!(beginning["messages"][0]["id"], room_ids[0]);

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
    let dm_id = ok(
        &a,
        "POST",
        &format!("/api/dms/{member_id}"),
        &owner,
        json!({}),
    )
    .await["id"]
        .as_i64()
        .unwrap();
    let dm = format!("/api/spaces/{dm_id}/messages");
    let dm_message = ok(&a, "POST", &dm, &member, json!({"text":"Private DM"})).await["id"]
        .as_i64()
        .unwrap();
    let dm_opt = format!("{dm}?include_pins=true");
    let dm_context = format!("{dm}/{dm_message}/pinned-context");
    assert_eq!(
        ok(&a, "GET", &dm_opt, &owner, json!({})).await["pinned"],
        json!([])
    );
    assert_eq!(req(&a, "GET", &dm_context, &owner, json!({})).await.0, 404);
    assert_eq!(req(&a, "GET", &dm_opt, &outsider, json!({})).await.0, 403);
    ok(
        &a,
        "POST",
        "/api/friends/remove",
        &owner,
        json!({"user_id":member_id}),
    )
    .await;
    assert_eq!(req(&a, "GET", &dm_opt, &member, json!({})).await.0, 403);
    assert_eq!(req(&a, "GET", &dm_context, &member, json!({})).await.0, 403);
}
