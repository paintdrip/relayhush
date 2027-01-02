//! Static PNG attachments; all transport is exact authenticated control-origin HTTP.
use crate::{ControlError, Endpoint, Message};
use image::{
    DynamicImage, ExtendedColorType, ImageEncoder, Limits,
    codecs::png::{PngDecoder, PngEncoder},
};
use serde::Deserialize;
use std::{io::Cursor, sync::Arc};
pub const MAX_IMAGE_BYTES: usize = 8 * 1024 * 1024;
const MAX_THUMB_BYTES: usize = 512 * 1024;
const MAX_SIDE: u32 = 4096;
const MAX_PIXELS: u64 = 12_000_000;
#[derive(Clone, Deserialize, PartialEq, Eq)]
pub struct ImageAttachment {
    pub width: u32,
    pub height: u32,
    pub bytes: u64,
}
#[derive(Clone)]
pub struct ImagePixels {
    pub width: u32,
    pub height: u32,
    pub rgba: Vec<u8>,
}
pub struct PreparedImage {
    pub png: Arc<Vec<u8>>,
    pub preview: ImagePixels,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ImageProblem {
    TooLarge,
    Invalid,
    ReadFailed,
}

fn strip_chunks(raw: &[u8]) -> Result<Vec<u8>, ImageProblem> {
    let mut clean = Vec::with_capacity(raw.len());
    clean.extend_from_slice(&raw[..8]);
    let mut at = 8;
    for _ in 0..4096 {
        let header = raw.get(at..at + 8).ok_or(ImageProblem::Invalid)?;
        let length = u32::from_be_bytes(header[..4].try_into().unwrap()) as usize;
        let end = at
            .checked_add(12)
            .and_then(|n| n.checked_add(length))
            .ok_or(ImageProblem::Invalid)?;
        let chunk = raw.get(at..end).ok_or(ImageProblem::Invalid)?;
        let kind = &header[4..8];
        if matches!(kind, b"IHDR" | b"PLTE" | b"tRNS" | b"IDAT" | b"IEND") {
            clean.extend_from_slice(chunk);
        } else if kind[0].is_ascii_uppercase() || matches!(kind, b"acTL" | b"fcTL" | b"fdAT") {
            return Err(ImageProblem::Invalid);
        }
        at = end;
        if kind == b"IEND" {
            return if at == raw.len() {
                Ok(clean)
            } else {
                Err(ImageProblem::Invalid)
            };
        }
    }
    Err(ImageProblem::Invalid)
}
fn decode(raw: &[u8], thumbnail: bool) -> Result<image::RgbaImage, ImageProblem> {
    if raw.len()
        > if thumbnail {
            MAX_THUMB_BYTES
        } else {
            MAX_IMAGE_BYTES
        }
    {
        return Err(ImageProblem::TooLarge);
    }
    if raw.len() < 33 || !raw.starts_with(b"\x89PNG\r\n\x1a\n") || &raw[8..16] != b"\0\0\0\rIHDR" {
        return Err(ImageProblem::Invalid);
    }
    let w = u32::from_be_bytes(raw[16..20].try_into().unwrap());
    let h = u32::from_be_bytes(raw[20..24].try_into().unwrap());
    let (max_w, max_h) = if thumbnail {
        (320, 240)
    } else {
        (MAX_SIDE, MAX_SIDE)
    };
    if w == 0 || h == 0 || w > max_w || h > max_h || u64::from(w) * u64::from(h) > MAX_PIXELS {
        return Err(ImageProblem::TooLarge);
    }
    if raw[24] > 8 {
        return Err(ImageProblem::Invalid);
    }
    let mut limits = Limits::default();
    limits.max_image_width = Some(max_w);
    limits.max_image_height = Some(max_h);
    limits.max_alloc = Some(64 * 1024 * 1024);
    let decoder = PngDecoder::with_limits(Cursor::new(strip_chunks(raw)?), limits)
        .map_err(|_| ImageProblem::Invalid)?;
    let pixels = DynamicImage::from_decoder(decoder)
        .map_err(|_| ImageProblem::Invalid)?
        .into_rgba8();
    if pixels.dimensions() != (w, h) {
        return Err(ImageProblem::Invalid);
    }
    Ok(pixels)
}
fn into_pixels(pixels: image::RgbaImage) -> ImagePixels {
    ImagePixels {
        width: pixels.width(),
        height: pixels.height(),
        rgba: pixels.into_raw(),
    }
}
// Only static raster pixels are uploaded; local path and original PNG metadata
// do not reach the control origin even before its independent normalization.
pub fn prepare(raw: &[u8]) -> Result<PreparedImage, ImageProblem> {
    encode_prepared(decode(raw, false)?)
}
pub fn prepare_rgba(
    width: usize,
    height: usize,
    bytes: Vec<u8>,
) -> Result<PreparedImage, ImageProblem> {
    if width == 0
        || height == 0
        || width > MAX_SIDE as usize
        || height > MAX_SIDE as usize
        || width.saturating_mul(height) > MAX_PIXELS as usize
    {
        return Err(ImageProblem::TooLarge);
    }
    if width.checked_mul(height).and_then(|n| n.checked_mul(4)) != Some(bytes.len()) {
        return Err(ImageProblem::Invalid);
    }
    encode_prepared(
        image::RgbaImage::from_raw(width as u32, height as u32, bytes)
            .ok_or(ImageProblem::Invalid)?,
    )
}
/// Decode only the owned Windows GPUI CF_DIB/BMP raster from an explicit paste.
/// No path lookup, arbitrary BMP attachment, or second clipboard read.
pub fn prepare_clipboard_bmp(raw: &[u8]) -> Result<PreparedImage, ImageProblem> {
    // GPUI prepends BITMAPFILEHEADER to CF_DIB. Bound the raw raster and
    // header before allocating or decoding. Canonical output is still <= 8 MiB.
    if raw.len() > MAX_PIXELS as usize * 4 + 128 * 1024 {
        return Err(ImageProblem::TooLarge);
    }
    if raw.len() < 54 || !raw.starts_with(b"BM") {
        return Err(ImageProblem::Invalid);
    }
    let le32 = |at: usize| u32::from_le_bytes(raw[at..at + 4].try_into().unwrap());
    let le16 = |at: usize| u16::from_le_bytes(raw[at..at + 2].try_into().unwrap());
    let offset = le32(10) as usize;
    let header = le32(14) as usize;
    if le32(2) as usize != raw.len()
        || !matches!(header, 40 | 52 | 56 | 108 | 124)
        || offset != 14 + header
        || offset > raw.len()
        || le16(26) != 1
        || le32(30) != 0 // BI_RGB: uncompressed, no external masks
        || le32(46) != 0
    // no color table
    {
        return Err(ImageProblem::Invalid);
    }
    let width = i32::from_le_bytes(raw[18..22].try_into().unwrap());
    let signed_height = i32::from_le_bytes(raw[22..26].try_into().unwrap());
    let height = signed_height.unsigned_abs();
    if width <= 0
        || height == 0
        || width as u32 > MAX_SIDE
        || height > MAX_SIDE
        || u64::from(width as u32) * u64::from(height) > MAX_PIXELS
    {
        return Err(ImageProblem::TooLarge);
    }
    let bytes_per_pixel = match le16(28) {
        24 => 3,
        32 => 4,
        _ => return Err(ImageProblem::Invalid),
    };
    let (width, height) = (width as usize, height as usize);
    // Rows are padded to DWORD boundaries; the validated dimensions keep
    // these calculations and the following allocation bounded.
    let stride = (width * bytes_per_pixel + 3) & !3;
    if offset + stride * height > raw.len() {
        return Err(ImageProblem::Invalid);
    }
    let mut rgba = Vec::with_capacity(width * height * 4);
    for y in 0..height {
        let row = if signed_height < 0 { y } else { height - 1 - y };
        let at = offset + row * stride;
        for pixel in raw[at..at + width * bytes_per_pixel].chunks_exact(bytes_per_pixel) {
            // BI_RGB 32-bit's high byte is reserved, not alpha. Do not
            // turn otherwise valid screenshots transparent when it is zero.
            rgba.extend_from_slice(&[pixel[2], pixel[1], pixel[0], 255]);
        }
    }
    prepare_rgba(width, height, rgba)
}
fn encode_prepared(pixels: image::RgbaImage) -> Result<PreparedImage, ImageProblem> {
    let mut png = Vec::new();
    PngEncoder::new(&mut png)
        .write_image(
            pixels.as_raw(),
            pixels.width(),
            pixels.height(),
            ExtendedColorType::Rgba8,
        )
        .map_err(|_| ImageProblem::Invalid)?;
    if png.len() > MAX_IMAGE_BYTES {
        return Err(ImageProblem::TooLarge);
    }
    let preview = into_pixels(if pixels.width() > 480 || pixels.height() > 360 {
        DynamicImage::ImageRgba8(pixels)
            .thumbnail(480, 360)
            .into_rgba8()
    } else {
        pixels
    });
    Ok(PreparedImage {
        png: Arc::new(png),
        preview,
    })
}
pub fn prepare_path(path: &std::path::Path) -> Result<PreparedImage, ImageProblem> {
    use std::{fs::File, io::Read};
    if !path.is_absolute()
        || !path
            .extension()
            .and_then(|e| e.to_str())
            .is_some_and(|e| e.eq_ignore_ascii_case("png"))
    {
        return Err(ImageProblem::Invalid);
    }
    #[cfg(windows)]
    {
        use std::path::{Component, Prefix};
        if !matches!(path.components().next(),Some(Component::Prefix(p)) if matches!(p.kind(),Prefix::Disk(_) | Prefix::VerbatimDisk(_)))
        {
            return Err(ImageProblem::Invalid);
        }
    }
    let metadata = std::fs::symlink_metadata(path).map_err(|_| ImageProblem::ReadFailed)?;
    if !metadata.is_file() {
        return Err(ImageProblem::Invalid);
    }
    if metadata.len() > MAX_IMAGE_BYTES as u64 {
        return Err(ImageProblem::TooLarge);
    }
    let file = File::open(path).map_err(|_| ImageProblem::ReadFailed)?;
    let metadata = file.metadata().map_err(|_| ImageProblem::ReadFailed)?;
    if !metadata.is_file() {
        return Err(ImageProblem::Invalid);
    }
    if metadata.len() > MAX_IMAGE_BYTES as u64 {
        return Err(ImageProblem::TooLarge);
    }
    let mut raw = Vec::new();
    file.take((MAX_IMAGE_BYTES + 1) as u64)
        .read_to_end(&mut raw)
        .map_err(|_| ImageProblem::ReadFailed)?;
    prepare(&raw)
}
fn status(res: &ureq::http::Response<ureq::Body>) -> Result<(), ControlError> {
    let code = res.status().as_u16();
    if (200..300).contains(&code) {
        Ok(())
    } else {
        Err(ControlError::Http(code))
    }
}
pub(crate) fn upload(
    agent: &ureq::Agent,
    endpoint: &Endpoint,
    token: Option<&str>,
    room: i64,
    png: &[u8],
) -> Result<Message, ControlError> {
    if png.len() > MAX_IMAGE_BYTES {
        return Err(ControlError::InvalidBody);
    }
    let mut request = agent
        .post(endpoint.url(&format!("/api/spaces/{room}/messages/image")))
        .header("Content-Type", "image/png");
    if let Some(token) = token {
        request = request.header("Authorization", format!("Bearer {token}"));
    }
    let mut response = request.send(png).map_err(|_| ControlError::Connection)?;
    status(&response)?;
    let body = response
        .body_mut()
        .with_config()
        .limit(1024 * 1024)
        .read_to_string()
        .map_err(|_| ControlError::InvalidBody)?;
    serde_json::from_str(&body).map_err(|_| ControlError::Incompatible)
}
pub(crate) fn download(
    agent: &ureq::Agent,
    endpoint: &Endpoint,
    token: Option<&str>,
    room: i64,
    id: i64,
    thumbnail: bool,
) -> Result<ImagePixels, ControlError> {
    let kind = if thumbnail { "thumbnail" } else { "image" };
    let mut request = agent.get(endpoint.url(&format!("/api/spaces/{room}/messages/{id}/{kind}")));
    if let Some(token) = token {
        request = request.header("Authorization", format!("Bearer {token}"));
    }
    let mut response = request.call().map_err(|_| ControlError::Connection)?;
    status(&response)?;
    if response
        .headers()
        .get("content-type")
        .and_then(|v| v.to_str().ok())
        != Some("image/png")
    {
        return Err(ControlError::InvalidBody);
    }
    let limit = if thumbnail {
        MAX_THUMB_BYTES
    } else {
        MAX_IMAGE_BYTES
    };
    let raw = response
        .body_mut()
        .with_config()
        .limit(limit as u64)
        .read_to_vec()
        .map_err(|_| ControlError::InvalidBody)?;
    decode(&raw, thumbnail)
        .map(into_pixels)
        .map_err(|_| ControlError::InvalidBody)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn synthetic_bmp(width: usize, height: usize, top_down: bool, pixel_bytes: usize) -> Vec<u8> {
        let stride = (width * pixel_bytes + 3) & !3;
        let mut bmp = vec![0; 54 + stride * height];
        bmp[..2].copy_from_slice(b"BM");
        let length = bmp.len() as u32;
        bmp[2..6].copy_from_slice(&length.to_le_bytes());
        bmp[10..14].copy_from_slice(&54u32.to_le_bytes());
        bmp[14..18].copy_from_slice(&40u32.to_le_bytes());
        bmp[18..22].copy_from_slice(&(width as i32).to_le_bytes());
        let signed_height = if top_down {
            -(height as i32)
        } else {
            height as i32
        };
        bmp[22..26].copy_from_slice(&signed_height.to_le_bytes());
        bmp[26..28].copy_from_slice(&1u16.to_le_bytes());
        bmp[28..30].copy_from_slice(&((pixel_bytes * 8) as u16).to_le_bytes());
        for y in 0..height {
            let row = if top_down { y } else { height - 1 - y };
            for x in 0..width {
                let offset = 54 + row * stride + x * pixel_bytes;
                let color = if y == height - 1 {
                    [90, 167, 43]
                } else if x < width / 2 {
                    [157, 49, 216]
                } else {
                    [90, 167, 43]
                };
                bmp[offset..offset + 3].copy_from_slice(&color);
            }
        }
        bmp
    }
    #[test]
    fn owned_clipboard_bmp_restores_colors_stride_orientation_and_opaque_alpha() {
        for top_down in [true, false] {
            for bytes in [3, 4] {
                for width in [3, 16] {
                    let bmp = synthetic_bmp(width, 12, top_down, bytes);
                    let prepared = prepare_clipboard_bmp(&bmp).unwrap();
                    assert_eq!(
                        (prepared.preview.width, prepared.preview.height),
                        (width as u32, 12)
                    );
                    let png = decode(&prepared.png, false).unwrap();
                    assert_eq!(png.get_pixel(0, 0).0, [216, 49, 157, 255]);
                    assert_eq!(png.get_pixel(width as u32 - 1, 0).0, [43, 167, 90, 255]);
                    assert_eq!(png.get_pixel(0, 11).0, [43, 167, 90, 255]);
                    assert!(prepared.png.starts_with(b"\x89PNG\r\n\x1a\n"));
                    assert_eq!(prepare(&bmp).err(), Some(ImageProblem::Invalid));
                }
            }
        }
    }
    #[test]
    fn owned_clipboard_bmp_rejects_bad_headers_and_unbounded_rasters() {
        let bmp = synthetic_bmp(3, 2, false, 3);
        assert_eq!(
            prepare_clipboard_bmp(&bmp[..bmp.len() - 1]).err(),
            Some(ImageProblem::Invalid)
        );
        for (start, field) in [(10, 4u32), (14, u32::MAX), (30, 1u32), (46, 1u32)] {
            let mut corrupted = bmp.clone();
            corrupted[start..start + 4].copy_from_slice(&field.to_le_bytes());
            assert_eq!(
                prepare_clipboard_bmp(&corrupted).err(),
                Some(ImageProblem::Invalid)
            );
        }
        for (start, field) in [(18, 4097i32), (22, i32::MIN), (22, 0)] {
            let mut corrupted = bmp.clone();
            corrupted[start..start + 4].copy_from_slice(&field.to_le_bytes());
            assert!(prepare_clipboard_bmp(&corrupted).is_err());
        }
    }
    #[test]
    fn upload_preparation_bounds_and_reencodes_actual_static_pixels() {
        let mut png = Vec::new();
        PngEncoder::new(&mut png)
            .write_image(&vec![128; 32 * 24 * 4], 32, 24, ExtendedColorType::Rgba8)
            .unwrap();
        let image = prepare(&png).unwrap();
        assert_eq!((image.preview.width, image.preview.height), (32, 24));
        assert_eq!(decode(&image.png, false).unwrap().dimensions(), (32, 24));
        assert_eq!(prepare(b"fake PNG").err(), Some(ImageProblem::Invalid));
        assert_eq!(
            prepare(&vec![0; MAX_IMAGE_BYTES + 1]).err(),
            Some(ImageProblem::TooLarge)
        );
        png[16..20].copy_from_slice(&u32::MAX.to_be_bytes());
        assert_eq!(prepare(&png).err(), Some(ImageProblem::TooLarge));
    }
}
