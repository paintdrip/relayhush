use relayhush_desktop::{
    Endpoint,
    invite_link::{Invitation, SignInDestination, valid_display_name},
};
const CODE: &str = "qR0VO1XU_Xuc8KxH5X7FDE8mQZpBHHtloWQ3_fg5UlM";
#[test]
fn one_private_link_covers_ipv6_and_https_default_port_and_only_discloses_the_origin_for_review() {
    for (origin, canonical) in [
        ("https://Example.org:443", "https://example.org"),
        ("http://[::1]:8080", "http://[::1]:8080"),
    ] {
        let endpoint = Endpoint::parse(origin).unwrap();
        let link = Invitation::from_code(&endpoint, CODE).unwrap().to_link();
        let invite = Invitation::parse(&link).unwrap();
        assert_eq!(invite.endpoint().origin(), canonical);
        assert_eq!(invite.code_on(&endpoint).unwrap(), CODE);
        assert_eq!(link, format!("{canonical}/invite#{CODE}"));
        assert!(
            SignInDestination::parse(&link)
                .unwrap()
                .for_account_recovery()
                .is_err()
        );
        assert!(
            SignInDestination::parse(origin)
                .unwrap()
                .for_account_recovery()
                .is_ok()
        );
    }
}
#[test]
fn dangerous_and_ambiguous_inputs_never_yield_a_network_request() {
    for bad in [
        "http://server.invalid",
        "https://old.invalid@new.invalid",
        "https://@evil.example",
        "https://ok.example/foo/..",
        "https://good.example?bad=1",
        "https://good.example\\x",
        "https://examp\nle.org",
        "https://good.example/%2e%2e",
    ] {
        let link = format!("{bad}/invite#{CODE}");
        assert!(Invitation::parse(&link).is_err());
        assert!(SignInDestination::parse(&link).is_err());
    }
    let e = Endpoint::parse("https://known.example").unwrap();
    let foreign = Invitation::from_code(&Endpoint::parse("https://other.example").unwrap(), CODE)
        .unwrap()
        .to_link();
    for s in [
        &foreign,
        "x",
        &format!("https://known.example/invite?code={CODE}"),
        &format!("https://known.example/invite#{}%00", CODE),
        &"b".repeat(8000),
    ] {
        assert!(Invitation::join_code_for(&e, s).is_err())
    }
    assert_eq!(Invitation::join_code_for(&e, CODE).unwrap(), CODE);
    assert!(Invitation::from_code(&e, "bad").is_err());
}

#[test]
fn display_name_uses_the_control_servers_trimmed_utf8_byte_limit() {
    assert!(valid_display_name(&"A".repeat(64)));
    assert!(valid_display_name(&format!("  {}  ", "я".repeat(32))));
    assert!(!valid_display_name(&"я".repeat(33)));
    assert!(!valid_display_name("  "));
    assert!(!valid_display_name("name\nother"));
    assert!(Invitation::parse("https://example.invalid/invite#…").is_err());
}
