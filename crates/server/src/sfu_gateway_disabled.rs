//! The explicitly historical text package must not admit native SFU clients.
pub(super) use super::sfu_persistence::{mark, mark_expired, pending};
use super::{ApiError, ApiResult, LiveKit};
use axum::http::StatusCode;
use rusqlite::Connection;
use serde_json::Value;

impl LiveKit {
    pub fn new(
        _url: String,
        _upstream: String,
        _key: String,
        _secret: String,
    ) -> Result<Self, &'static str> {
        Err("native signaling is unavailable in this text-only server build")
    }
}

fn disabled<T>() -> ApiResult<T> {
    Err(ApiError(
        StatusCode::SERVICE_UNAVAILABLE,
        "native signaling disabled",
    ))
}

pub(super) fn flush_room(_: &Connection, _: &LiveKit, _: i64) -> ApiResult<()> {
    disabled()
}
pub(super) fn mint(_: &Connection, _: &LiveKit, _: i64, _: i64, _: i64) -> ApiResult<Value> {
    disabled()
}
