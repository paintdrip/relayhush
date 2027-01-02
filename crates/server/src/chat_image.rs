//! Image-only attachments. All upload and retrieval paths recheck room access.
use super::*;
use axum::body::Bytes;
use axum::http::{header, HeaderValue, Method};
use image::{
    codecs::png::{PngDecoder, PngEncoder},
    DynamicImage, ExtendedColorType, ImageEncoder, Limits,
};
use std::io::Cursor;
use std::time::Duration;

const MAX_BYTES: usize = 8 * 1024 * 1024;
const MAX_THUMB: usize = 512 * 1024;
const MAX_SIDE: u32 = 4096;
const MAX_PIXELS: u64 = 12_000_000;
const ROOM_QUOTA: i64 = 256 * 1024 * 1024;

pub(super) fn schema(c: &Connection) -> rusqlite::Result<()> {
    c.execute_batch(
        "CREATE TABLE IF NOT EXISTS message_images(
       message INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
       png BLOB NOT NULL CHECK(length(png)<=8388608),
       thumbnail BLOB NOT NULL CHECK(length(thumbnail)<=524288),
       width INTEGER NOT NULL,height INTEGER NOT NULL);",
    )
}
pub(super) fn metadata(c: &Connection, message: i64) -> ApiResult<Option<Value>> {
    Ok(c.query_row("SELECT width,height,length(png) FROM message_images WHERE message=?1",
        [message],|r|Ok(json!({"width":r.get::<_,u32>(0)?,"height":r.get::<_,u32>(1)?,"bytes":r.get::<_,u64>(2)?}))).optional()?)
}
fn missing() -> ApiError {
    ApiError(StatusCode::NOT_FOUND, "image not found")
}
fn unavailable() -> ApiError {
    ApiError(
        StatusCode::SERVICE_UNAVAILABLE,
        "image service temporarily unavailable",
    )
}
fn too_large() -> ApiError {
    ApiError(StatusCode::PAYLOAD_TOO_LARGE, "image exceeds allowed size")
}
fn authorize(c: &Connection, token: &str, room: i64) -> ApiResult<i64> {
    if token.len() != 43 {
        return Err(unauthorized());
    }
    let who = c
        .query_row(
            "SELECT id FROM users WHERE token_hash=?1 AND expires>?2",
            params![hash(token), now()],
            |r| r.get(0),
        )
        .optional()?
        .ok_or_else(unauthorized)?;
    member(c, room, who)?;
    if channel(c, room)?.is_some_and(|(_, kind)| kind == "voice") {
        return Err(forbidden());
    }
    Ok(who)
}
enum Route {
    Upload(i64),
    Download(i64, i64, bool),
}
fn route(path: &str) -> Option<Route> {
    let parts: Vec<&str> = path.split('/').collect();
    match parts.as_slice() {
        ["", "api", "spaces", room, "messages", "image"] => Some(Route::Upload(room.parse().ok()?)),
        ["", "api", "spaces", room, "messages", id, kind @ ("image" | "thumbnail")] => Some(
            Route::Download(room.parse().ok()?, id.parse().ok()?, *kind == "thumbnail"),
        ),
        _ => None,
    }
}
pub(super) fn handles(path: &str) -> bool {
    route(path).is_some()
}

