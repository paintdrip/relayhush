use relayhush_platform::credentials::{
    CredentialError, CredentialOrigin, RememberedToken, forget, recall, remember, supported,
};

#[test]
fn canonical_origin_is_exactly_scoped_and_rejects_non_origins() {
    let a = CredentialOrigin::parse(" HTTPS://Example.INVALID:443/ ").unwrap();
    let b = CredentialOrigin::parse("https://example.invalid").unwrap();
    assert!(a == b);
    assert!(a != CredentialOrigin::parse("https://example.invalid:8443").unwrap());
    assert!(a != CredentialOrigin::parse("https://other.invalid").unwrap());
    assert!(CredentialOrigin::parse("http://127.0.0.1:8080").is_ok());
    assert!(CredentialOrigin::parse("http://[::1]:8080").is_ok());
    assert!(CredentialOrigin::parse("http://localhost:8080").is_ok());
    for bad in [
        "http://example.invalid",
        "https://example.invalid/path",
        "https://example.invalid?q=x",
        "https://example.invalid#hash",
        "https://x@example.invalid",
        "https://example.invalid:99999",
        "https://exa\nmple.invalid",
        "file:///tmp/x",
    ] {
        assert!(CredentialOrigin::parse(bad).is_err());
    }
}

#[test]
fn token_validation_and_no_non_windows_plaintext_fallback() {
    let secret = RememberedToken::new(&"A".repeat(43)).unwrap();
    assert!(secret.expose().len() == 43);
    for invalid in [
        "short",
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA AA",
    ] {
        assert!(RememberedToken::new(invalid).is_err());
    }
    if !supported() {
        let origin = CredentialOrigin::parse("https://remember-fixture.invalid").unwrap();
        assert!(matches!(
            remember(&origin, &secret),
            Err(CredentialError::Unsupported)
        ));
        assert!(matches!(recall(&origin), Err(CredentialError::Unsupported)));
        assert!(matches!(forget(&origin), Err(CredentialError::Unsupported)));
    }
}
