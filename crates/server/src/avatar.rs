//! Account-scoped private avatars. Decode bounded PNG; store only normalized raster.
use super::{bad, blocked, friends, hash, now, unauthorized, ApiError, ApiResult, ApiState};
use axum::{
    body::to_bytes,
    extract::Request,
    http::{header, HeaderValue, StatusCode},
    response::{IntoResponse, Response},
};
use image::{
    codecs::png::{PngDecoder, PngEncoder},
    DynamicImage, ExtendedColorType, ImageEncoder, Limits,
};
use rusqlite::{params, Connection, OptionalExtension};
use std::{io::Cursor, time::Duration};

const MAX_INPUT: usize = 2 * 1024 * 1024;
const MAX_SIDE: u32 = 2048;
const SIZE: u32 = 128;
const MAX_STORED: usize = 128 * 1024;

pub(super) fn handles(path: &str) -> bool {
    path == "/api/me/avatar" || path.starts_with("/api/avatars/")
}

fn missing() -> ApiError {
    ApiError(StatusCode::NOT_FOUND, "avatar not found")
}
fn unavailable() -> ApiError {
    ApiError(
        StatusCode::SERVICE_UNAVAILABLE,
        "avatar temporarily unavailable",
    )
}

fn authenticate(c: &Connection, token: &str) -> ApiResult<i64> {
    if token.len() != 43 {
        return Err(unauthorized());
    }
    c.query_row(
        "SELECT id FROM users WHERE token_hash=?1 AND expires>?2",
        params![hash(token), now()],
        |r| r.get(0),
    )
    .optional()?
    .ok_or_else(unauthorized)
}

fn permitted(c: &Connection, viewer: i64, target: i64) -> rusqlite::Result<bool> {
    if viewer == target {
        return Ok(true);
    }
    // A block overrides even shared-group visibility. A historical DM row cannot
    // grant avatar visibility after friendship removal.
    if blocked(c, viewer, target)? {
        return Ok(false);
    }
    if friends(c, viewer, target)? {
        return Ok(true);
    }
    Ok(c.query_row(
        "SELECT 1 FROM members a JOIN members b ON a.space=b.space
         LEFT JOIN direct_messages d ON d.space=a.space
         LEFT JOIN channels ch ON ch.space=a.space
         WHERE a.user=?1 AND b.user=?2 AND d.space IS NULL AND ch.space IS NULL LIMIT 1",
        params![viewer, target],
        |r| r.get::<_, i64>(0),
    )
    .optional()?
    .is_some())
}

// Copy only the chunks needed to decode a static raster. Compressed text,
// arbitrary profiles and animation chunks are never passed to the decoder.
fn raster_chunks(raw: &[u8]) -> ApiResult<Vec<u8>> {
    let mut clean = Vec::with_capacity(raw.len());
    clean.extend_from_slice(&raw[..8]);
    let mut at = 8;
    let mut count = 0usize;
    while at < raw.len() {
        let header = raw
            .get(at..at + 8)
            .ok_or_else(|| bad("invalid PNG chunks"))?;
        let length = u32::from_be_bytes(header[..4].try_into().unwrap()) as usize;
        let end = at
            .checked_add(12)
            .and_then(|v| v.checked_add(length))
            .ok_or_else(|| bad("invalid PNG chunks"))?;
        let chunk = raw.get(at..end).ok_or_else(|| bad("invalid PNG chunks"))?;
        let kind = &header[4..8];
        count += 1;
        if count > 4096 {
            return Err(bad("too many PNG chunks"));
        }
        if matches!(kind, b"IHDR" | b"PLTE" | b"tRNS" | b"IDAT" | b"IEND") {
            clean.extend_from_slice(chunk);
        } else if kind[0].is_ascii_uppercase() {
            return Err(bad("unsupported critical PNG chunk"));
        }
        at = end;
        if kind == b"IEND" {
            if at != raw.len() {
                return Err(bad("unexpected trailing PNG data"));
            }
            return Ok(clean);
        }
    }
    Err(bad("missing PNG end"))
}