// Strip non-raster metadata before decoder sees it. Reject animation and trailing
// bytes; no decompression of text/profiles or arbitrary file format is allowed.
fn raster_chunks(raw: &[u8]) -> ApiResult<Vec<u8>> {
    let mut clean = Vec::with_capacity(raw.len());
    clean.extend_from_slice(&raw[..8]);
    let mut at = 8;
    for _ in 0..4096 {
        let header = raw
            .get(at..at + 8)
            .ok_or_else(|| bad("invalid PNG chunks"))?;
        let length = u32::from_be_bytes(header[..4].try_into().unwrap()) as usize;
        let end = at
            .checked_add(12)
            .and_then(|n| n.checked_add(length))
            .ok_or_else(|| bad("invalid PNG chunks"))?;
        let chunk = raw.get(at..end).ok_or_else(|| bad("invalid PNG chunks"))?;
        let kind = &header[4..8];
        if matches!(kind, b"IHDR" | b"PLTE" | b"tRNS" | b"IDAT" | b"IEND") {
            clean.extend_from_slice(chunk);
        } else if kind[0].is_ascii_uppercase() || matches!(kind, b"acTL" | b"fcTL" | b"fdAT") {
            return Err(bad("unsupported PNG chunk"));
        }
        at = end;
        if kind == b"IEND" {
            return if at == raw.len() {
                Ok(clean)
            } else {
                Err(bad("unexpected trailing PNG data"))
            };
        }
    }
    Err(bad("invalid PNG chunks"))
}
// Bytes::from_owner retains this permit through the response body and all
// zero-copy transport clones; cancel/drop and ordinary body consumption release it.
struct HeldDownload {
    png: Vec<u8>,
    _permit: tokio::sync::OwnedSemaphorePermit,
}
impl AsRef<[u8]> for HeldDownload {
    fn as_ref(&self) -> &[u8] {
        &self.png
    }
}
struct Raster {
    png: Vec<u8>,
    thumbnail: Vec<u8>,
    width: u32,
    height: u32,
}
fn encode(pixels: &image::RgbaImage) -> ApiResult<Vec<u8>> {
    let mut out = Vec::new();
    PngEncoder::new(&mut out)
        .write_image(
            pixels.as_raw(),
            pixels.width(),
            pixels.height(),
            ExtendedColorType::Rgba8,
        )
        .map_err(|_| unavailable())?;
    Ok(out)
}
fn normalize(raw: &[u8]) -> ApiResult<Raster> {
    if raw.len() > MAX_BYTES {
        return Err(too_large());
    }
    if raw.len() < 33 || !raw.starts_with(b"\x89PNG\r\n\x1a\n") || &raw[8..16] != b"\0\0\0\rIHDR" {
        return Err(bad("invalid PNG image"));
    }
    let w = u32::from_be_bytes(raw[16..20].try_into().unwrap());
    let h = u32::from_be_bytes(raw[20..24].try_into().unwrap());
    if w == 0 || h == 0 || w > MAX_SIDE || h > MAX_SIDE || u64::from(w) * u64::from(h) > MAX_PIXELS
    {
        return Err(too_large());
    }
    if raw[24] > 8 {
        return Err(bad("PNG must use 8-bit or lower channel depth"));
    }
    let mut limits = Limits::default();
    limits.max_image_width = Some(MAX_SIDE);
    limits.max_image_height = Some(MAX_SIDE);
    limits.max_alloc = Some(64 * 1024 * 1024);
    let decoder = PngDecoder::with_limits(Cursor::new(raster_chunks(raw)?), limits)
        .map_err(|_| bad("invalid PNG image"))?;
    let pixels = DynamicImage::from_decoder(decoder)
        .map_err(|_| bad("invalid PNG image"))?
        .into_rgba8();
    if pixels.dimensions() != (w, h) {
        return Err(bad("invalid PNG image dimensions"));
    }
    let thumbnail = if pixels.width() > 320 || pixels.height() > 240 {
        DynamicImage::ImageRgba8(pixels.clone())
            .thumbnail(320, 240)
            .into_rgba8()
    } else {
        pixels.clone()
    };
    let png = encode(&pixels)?;
    let thumbnail = encode(&thumbnail)?;
    if png.len() > MAX_BYTES || thumbnail.len() > MAX_THUMB {
        return Err(too_large());
    }
    Ok(Raster {
        png,
        thumbnail,
        width: w,
        height: h,
    })
}
async fn db_job<T: Send + 'static>(
    state: ApiState,
    f: impl FnOnce(&mut Connection) -> ApiResult<T> + Send + 'static,
) -> ApiResult<T> {
    tokio::task::spawn_blocking(move || {
        let mut c = state.db.lock().map_err(|_| unavailable())?;
        f(&mut c)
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
    let route = route(parts.uri.path()).ok_or_else(missing)?;
    match route {
        Route::Upload(room) if parts.method == Method::POST => {
            let auth = token.clone();
            db_job(state.clone(), move |c| authorize(c, &auth, room)).await?;
            if parts
                .headers
                .get(header::CONTENT_TYPE)
                .and_then(|v| v.to_str().ok())
                != Some("image/png")
            {
                return Err(ApiError(
                    StatusCode::UNSUPPORTED_MEDIA_TYPE,
                    "PNG image required",
                ));
            }
            let permit = state
                .image_io
                .clone()
                .try_acquire_owned()
                .map_err(|_| unavailable())?;
            let raw = tokio::time::timeout(Duration::from_secs(8), to_bytes(body, MAX_BYTES))
                .await
                .map_err(|_| ApiError(StatusCode::REQUEST_TIMEOUT, "image upload timed out"))?
                .map_err(|_| too_large())?;
            let (raster, permit) = tokio::task::spawn_blocking(move || (normalize(&raw), permit))
                .await
                .map_err(|_| unavailable())?;
            let raster = raster?;
            let value=db_job(state,move|c|{
                let _permit=permit;
                let who=authorize(c,&token,room)?; // recheck access after body processing
                let tx=c.transaction()?;
                let used:i64=tx.query_row("SELECT COALESCE(SUM(length(i.png)+length(i.thumbnail)),0) FROM message_images i JOIN messages m ON m.id=i.message WHERE m.space=?1",[room],|r|r.get(0))?;
                if used + (raster.png.len()+raster.thumbnail.len()) as i64 > ROOM_QUOTA {return Err(ApiError(StatusCode::INSUFFICIENT_STORAGE,"room image quota reached"));}
                tx.execute("INSERT INTO messages(space,user,text,created) VALUES(?1,?2,'',?3)",params![room,who,now()])?;
                let id=tx.last_insert_rowid();
                tx.execute("INSERT INTO message_images(message,png,thumbnail,width,height) VALUES(?1,?2,?3,?4,?5)",
                    params![id,raster.png,raster.thumbnail,raster.width,raster.height])?;
                let value=chat_meta::decorate(&tx,who,message(&tx,id)?)?;
                tx.commit()?;
                Ok(value)
            }).await?;
            let mut response = Json(value).into_response();
            response
                .headers_mut()
                .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
            Ok(response)
        }
        Route::Download(room, id, thumbnail) if parts.method == Method::GET => {
            let permit = state
                .image_io
                .clone()
                .try_acquire_owned()
                .map_err(|_| unavailable())?;
            let held=db_job(state,move|c|{
                authorize(c,&token,room)?;
                // Paths carry only opaque row IDs. SQL joins with exact room;
                // no filesystem paths or arbitrary external URLs are accepted.
                let q=if thumbnail {"SELECT i.thumbnail FROM message_images i JOIN messages m ON m.id=i.message WHERE m.space=?1 AND m.id=?2"}
                    else {"SELECT i.png FROM message_images i JOIN messages m ON m.id=i.message WHERE m.space=?1 AND m.id=?2"};
                let png=c.query_row(q,params![room,id],|r|r.get::<_,Vec<u8>>(0)).optional()?.ok_or_else(missing)?;
                Ok(HeldDownload {png,_permit:permit})
            }).await?;
            if held.png.len() > if thumbnail { MAX_THUMB } else { MAX_BYTES } {
                return Err(unavailable());
            }
            let mut response = Bytes::from_owner(held).into_response();
            response
                .headers_mut()
                .insert(header::CONTENT_TYPE, HeaderValue::from_static("image/png"));
            response
                .headers_mut()
                .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
            response.headers_mut().insert(
                "x-content-type-options",
                HeaderValue::from_static("nosniff"),
            );
            Ok(response)
        }
        _ => Err(missing()),
    }
}
pub(super) async fn dispatch(state: ApiState, request: Request) -> Response {
    match handle(state, request).await {
        Ok(response) => response,
        Err(e) => e.into_response(),
    }
}
