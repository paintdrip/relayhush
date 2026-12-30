use relayhush_server::{app, LiveKit, Settings, TurnRelay};
use std::{env, net::SocketAddr};
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let addr: SocketAddr = env::var("RELAYHUSH_BIND")
        .unwrap_or_else(|_| "127.0.0.1:8080".into())
        .parse()?;
    if !addr.ip().is_loopback() {
        return Err(
            "HTTP listener must bind to loopback; deploy behind a TLS reverse proxy".into(),
        );
    }
    let mut settings = Settings::file(
        env::var("RELAYHUSH_DB")
            .unwrap_or_else(|_| "relayhush.sqlite".into())
            .into(),
    );
    let config = (
        env::var("RELAYHUSH_LIVEKIT_URL"),
        env::var("RELAYHUSH_LIVEKIT_UPSTREAM"),
        env::var("RELAYHUSH_LIVEKIT_KEY"),
        env::var("RELAYHUSH_LIVEKIT_SECRET"),
    );
    match config {
        (Ok(url), Ok(upstream), Ok(key), Ok(secret)) => {
            if upstream.trim_end_matches('/') == format!("ws://{addr}") {
                return Err("LiveKit private upstream cannot be the Relayhush listener".into());
            }
            settings.livekit = Some(LiveKit::new(url, upstream, key, secret)?);
        }
        (Err(_), Err(_), Err(_), Err(_)) => {}
        _ => return Err("incomplete/invalid LiveKit configuration".into()),
    };
    match (
        env::var("RELAYHUSH_TURN_URL"),
        env::var("RELAYHUSH_TURN_SHARED_SECRET"),
    ) {
        (Ok(url), Ok(secret)) => settings.turn = Some(TurnRelay::new(&url, &secret)?),
        (Err(env::VarError::NotPresent), Err(env::VarError::NotPresent)) => {}
        _ => return Err("configure both private TURN URL and TURN shared secret".into()),
    }
    let listener = tokio::net::TcpListener::bind(addr).await?;
    eprintln!("Relayhush listening locally on {}", listener.local_addr()?);
    axum::serve(listener, app(settings)?).await?;
    Ok(())
}