fn normalize(raw: &[u8]) -> ApiResult<Vec<u8>> {
    if raw.len() < 33
        || raw.len() > MAX_INPUT
        || !raw.starts_with(b"\x89PNG\r\n\x1a\n")
        || &raw[8..16] != b"\0\0\0\rIHDR"
    {
        return Err(bad("invalid PNG avatar"));
    }
    // Check IHDR dimensions before the decoder is allowed to allocate. Strict
    // decoder limits repeat the check and constrain decoded allocation budget.
    let width = u32::from_be_bytes(raw[16..20].try_into().unwrap());
    let height = u32::from_be_bytes(raw[20..24].try_into().unwrap());
    if !(1..=MAX_SIDE).contains(&width) || !(1..=MAX_SIDE).contains(&height) {
        return Err(bad("avatar dimensions exceed limit"));
    }
    let mut limits = Limits::default();
    limits.max_image_width = Some(MAX_SIDE);
    limits.max_image_height = Some(MAX_SIDE);
    limits.max_alloc = Some(48 * 1024 * 1024);
    let clean = raster_chunks(raw)?;
    let decoder = PngDecoder::with_limits(Cursor::new(clean), limits)
        .map_err(|_| bad("invalid PNG avatar"))?;
    let image = DynamicImage::from_decoder(decoder).map_err(|_| bad("invalid PNG avatar"))?;
    // Only actual pixels survive a fresh encoder; no original chunks, text,
    // paths, profiles, EXIF, animation data, or other metadata are stored.
    // Crop before resizing. resize_to_fill can otherwise create a huge
    // intermediate when a valid raster is extremely wide or tall.
    let side = width.min(height);
    let cropped = image
        .crop_imm((width - side) / 2, (height - side) / 2, side, side)
        .into_rgba8();
    let square =
        image::imageops::resize(&cropped, SIZE, SIZE, image::imageops::FilterType::Triangle);
    let mut output = Vec::new();
    PngEncoder::new(&mut output)
        .write_image(square.as_raw(), SIZE, SIZE, ExtendedColorType::Rgba8)
        .map_err(|_| unavailable())?;
    if output.len() > MAX_STORED {
        return Err(unavailable());
    }
    Ok(output)
}

async fn db_job<T: Send + 'static>(
    state: ApiState,
    f: impl FnOnce(&Connection) -> ApiResult<T> + Send + 'static,
) -> ApiResult<T> {
    tokio::task::spawn_blocking(move || {
        let c = state.db.lock().map_err(|_| unavailable())?;
        f(&c)
    })
    .await
    .map_err(|_| unavailable())?
}

async fn handle(state: ApiState, request: Request) -> ApiResult<Response> {
    let (parts, body) = request.into_parts();
    let token = parts
        .headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .unwrap_or("")
        .to_owned();
    let path = parts.uri.path();
    if path == "/api/me/avatar" && parts.method == axum::http::Method::POST {
        // Authenticate before reading a large body or decoding.
        let auth_token = token.clone();
        db_job(state.clone(), move |c| authenticate(c, &auth_token)).await?;
        if parts
            .headers
            .get(header::CONTENT_TYPE)
            .and_then(|v| v.to_str().ok())
            != Some("image/png")
        {
            return Err(ApiError(
                StatusCode::UNSUPPORTED_MEDIA_TYPE,
                "PNG avatar required",
            ));
        }
        let permit = state
            .avatar_uploads
            .clone()
            .try_acquire_owned()
            .map_err(|_| unavailable())?;
        let raw = tokio::time::timeout(Duration::from_secs(8), to_bytes(body, MAX_INPUT))
            .await
            .map_err(|_| ApiError(StatusCode::REQUEST_TIMEOUT, "avatar upload timed out"))?
            .map_err(|_| ApiError(StatusCode::PAYLOAD_TOO_LARGE, "avatar too large"))?;
        let png = tokio::task::spawn_blocking(move || {
            // The permit remains held even if the request future is cancelled.
            let normalized = normalize(&raw);
            (normalized, permit)
        })
        .await
        .map_err(|_| unavailable())?;
        let (png, _permit) = png;
        let png = png?;
        db_job(state, move |c| {
            let user = authenticate(c, &token)?;
            c.execute(
                "INSERT INTO avatars(user,png) VALUES(?1,?2)
                ON CONFLICT(user) DO UPDATE SET png=excluded.png",
                params![user, png],
            )?;
            Ok(())
        })
        .await?;
        return Ok(StatusCode::NO_CONTENT.into_response());
    }
    if path == "/api/me/avatar" && parts.method == axum::http::Method::DELETE {
        db_job(state, move |c| {
            let user = authenticate(c, &token)?;
            c.execute("DELETE FROM avatars WHERE user=?1", [user])?;
            Ok(())
        })
        .await?;
        return Ok(StatusCode::NO_CONTENT.into_response());
    }
    if parts.method == axum::http::Method::GET && path.starts_with("/api/avatars/") {
        let target = path
            .trim_start_matches("/api/avatars/")
            .parse::<i64>()
            .ok()
            .filter(|v| *v > 0)
            .ok_or_else(missing)?;
        let png = db_job(state, move |c| {
            let viewer = authenticate(c, &token)?;
            if !permitted(c, viewer, target)? {
                return Err(missing());
            }
            c.query_row("SELECT png FROM avatars WHERE user=?1", [target], |r| {
                r.get::<_, Vec<u8>>(0)
            })
            .optional()?
            .filter(|png| png.len() <= MAX_STORED)
            .ok_or_else(missing)
        })
        .await?;
        return Ok(([(header::CONTENT_TYPE, "image/png")], png).into_response());
    }
    Err(missing())
}

pub(super) async fn dispatch(state: ApiState, request: Request) -> Response {
    let mut response = match handle(state, request).await {
        Ok(r) => r,
        Err(e) => e.into_response(),
    };
    response
        .headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    response.headers_mut().insert(
        header::X_CONTENT_TYPE_OPTIONS,
        HeaderValue::from_static("nosniff"),
    );
    response
}
