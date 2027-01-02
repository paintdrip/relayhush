use relayhush_desktop::{Controller, Endpoint, Reply, Request, Worker};
use std::{sync::mpsc, time::Duration};

fn request(
    worker: &Worker,
    controller: &mut Controller,
    e: &Endpoint,
    r: Request,
    token: Option<&str>,
) -> Result<Reply, String> {
    let t = controller.begin(r.clone()).unwrap();
    worker
        .try_request(t, r, e.clone(), token.map(str::to_string))
        .unwrap();
    let (result_t, reply) = worker
        .results
        .recv_timeout(Duration::from_secs(10))
        .unwrap();
    assert!(controller.accept(result_t));
    reply.map_err(|e| e.to_string())
}
#[test]
fn two_real_http_clients_share_invited_room_but_outsider_cannot_read() {
    let (ready, listen) = mpsc::channel();
    let (stop, shutdown) = tokio::sync::oneshot::channel();
    let server = std::thread::spawn(move || {
        let rt = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap();
        rt.block_on(async {
            let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
            ready.send(listener.local_addr().unwrap()).unwrap();
            let app = relayhush_server::app(relayhush_server::Settings::memory()).unwrap();
            axum::serve(listener, app)
                .with_graceful_shutdown(async {
                    let _ = shutdown.await;
                })
                .await
                .unwrap();
        });
    });
    let endpoint = Endpoint::parse(&format!(
        "http://{}",
        listen.recv_timeout(Duration::from_secs(5)).unwrap()
    ))
    .unwrap();
    let alice = Worker::spawn(|| {});
    let mut a = Controller::default();
    let bob = Worker::spawn(|| {});
    let mut b = Controller::default();
    let Reply::Account(alice_account) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::Register("Alice".into()),
        None,
    )
    .unwrap() else {
        panic!("register Alice")
    };
    let Reply::Account(bob_account) = request(
        &bob,
        &mut b,
        &endpoint,
        Request::Register("Bob".into()),
        None,
    )
    .unwrap() else {
        panic!("register Bob")
    };
    let alice_token = alice_account.token.unwrap();
    let bob_token = bob_account.token.unwrap();
    let Reply::Space(space) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::Create("LAN party".into()),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("create room")
    };
    assert!(
        request(
            &bob,
            &mut b,
            &endpoint,
            Request::Messages(space.id),
            Some(&bob_token)
        )
        .is_err()
    );
    let Reply::Invite(invite) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::Invite(space.id),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("invite")
    };
    let owner_link = relayhush_desktop::invite_link::Invitation::from_code(&endpoint, &invite.code)
        .unwrap()
        .to_link();
    let (reviewed, invitation) =
        relayhush_desktop::invite_link::SignInDestination::parse(&owner_link)
            .unwrap()
            .for_new_account();
    assert_eq!(reviewed, endpoint);
    let code = invitation.unwrap().code_on(&reviewed).unwrap();
    let Reply::Space(joined) = request(
        &bob,
        &mut b,
        &reviewed,
        Request::Join(code.clone()),
        Some(&bob_token),
    )
    .unwrap() else {
        panic!("join")
    };
    assert_eq!(joined.id, space.id);
    // A replay of this same link never grants a second invitation or lease.
    let expired = request(
        &bob,
        &mut b,
        &reviewed,
        Request::Join(code),
        Some(&bob_token),
    );
    assert!(matches!(expired,Err(e) if e.contains("HTTP 409")));
    let Reply::Sent(message) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::Send(space.id, "Ready to play?".into()),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("send")
    };
    let Reply::Messages(messages) = request(
        &bob,
        &mut b,
        &endpoint,
        Request::Messages(space.id),
        Some(&bob_token),
    )
    .unwrap() else {
        panic!("read")
    };
    assert_eq!(messages.len(), 1);
    assert_eq!(messages[0].id, message.id);
    assert_eq!(messages[0].text, "Ready to play?");
    assert!(
        request(
            &bob,
            &mut b,
            &endpoint,
            Request::CallMembers(space.id),
            Some(&bob_token)
        )
        .is_err(),
        "space membership alone is not a call roster grant"
    );
    let Reply::CallJoined(old) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CallJoin(space.id),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("call lease")
    };
    let Reply::CallJoined(new) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CallJoin(space.id),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("replacement lease")
    };
    assert_ne!(old.lease, new.lease);
    let Reply::CallMembers(room, members) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CallMembers(space.id),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("authorized roster")
    };
    assert_eq!(room, space.id);
    assert_eq!(members.len(), 1);
    assert_eq!(members[0].user_id, alice_account.user_id);
    assert_eq!(members[0].name, "Alice");

    assert!(
        request(
            &alice,
            &mut a,
            &endpoint,
            Request::CallLeave(space.id, old.lease),
            Some(&alice_token)
        )
        .is_err()
    );
    assert!(matches!(
        request(
            &alice,
            &mut a,
            &endpoint,
            Request::CallHeartbeat(space.id, new.lease.clone()),
            Some(&alice_token)
        )
        .unwrap(),
        Reply::CallHeartbeat
    ));
    assert!(matches!(
        request(
            &alice,
            &mut a,
            &endpoint,
            Request::CallLeave(space.id, new.lease),
            Some(&alice_token)
        )
        .unwrap(),
        Reply::CallLeft
    ));
    assert!(
        request(
            &alice,
            &mut a,
            &endpoint,
            Request::CallMembers(space.id),
            Some(&alice_token)
        )
        .is_err(),
        "leaving revokes call roster visibility"
    );
    let Reply::Channel(text) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CreateChannel(space.id, "Text stage".into(), "text".into()),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("text channel")
    };
    let Reply::Channel(voice) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CreateChannel(space.id, "Voice stage".into(), "voice".into()),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("voice channel")
    };
    assert!(!voice.can_message());
    let Reply::Channels(channels) = request(
        &bob,
        &mut b,
        &endpoint,
        Request::Channels(space.id),
        Some(&bob_token),
    )
    .unwrap() else {
        panic!("list channels")
    };
    assert!(channels.iter().any(|c| c.id == text.id));
    assert!(matches!(
        request(
            &alice,
            &mut a,
            &endpoint,
            Request::FriendRequest(bob_account.user_id),
            Some(&alice_token)
        )
        .unwrap(),
        Reply::FriendChanged
    ));
    let Reply::Friends(friends) =
        request(&bob, &mut b, &endpoint, Request::Friends, Some(&bob_token)).unwrap()
    else {
        panic!("friends")
    };
    assert_eq!(friends.incoming[0].user_id, alice_account.user_id);
    assert_eq!(friends.incoming[0].online, None);
    request(
        &bob,
        &mut b,
        &endpoint,
        Request::FriendRespond(alice_account.user_id, true),
        Some(&bob_token),
    )
    .unwrap();
    // The existing worker supplies the opt-in header on authenticated requests.
    let Reply::Friends(back) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::Friends,
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("friend snapshot")
    };
    assert_eq!(back.friends[0].online, Some(true));
    let background = a.background_ticket();
    assert!(!a.busy());
    alice
        .try_background(
            background,
            Request::Presence,
            endpoint.clone(),
            alice_token.clone(),
        )
        .unwrap();
    let fg = a.begin(Request::Friends).unwrap();
    alice
        .try_request(
            fg,
            Request::Friends,
            endpoint.clone(),
            Some(alice_token.clone()),
        )
        .unwrap();
    let (ticket, answer) = alice.results.recv_timeout(Duration::from_secs(5)).unwrap();
    assert_eq!(ticket, background);
    assert!(matches!(answer.unwrap(), Reply::Presence));
    assert!(!a.accept(ticket)); // background completion never accepts the foreground ticket
    let (ticket, answer) = alice.results.recv_timeout(Duration::from_secs(5)).unwrap();
    assert_eq!(ticket, fg);
    assert!(a.accept(ticket));
    assert!(matches!(answer.unwrap(), Reply::Friends(_)));
    let Reply::Dm(dm) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::OpenDm(bob_account.user_id),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("dm")
    };
    assert!(dm.is_dm());
    let Reply::CallJoined(dm_lease) = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CallJoin(dm.id),
        Some(&alice_token),
    )
    .unwrap() else {
        panic!("DM peer lease")
    };
    let sfu = request(
        &alice,
        &mut a,
        &endpoint,
        Request::CallToken(dm.id, dm_lease.lease.clone()),
        Some(&alice_token),
    );
    assert!(matches!(sfu,Err(e) if e.contains("HTTP 403")));
    request(
        &alice,
        &mut a,
        &endpoint,
        Request::CallLeave(dm.id, dm_lease.lease),
        Some(&alice_token),
    )
    .unwrap();
    request(
        &alice,
        &mut a,
        &endpoint,
        Request::Send(dm.id, "Private".into()),
        Some(&alice_token),
    )
    .unwrap();
    let Reply::Messages(dm_messages) = request(
        &bob,
        &mut b,
        &endpoint,
        Request::Messages(dm.id),
        Some(&bob_token),
    )
    .unwrap() else {
        panic!("dm read")
    };
    assert_eq!(dm_messages[0].text, "Private");
    request(
        &bob,
        &mut b,
        &endpoint,
        Request::FriendBlock(alice_account.user_id),
        Some(&bob_token),
    )
    .unwrap();
    assert!(
        request(
            &alice,
            &mut a,
            &endpoint,
            Request::Messages(dm.id),
            Some(&alice_token)
        )
        .is_err()
    );
    drop(alice);
    drop(bob);
    let _ = stop.send(());
    server.join().unwrap();
}

