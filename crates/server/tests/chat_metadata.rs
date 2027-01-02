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