#[test]
fn friend_channel_wire_contract_dtos() {
    let old: relayhush_desktop::Friend =
        serde_json::from_str(r#"{"user_id":7,"name":"Legacy"}"#).unwrap();
    assert_eq!(old.online, None);

    use relayhush_desktop::{FriendList, Space};
    let list:FriendList=serde_json::from_str(r#"{"friends":[{"user_id":7,"name":"Nora"}],"incoming":[],"outgoing":[],"blocked":[{"user_id":8}]}"#).unwrap();
    assert_eq!(list.friends[0].name, "Nora");
    assert_eq!(list.blocked[0].user_id, 8);
    let dm: Space =
        serde_json::from_str(r#"{"id":9,"name":"Nora","kind":"dm","peer_user_id":7}"#).unwrap();
    assert!(dm.is_dm());
    assert!(!dm.can_invite());
    assert!(dm.can_message() && dm.can_call());
    let voice: Space = serde_json::from_str(r#"{"id":10,"name":"Lobby","kind":"voice"}"#).unwrap();
    assert!(voice.can_call() && !voice.can_message() && !voice.can_invite());
}

#[test]
fn private_group_navigation_does_not_depend_on_management_controls() {
    for (input, group, manager) in [
        (
            r#"{"id":2,"name":"Crew","kind":"space","can_manage":true}"#,
            true,
            true,
        ),
        (
            r#"{"id":2,"name":"Crew","kind":"space","can_manage":false}"#,
            true,
            false,
        ),
        (r#"{"id":2,"name":"Crew"}"#, true, false),
        (
            r#"{"id":3,"name":"DM","kind":"dm","can_manage":true}"#,
            false,
            false,
        ),
        (
            r#"{"id":4,"name":"Channel","kind":"voice","can_manage":true}"#,
            false,
            false,
        ),
    ] {
        let s: relayhush_desktop::Space = serde_json::from_str(input).unwrap();
        assert_eq!((s.is_group(), s.can_invite()), (group, manager));
    }
}
