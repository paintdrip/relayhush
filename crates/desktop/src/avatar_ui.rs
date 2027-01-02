//! Bounded, account-scoped avatar transport and in-memory textures. No disk or
//! network waits on the render thread; nothing is persisted in preferences.
use crate::theme;
use eframe::egui::{self, ColorImage, TextureHandle, TextureOptions, Vec2};
use image::{DynamicImage, Limits, codecs::png::PngDecoder};
use relayhush_desktop::{Endpoint, tr};
use std::{
    collections::HashMap,
    fs::File,
    io::{Cursor, Read},
    path::{Path, PathBuf},
    sync::{
        Arc,
        atomic::{AtomicU64, Ordering},
        mpsc::{self, Receiver, SyncSender},
    },
    time::{Duration, Instant},
};

const MAX_INPUT: usize = 2 * 1024 * 1024;
const MAX_STORED: usize = 128 * 1024;
const MAX_CACHE: usize = 128;
const TTL: Duration = Duration::from_secs(12);
const REFRESH_AFTER: Duration = Duration::from_secs(6);

#[derive(Clone)]
struct Session {
    endpoint: Endpoint,
    token: String,
    id: i64,
    generation: u64,
}
struct Fetch {
    session: Session,
    epoch: u64,
    id: i64,
}
enum Change {
    Upload(PathBuf),
    #[cfg(feature = "gpui-shell")]
    UploadCrop(Crop),
    Remove,
}
struct Mutation {
    session: Session,
    operation: Change,
}
enum AvatarFetch {
    Image(Option<ColorImage>),
    Expired,
}
enum Answer {
    #[cfg(feature = "gpui-shell")]
    CropPicked {
        ticket: (u64, u64),
        result: Result<Option<Crop>, Notice>,
    },
    AuthExpired {
        generation: u64,
    },
    #[cfg(windows)]
    Picked {
        generation: u64,
        result: Result<Option<PathBuf>, relayhush_platform::avatar_picker::PickerUnavailable>,
    },
    Image {
        generation: u64,
        epoch: u64,
        id: i64,
        image: Option<ColorImage>,
    },
    Change {
        generation: u64,
        result: Notice,
    },
}
#[derive(Clone, Copy)]
enum Notice {
    #[cfg(any(windows, feature = "gpui-shell"))]
    PickerUnavailable,
    Saved,
    Removed,
    InvalidFile,
    Rejected,
    Expired,
    Busy,
}
impl Notice {
    fn label(self) -> &'static str {
        match self {
            #[cfg(any(windows, feature = "gpui-shell"))]
            Self::PickerUnavailable => tr(
                "File picker unavailable. Try again.",
                "Не удалось открыть выбор файла. Попробуйте снова.",
            ),
            Self::Saved => tr("Avatar updated", "Аватар обновлён"),
            Self::Removed => tr("Avatar removed", "Аватар удалён"),
            Self::InvalidFile => tr(
                "Choose a valid local PNG up to 2 MB and 2048 × 2048 pixels",
                "Выберите корректный PNG до 2 МБ и 2048 × 2048 пикселей",
            ),
            Self::Expired => tr(
                "Your sign-in expired. Sign in again.",
                "Срок входа истёк. Войдите снова.",
            ),
            Self::Rejected => tr(
                "Avatar request failed. Check image limits and server version.",
                "Не удалось изменить аватар. Проверьте ограничения изображения и версию сервера.",
            ),
            Self::Busy => tr(
                "Avatar worker is busy; try again",
                "Загрузка аватара занята; попробуйте снова",
            ),
        }
    }
}
#[cfg(feature = "gpui-shell")]
fn native_avatar(data: &ColorImage) -> Option<Arc<gpui::RenderImage>> {
    if data.size != [128, 128] || data.pixels.len() != 128 * 128 {
        return None;
    }
    let mut bytes = Vec::with_capacity(data.pixels.len() * 4);
    for c in &data.pixels {
        let [r, g, b, a] = c.to_srgba_unmultiplied();
        bytes.extend_from_slice(&[b, g, r, a]);
    }
    let img = image::RgbaImage::from_raw(128, 128, bytes)?;
    Some(Arc::new(gpui::RenderImage::new(vec![image::Frame::new(
        img,
    )])))
}
enum CachedAvatar {
    Legacy(TextureHandle),
    #[cfg(feature = "gpui-shell")]
    Native(Arc<gpui::RenderImage>),
}
impl CachedAvatar {
    fn from_received(
        ctx: &crate::service_ui::ServiceUi,
        pixels: ColorImage,
        generation: u64,
        id: i64,
    ) -> Option<Self> {
        match ctx {
            crate::service_ui::ServiceUi::Legacy(egui) => Some(Self::Legacy(egui.load_texture(
                format!("avatar-{generation}-{id}"),
                pixels,
                TextureOptions::LINEAR,
            ))),
            #[cfg(feature = "gpui-shell")]
            crate::service_ui::ServiceUi::Native(_) => native_avatar(&pixels).map(Self::Native),
        }
    }
}
struct Entry {
    image: Option<CachedAvatar>,
    // Exact decoded pixel equality avoids allocating a new renderer texture on
    // every authorized response, without relying on a potentially colliding hash.
    pixels: Option<ColorImage>,
    valid_until: Instant,
    retry_at: Instant,
    pending: bool,
    last_used: Instant,
}

impl Entry {
    fn empty(now: Instant) -> Self {
        Self {
            image: None,
            pixels: None,
            valid_until: now,
            retry_at: now,
            pending: false,
            last_used: now,
        }
    }

    fn expire(&mut self) {
        self.image = None;
        self.pixels = None;
    }

    fn receive(
        &mut self,
        ctx: &crate::service_ui::ServiceUi,
        pixels: Option<ColorImage>,
        generation: u64,
        id: i64,
        now: Instant,
    ) {
        self.pending = false;
        self.valid_until = now + TTL;
        self.retry_at = now + TTL;
        if let Some(pixels) = pixels {
            if self.image.is_none() || self.pixels.as_ref() != Some(&pixels) {
                self.image = CachedAvatar::from_received(ctx, pixels.clone(), generation, id);
                self.pixels = self.image.is_some().then_some(pixels);
            }
            if self.image.is_some() {
                // Renew before the existing authorization expires. A slow or
                // denied renewal cannot extend the previous authorization.
                self.retry_at = now + REFRESH_AFTER;
            }
        } else {
            // HTTP denial, deletion, invalid data or failed transport: never
            // keep displaying the previously authorized image.
            self.expire();
        }
    }
}

fn agent() -> ureq::Agent {
    ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .timeout_global(Some(Duration::from_secs(4)))
            .max_redirects(0)
            .proxy(None)
            .http_status_as_error(false)
            .build(),
    )
}
fn fetch_avatar(agent: &ureq::Agent, session: &Session, id: i64) -> AvatarFetch {
    let Ok(mut res) = agent
        .get(session.endpoint.url(&format!("/api/avatars/{id}")))
        .header("Authorization", format!("Bearer {}", session.token))
        .call()
    else {
        return AvatarFetch::Image(None);
    };
    if res.status().as_u16() == 401 {
        return AvatarFetch::Expired;
    }
    if res.status().as_u16() != 200
        || res
            .headers()
            .get("content-type")
            .and_then(|v| v.to_str().ok())
            != Some("image/png")
    {
        return AvatarFetch::Image(None);
    }
    let bytes = res
        .body_mut()
        .with_config()
        .limit(MAX_STORED as u64)
        .read_to_vec()
        .ok();
    AvatarFetch::Image(bytes.as_deref().and_then(decode_avatar))
}
fn decode_avatar(bytes: &[u8]) -> Option<ColorImage> {
    // Treat server bytes as untrusted. Only the canonical square from the
    // API is accepted; decoder allocation and dimensions are bounded.
    if bytes.len() < 33
        || bytes.len() > MAX_STORED
        || !bytes.starts_with(b"\x89PNG\r\n\x1a\n")
        || &bytes[16..24] != b"\0\0\0\x80\0\0\0\x80"
    {
        return None;
    }
    let mut limits = Limits::default();
    limits.max_image_width = Some(128);
    limits.max_image_height = Some(128);
    limits.max_alloc = Some(1024 * 1024);
    let decoder = PngDecoder::with_limits(Cursor::new(bytes), limits).ok()?;
    let pixels = DynamicImage::from_decoder(decoder).ok()?.into_rgba8();
    if pixels.dimensions() != (128, 128) {
        return None;
    }
    Some(ColorImage::from_rgba_unmultiplied(
        [128, 128],
        pixels.as_raw(),
    ))
}
fn png_local(path: &Path) -> bool {
    path.is_absolute()
        && path
            .extension()
            .and_then(|x| x.to_str())
            .is_some_and(|x| x.eq_ignore_ascii_case("png"))
        && local_drive(path)
}
#[cfg(windows)]
fn local_drive(path: &Path) -> bool {
    use std::path::{Component, Prefix};
    matches!(path.components().next(),Some(Component::Prefix(p)) if matches!(p.kind(),Prefix::Disk(_) | Prefix::VerbatimDisk(_)))
}
#[cfg(not(windows))]
fn local_drive(_path: &Path) -> bool {
    true
}

fn apply_selected_png(current: &mut String, selected: Option<PathBuf>) -> bool {
    if let Some(path) = selected.filter(|p| png_local(p)) {
        *current = path.to_string_lossy().into_owned();
        true
    } else {
        false
    }
}
fn read_selected(path: &Path) -> Option<Vec<u8>> {
    if !png_local(path) {
        return None;
    }
    let before = std::fs::symlink_metadata(path).ok()?;
    if !before.is_file() || before.len() > MAX_INPUT as u64 {
        return None;
    }
    let f = File::open(path).ok()?;
    let opened = f.metadata().ok()?;
    if !opened.is_file() || opened.len() > MAX_INPUT as u64 {
        return None;
    }
    let mut bytes = Vec::new();
    f.take((MAX_INPUT + 1) as u64)
        .read_to_end(&mut bytes)
        .ok()?;
    if bytes.len() > MAX_INPUT || !bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        return None;
    }
    Some(bytes)
}
/// Native crop holds only decoded raster pixels from one bounded read, never
/// a pathname that might later point to different content.
#[cfg(feature = "gpui-shell")]
#[derive(Clone)]
struct Crop {
    source: Arc<image::RgbaImage>,
    center: (f32, f32),
    zoom: f32,
}
#[cfg(feature = "gpui-shell")]
impl Crop {
    fn decode(raw: &[u8]) -> Option<Self> {
        if raw.len() < 33
            || raw.len() > MAX_INPUT
            || !raw.starts_with(b"\x89PNG\r\n\x1a\n")
            || &raw[8..16] != b"\0\0\0\rIHDR"
        {
            return None;
        }
        let w = u32::from_be_bytes(raw[16..20].try_into().ok()?);
        let h = u32::from_be_bytes(raw[20..24].try_into().ok()?);
        if !(1..=2048).contains(&w) || !(1..=2048).contains(&h) {
            return None;
        }
        // Match server policy: decode only raster chunks. Exclude compressed
        // text, profiles and animation chunks before they reach the decoder.
        let mut clean = Vec::with_capacity(raw.len());
        clean.extend_from_slice(&raw[..8]);
        let mut at = 8usize;
        let mut ended = false;
        for _ in 0..4096 {
            let header = raw.get(at..at.checked_add(8)?)?;
            let len = u32::from_be_bytes(header[..4].try_into().ok()?) as usize;
            let end = at.checked_add(12)?.checked_add(len)?;
            let chunk = raw.get(at..end)?;
            let kind = &header[4..8];
            if matches!(kind, b"IHDR" | b"PLTE" | b"tRNS" | b"IDAT" | b"IEND") {
                clean.extend_from_slice(chunk);
            } else if kind[0].is_ascii_uppercase() {
                return None;
            }
            at = end;
            if kind == b"IEND" {
                ended = at == raw.len();
                break;
            }
        }
        if !ended {
            return None;
        }
        let mut limits = Limits::default();
        limits.max_image_width = Some(2048);
        limits.max_image_height = Some(2048);
        limits.max_alloc = Some(48 * 1024 * 1024);
        let decoder = PngDecoder::with_limits(Cursor::new(clean), limits).ok()?;
        let source = DynamicImage::from_decoder(decoder).ok()?.into_rgba8();
        if source.dimensions() != (w, h) {
            return None;
        }
        Some(Self {
            source: Arc::new(source),
            center: (w as f32 / 2., h as f32 / 2.),
            zoom: 1.,
        })
    }
    fn side(&self) -> f32 {
        (self.source.width().min(self.source.height()) as f32 / self.zoom).max(1.)
    }
    fn adjust(&mut self, dx: f32, dy: f32, scale: f32) {
        if !dx.is_finite() || !dy.is_finite() || !scale.is_finite() || scale <= 0. {
            return;
        }
        self.zoom = (self.zoom * scale).clamp(1., 8.);
        let half = self.side() / 2.;
        self.center.0 =
            (self.center.0 + dx * self.side()).clamp(half, self.source.width() as f32 - half);
        self.center.1 =
            (self.center.1 + dy * self.side()).clamp(half, self.source.height() as f32 - half);
    }
    // Generate the exact canonical 128-square for both preview and upload.
    // Only 128×128 samples on the UI path, irrespective of source dimensions.
    fn raster(&self) -> image::RgbaImage {
        let side = self.side();
        let left = self.center.0 - side / 2.;
        let top = self.center.1 - side / 2.;
        image::RgbaImage::from_fn(128, 128, |x, y| {
            let x = (left + (x as f32 + 0.5) * side / 128.).floor() as u32;
            let y = (top + (y as f32 + 0.5) * side / 128.).floor() as u32;
            *self.source.get_pixel(
                x.min(self.source.width() - 1),
                y.min(self.source.height() - 1),
            )
        })
    }
    fn encoded(&self) -> Option<Vec<u8>> {
        use image::ImageEncoder;
        let raster = self.raster();
        let mut bytes = Vec::new();
        image::codecs::png::PngEncoder::new(&mut bytes)
            .write_image(raster.as_raw(), 128, 128, image::ExtendedColorType::Rgba8)
            .ok()?;
        (bytes.len() <= MAX_STORED).then_some(bytes)
    }
}
#[cfg(feature = "gpui-shell")]
fn decode_pick(result: Result<Option<PathBuf>, ()>) -> Result<Option<Crop>, Notice> {
    match result {
        Err(()) => Err(Notice::PickerUnavailable),
        Ok(None) => Ok(None),
        Ok(Some(path)) => read_selected(&path)
            .and_then(|bytes| Crop::decode(&bytes))
            .map(Some)
            .ok_or(Notice::InvalidFile),
    }
}
#[cfg(feature = "gpui-shell")]
fn crop_texture(crop: &Crop) -> Option<Arc<gpui::RenderImage>> {
    let raster = crop.raster();
    native_avatar(&ColorImage::from_rgba_unmultiplied(
        [128, 128],
        raster.as_raw(),
    ))
}
fn mutate_avatar(agent: &ureq::Agent, session: &Session, operation: Change) -> Notice {
    let url = session.endpoint.url("/api/me/avatar");
    let auth = format!("Bearer {}", session.token);
    let (result, success) = match operation {
        Change::Upload(path) => {
            let Some(bytes) = read_selected(&path) else {
                return Notice::InvalidFile;
            };
            (
                agent
                    .post(&url)
                    .header("Authorization", auth)
                    .header("Content-Type", "image/png")
                    .send(bytes.as_slice()),
                Notice::Saved,
            )
        }
        #[cfg(feature = "gpui-shell")]
        Change::UploadCrop(crop) => {
            let Some(bytes) = crop.encoded() else {
                return Notice::InvalidFile;
            };
            (
                agent
                    .post(&url)
                    .header("Authorization", auth)
                    .header("Content-Type", "image/png")
                    .send(bytes.as_slice()),
                Notice::Saved,
            )
        }
        Change::Remove => (
            agent.delete(&url).header("Authorization", auth).call(),
            Notice::Removed,
        ),
    };
    match result.map(|r| r.status().as_u16()) {
        Ok(204) => success,
        Ok(401) => Notice::Expired,
        _ => Notice::Rejected,
    }
}
fn valid_result(current: u64, requested: u64, current_epoch: u64, requested_epoch: u64) -> bool {
    current == requested && current_epoch == requested_epoch
}
fn is_fresh(now: Instant, until: Instant) -> bool {
    now < until
}

pub struct AvatarUi {
    fetch: SyncSender<Fetch>,
    mutations: SyncSender<Mutation>,
    results: Receiver<Answer>,
    #[cfg(windows)]
    picker_output: SyncSender<Answer>,
    #[cfg(feature = "gpui-shell")]
    crop_output: SyncSender<Answer>,
    #[cfg(feature = "gpui-shell")]
    crop_serial: u64,
    #[cfg(feature = "gpui-shell")]
    crop: Option<Crop>,
    #[cfg(feature = "gpui-shell")]
    crop_picture: Option<Arc<gpui::RenderImage>>,
    current: Arc<AtomicU64>,
    session: Option<Session>,
    epoch: u64,
    entries: HashMap<i64, Entry>,
    selected_path: String,
    notice: Option<Notice>,
    changing: bool,
    picking: bool,
}
impl AvatarUi {
    pub fn new(ctx: crate::service_ui::ServiceUi) -> Self {
        let (fetch, fetch_rx) = mpsc::sync_channel::<Fetch>(6);
        let (mutations, mutation_rx) = mpsc::sync_channel::<Mutation>(1);
        let (out, results) = mpsc::sync_channel::<Answer>(8);
        #[cfg(windows)]
        let picker_output = out.clone();
        #[cfg(feature = "gpui-shell")]
        let crop_output = out.clone();
        let current = Arc::new(AtomicU64::new(0));
        let current_fetch = current.clone();
        let wake = ctx.clone();
        let output = out.clone();
        std::thread::spawn(move || {
            let agent = agent();
            for job in fetch_rx {
                if current_fetch.load(Ordering::Acquire) != job.session.generation {
                    continue;
                }
                let answer = match fetch_avatar(&agent, &job.session, job.id) {
                    AvatarFetch::Expired => Answer::AuthExpired {
                        generation: job.session.generation,
                    },
                    AvatarFetch::Image(image) => Answer::Image {
                        generation: job.session.generation,
                        epoch: job.epoch,
                        id: job.id,
                        image,
                    },
                };
                if output.send(answer).is_err() {
                    break;
                }
                wake.request_repaint();
            }
        });
        let current_mutation = current.clone();
        std::thread::spawn(move || {
            let agent = agent();
            for job in mutation_rx {
                if current_mutation.load(Ordering::Acquire) != job.session.generation {
                    continue;
                }
                let result = mutate_avatar(&agent, &job.session, job.operation);
                if out
                    .send(Answer::Change {
                        generation: job.session.generation,
                        result,
                    })
                    .is_err()
                {
                    break;
                }
                ctx.request_repaint();
            }
        });
        Self {
            fetch,
            mutations,
            results,
            #[cfg(windows)]
            picker_output,
            #[cfg(feature = "gpui-shell")]
            crop_output,
            #[cfg(feature = "gpui-shell")]
            crop_serial: 0,
            #[cfg(feature = "gpui-shell")]
            crop: None,
            #[cfg(feature = "gpui-shell")]
            crop_picture: None,
            current,
            session: None,
            epoch: 0,
            entries: HashMap::new(),
            selected_path: String::new(),
            notice: None,
            changing: false,
            picking: false,
        }
    }
    pub fn open(&mut self, endpoint: Endpoint, token: String, id: i64) {
        self.clear();
        let generation = self.current.load(Ordering::Acquire);
        self.session = Some(Session {
            endpoint,
            token,
            id,
            generation,
        });
    }
    pub fn clear(&mut self) {
        self.current.fetch_add(1, Ordering::AcqRel);
        self.session = None;
        self.invalidate();
        self.selected_path.clear();
        self.notice = None;
        self.changing = false;
        self.picking = false;
        #[cfg(feature = "gpui-shell")]
        self.shell_cancel();
    }
    /// Invalidate immediately on observed permission/relationship changes. An
    /// in-flight old response may never recreate an invalidated texture.
    pub fn invalidate(&mut self) {
        self.epoch = self.epoch.wrapping_add(1);
        self.entries.clear();
    }
    /// True only for a definitive 401 from this still-current authentication generation.
    pub fn tick(&mut self, ctx: &crate::service_ui::ServiceUi) -> bool {
        while let Ok(answer) = self.results.try_recv() {
            let Some(session) = self.session.as_ref() else {
                continue;
            };
            match answer {
                #[cfg(feature = "gpui-shell")]
                Answer::CropPicked { ticket, result } if self.selection_is_current(ticket) => {
                    self.picking = false;
                    match result {
                        Ok(None) => {}
                        Ok(Some(crop)) => {
                            self.crop_picture = crop_texture(&crop);
                            self.crop = Some(crop);
                            self.notice = None;
                        }
                        Err(notice) => self.notice = Some(notice),
                    }
                }
                Answer::AuthExpired { generation }
                | Answer::Change {
                    generation,
                    result: Notice::Expired,
                } if generation == session.generation => return true,
                #[cfg(windows)]
                Answer::Picked { generation, result } if generation == session.generation => {
                    self.picking = false;
                    match result {
                        Ok(None) => {} // cancel preserves selection, existing image and notice
                        Ok(Some(path)) => {
                            if apply_selected_png(&mut self.selected_path, Some(path)) {
                                self.notice = None;
                            } else {
                                self.notice = Some(Notice::InvalidFile);
                            }
                        }
                        Err(_) => self.notice = Some(Notice::PickerUnavailable),
                    }
                }
                Answer::Image {
                    generation,
                    epoch,
                    id,
                    image,
                } if valid_result(session.generation, generation, self.epoch, epoch) => {
                    if let Some(entry) = self.entries.get_mut(&id) {
                        entry.receive(ctx, image, session.generation, id, Instant::now());
                    }
                }
                Answer::Change { generation, result } if generation == session.generation => {
                    self.changing = false;
                    self.notice = Some(result);
                    if matches!(result, Notice::Saved | Notice::Removed) {
                        self.selected_path.clear();
                        self.invalidate();
                    }
                }
                _ => {}
            }
        }
        let now = Instant::now();
        // Expired pictures are never displayed while waiting for authorization
        // renewal. Drop all expired texture resources, even on a hidden page.
        for entry in self.entries.values_mut() {
            if !is_fresh(now, entry.valid_until) {
                entry.expire();
            }
        }
        false
    }
    fn touch(&mut self, id: i64) -> Option<&Entry> {
        let session = self.session.as_ref()?;
        let now = Instant::now();
        if !self.entries.contains_key(&id)
            && self.entries.len() >= MAX_CACHE
            && let Some(old) = self
                .entries
                .iter()
                .filter(|(_, e)| !e.pending)
                .min_by_key(|(_, e)| e.last_used)
                .map(|(id, _)| *id)
        {
            self.entries.remove(&old);
        }
        if !self.entries.contains_key(&id) && self.entries.len() >= MAX_CACHE {
            return None;
        }
        let e = self.entries.entry(id).or_insert_with(|| Entry::empty(now));
        e.last_used = now;
        if !e.pending && now >= e.retry_at {
            if self
                .fetch
                .try_send(Fetch {
                    session: session.clone(),
                    epoch: self.epoch,
                    id,
                })
                .is_ok()
            {
                e.pending = true;
            } else {
                e.retry_at = now + Duration::from_millis(250);
            }
        }
        Some(e)
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_touch(&mut self, id: i64) {
        let _ = self.touch(id);
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_picture(&self, id: i64) -> Option<Arc<gpui::RenderImage>> {
        let entry = self.entries.get(&id)?;
        if self.session.is_none() || !is_fresh(Instant::now(), entry.valid_until) {
            return None;
        }
        match entry.image.as_ref()? {
            CachedAvatar::Native(img) => Some(img.clone()),
            CachedAvatar::Legacy(_) => None,
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_details(&self) -> (bool, Option<&'static str>) {
        (
            self.changing || self.picking,
            self.notice.map(Notice::label),
        )
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_begin_pick(&mut self) -> Option<(u64, u64)> {
        let session = self.session.as_ref()?;
        if self.changing || self.picking || self.crop.is_some() {
            return None;
        }
        self.crop_serial = self.crop_serial.wrapping_add(1);
        self.picking = true;
        Some((session.generation, self.crop_serial))
    }
    #[cfg(feature = "gpui-shell")]
    fn selection_is_current(&self, ticket: (u64, u64)) -> bool {
        self.picking
            && self
                .session
                .as_ref()
                .is_some_and(|s| ticket == (s.generation, self.crop_serial))
    }
    #[cfg(all(feature = "gpui-shell", not(windows)))]
    pub(super) fn shell_read_pick(
        &mut self,
        ticket: (u64, u64),
        result: Result<Option<PathBuf>, ()>,
        ctx: &crate::service_ui::ServiceUi,
    ) {
        if !self.selection_is_current(ticket) {
            return;
        }
        let output = self.crop_output.clone();
        let ctx = ctx.clone();
        if std::thread::Builder::new()
            .name("relayhush-avatar-decode".into())
            .spawn(move || {
                let result = decode_pick(result);
                let _ = output.send(Answer::CropPicked { ticket, result });
                ctx.request_repaint();
            })
            .is_err()
        {
            self.picking = false;
            self.notice = Some(Notice::Busy);
        }
    }
    #[cfg(all(feature = "gpui-shell", windows))]
    pub(super) fn shell_pick_windows(&mut self, ctx: &crate::service_ui::ServiceUi) {
        let Some(owner) = relayhush_platform::avatar_picker::active_owner() else {
            self.notice = Some(Notice::PickerUnavailable);
            return;
        };
        let Some(ticket) = self.shell_begin_pick() else {
            return;
        };
        let output = self.crop_output.clone();
        let ctx = ctx.clone();
        let title = tr("Choose a PNG avatar", "Выберите PNG для аватара");
        if std::thread::Builder::new()
            .name("relayhush-avatar-picker".into())
            .spawn(move || {
                let selection =
                    relayhush_platform::avatar_picker::choose_png(owner, title).map_err(|_| ());
                let result = decode_pick(selection);
                let _ = output.send(Answer::CropPicked { ticket, result });
                ctx.request_repaint();
            })
            .is_err()
        {
            self.picking = false;
            self.notice = Some(Notice::PickerUnavailable);
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_has_crop(&self) -> bool {
        self.crop.is_some()
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_crop_picture(&self) -> Option<Arc<gpui::RenderImage>> {
        self.crop_picture.clone()
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_adjust(&mut self, x: f32, y: f32, scale: f32) {
        if let Some(crop) = self.crop.as_mut() {
            crop.adjust(x, y, scale);
            self.crop_picture = crop_texture(crop);
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_cancel(&mut self) {
        self.crop_serial = self.crop_serial.wrapping_add(1);
        self.picking = false;
        self.crop = None;
        self.crop_picture = None;
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_apply(&mut self, remove: bool) {
        if self.session.is_none() || self.changing || self.picking {
            return;
        }
        if remove {
            if self.crop.is_none() {
                self.change(Change::Remove);
            }
        } else if let Some(crop) = self.crop.take() {
            self.crop_picture = None;
            self.change(Change::UploadCrop(crop));
        }
    }
    pub fn show(&mut self, ui: &mut egui::Ui, name: &str, id: i64, size: f32) {
        let now = Instant::now();
        let Some(e) = self.touch(id) else {
            theme::avatar(ui, name, id, size);
            return;
        };
        if is_fresh(now, e.valid_until)
            && let Some(CachedAvatar::Legacy(texture)) = &e.image
        {
            ui.add(
                egui::Image::new((texture.id(), Vec2::splat(size)))
                    .corner_radius(crate::theme::avatar_radius(size))
                    .alt_text(tr("Profile avatar", "Аватар профиля")),
            );
            let next = if e.pending {
                e.valid_until
            } else {
                e.retry_at.min(e.valid_until)
            };
            ui.ctx()
                .request_repaint_after(next.saturating_duration_since(now));
        } else {
            theme::avatar(ui, name, id, size);
            if !e.pending {
                ui.ctx()
                    .request_repaint_after(e.retry_at.saturating_duration_since(now));
            }
        }
    }
    fn change(&mut self, operation: Change) {
        let Some(session) = self.session.clone() else {
            return;
        };
        if self.changing {
            return;
        }
        if self
            .mutations
            .try_send(Mutation { session, operation })
            .is_ok()
        {
            self.changing = true;
            self.notice = None;
        } else {
            self.notice = Some(Notice::Busy);
        }
    }
    #[cfg(windows)]
    pub(super) fn pick(&mut self, ctx: &crate::service_ui::ServiceUi) {
        if self.changing || self.picking {
            return;
        }
        let Some(session) = self.session.as_ref() else {
            return;
        };
        let Some(owner) = relayhush_platform::avatar_picker::active_owner() else {
            self.notice = Some(Notice::PickerUnavailable);
            return;
        };
        let generation = session.generation;
        let output = self.picker_output.clone();
        let ctx = ctx.clone();
        let title = tr("Choose a PNG avatar", "Выберите PNG для аватара");
        self.picking = true;
        if std::thread::Builder::new()
            .name("relayhush-avatar-picker".into())
            .spawn(move || {
                let result = relayhush_platform::avatar_picker::choose_png(owner, title);
                let _ = output.send(Answer::Picked { generation, result });
                ctx.request_repaint();
            })
            .is_err()
        {
            self.picking = false;
            self.notice = Some(Notice::PickerUnavailable);
        }
    }
    pub fn settings(&mut self, ui: &mut egui::Ui, name: &str, id: i64) {
        if !self.session.as_ref().is_some_and(|s| s.id == id) {
            return;
        }
        ui.heading(tr("Profile avatar", "Аватар профиля"));
        ui.horizontal(|ui| {
            self.show(ui, name, id, 64.0);
            ui.label(egui::RichText::new(name).strong());
        });
        ui.small(tr("PNG only · up to 2 MB and 2048 × 2048. Center-cropped. Visible to you, friends and shared private groups (except blocks).","Только PNG · до 2 МБ и 2048 × 2048. Обрезается по центру. Виден вам, друзьям и участникам общих приватных групп (кроме блокировок)."));
        // Only while the profile controls are open; selecting a file never
        // uploads it. A deliberate Apply click starts the bounded worker.
        let dropped = ui.input(|i| {
            i.raw
                .dropped_files
                .iter()
                .filter_map(|f| f.path.clone())
                .find(|p| png_local(p))
        });
        apply_selected_png(&mut self.selected_path, dropped);
        ui.add_enabled_ui(!self.changing && !self.picking, |ui| {
            #[cfg(not(windows))]
            ui.label(tr("Drop a PNG here", "Перетащите PNG сюда"));
            #[cfg(windows)]
            if ui.button(tr("Choose file…", "Выбрать файл…")).clicked() {
                self.pick(&crate::service_ui::ServiceUi::from(ui.ctx()));
            }
            ui.collapsing(
                tr("Or enter a file path", "Или указать путь к файлу"),
                |ui| {
                    ui.add(
                        egui::TextEdit::singleline(&mut self.selected_path)
                            .hint_text(tr("Path to PNG", "Путь к PNG"))
                            .desired_width(ui.available_width()),
                    );
                },
            );
            if let Some(name) = Path::new(&self.selected_path).file_name() {
                ui.label(name.to_string_lossy());
            }
            ui.horizontal_wrapped(|ui| {
                if ui
                    .add_enabled(
                        png_local(Path::new(&self.selected_path)),
                        egui::Button::new(tr("Upload avatar", "Загрузить аватар")),
                    )
                    .clicked()
                {
                    self.change(Change::Upload(PathBuf::from(&self.selected_path)));
                }
                if ui.button(tr("Remove avatar", "Удалить аватар")).clicked() {
                    self.change(Change::Remove);
                }
            });
        });
        if self.changing || self.picking {
            ui.spinner();
        }
        if let Some(notice) = self.notice {
            ui.label(notice.label());
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_canonical_avatar_is_a_texture() {
        let mut bytes = Vec::new();
        use image::ImageEncoder;
        image::codecs::png::PngEncoder::new(&mut bytes)
            .write_image(
                &vec![255; 128 * 128 * 4],
                128,
                128,
                image::ExtendedColorType::Rgba8,
            )
            .unwrap();
        assert_eq!(decode_avatar(&bytes).unwrap().size, [128, 128]);
        assert!(decode_avatar(b"not png").is_none());
        let mut tiny = Vec::new();
        image::codecs::png::PngEncoder::new(&mut tiny)
            .write_image(&[0, 0, 0, 255], 1, 1, image::ExtendedColorType::Rgba8)
            .unwrap();
        assert!(decode_avatar(&tiny).is_none());
        assert!(decode_avatar(&vec![0; 128 * 1024 + 1]).is_none());
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn refresh_retains_identical_native_texture_and_denial_clears_it() {
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let t = Instant::now();
        let mut entry = Entry::empty(t);
        let pixels = ColorImage::new([128, 128], egui::Color32::RED);
        entry.receive(&ui, Some(pixels.clone()), 1, 42, t);
        let Some(CachedAvatar::Native(first)) = &entry.image else {
            panic!("native image")
        };
        let first = first.clone();
        assert!(entry.retry_at < entry.valid_until);
        let t2 = entry.retry_at;
        entry.receive(&ui, Some(pixels), 1, 42, t2);
        let Some(CachedAvatar::Native(second)) = &entry.image else {
            panic!("native image")
        };
        assert!(Arc::ptr_eq(&first, second));
        assert_eq!(entry.valid_until, t2 + TTL);
        let different = ColorImage::new([128, 128], egui::Color32::BLUE);
        entry.receive(&ui, Some(different), 1, 42, t2);
        let Some(CachedAvatar::Native(third)) = &entry.image else {
            panic!("native image")
        };
        assert!(!Arc::ptr_eq(&first, third));
        entry.receive(&ui, None, 1, 42, t2);
        assert!(entry.image.is_none());
        assert!(entry.pixels.is_none());
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn one_authorized_avatar_creates_only_the_active_renderer_object() {
        let c = egui::Color32::from_rgb(0x88, 0x33, 0x11);
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let pixels = ColorImage::new([128, 128], c);
        let img = CachedAvatar::from_received(&ui, pixels.clone(), 7, 42).unwrap();
        let CachedAvatar::Native(img) = img else {
            panic!("legacy texture in native view")
        };
        assert_eq!(&img.as_bytes(0).unwrap()[..4], &[0x11, 0x33, 0x88, 255]);
        let legacy = egui::Context::default();
        let legacy_ui = crate::service_ui::ServiceUi::from(&legacy);
        assert!(matches!(
            CachedAvatar::from_received(&legacy_ui, pixels, 7, 42),
            Some(CachedAvatar::Legacy(_))
        ));
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn native_avatar_accepts_only_canonical_pixels_and_uses_bgra() {
        let c = egui::Color32::from_rgb(0x88, 0x33, 0x11);
        let source = ColorImage::new([128, 128], c);
        let native = native_avatar(&source).unwrap();
        assert_eq!(&native.as_bytes(0).unwrap()[..4], &[0x11, 0x33, 0x88, 255]);
        assert!(native_avatar(&ColorImage::new([129, 128], c)).is_none());
    }
    #[test]
    fn cache_drops_expired_and_old_session_results() {
        let t = Instant::now();
        assert!(valid_result(3, 3, 7, 7));
        assert!(!valid_result(3, 4, 7, 7));
        assert!(!valid_result(3, 3, 7, 8));
        assert!(is_fresh(t, t + Duration::from_secs(1)));
        assert!(!is_fresh(t + Duration::from_secs(1), t));
    }
}

#[cfg(test)]
#[test]
fn cancelling_native_selection_does_not_change_previous_png_path() {
    let path = std::env::temp_dir().join("avatar-fixture.png");
    let mut selected = path.to_string_lossy().into_owned();
    let original = selected.clone();
    assert!(!apply_selected_png(&mut selected, None));
    assert_eq!(selected, original);
    assert!(!apply_selected_png(
        &mut selected,
        Some(path.with_extension("svg"))
    ));
    assert_eq!(selected, original);
    let next = path.with_file_name("new-avatar.png");
    assert!(apply_selected_png(&mut selected, Some(next.clone())));
    assert_eq!(selected, next.to_string_lossy());
}

#[cfg(test)]
mod rejected_session_tests {
    use super::*;
    use std::{io::Write, net::TcpListener};
    // Ordinary read and change responses from a dedicated local test server.
    #[test]
    fn only_a_real_unauthorized_avatar_response_revokes_the_current_identity() {
        for status in [401, 403] {
            let listener = TcpListener::bind("127.0.0.1:0").unwrap();
            let port = listener.local_addr().unwrap().port();
            let worker = std::thread::spawn(move || {
                for _ in 0..2 {
                    let (mut client, _) = listener.accept().unwrap();
                    let mut request = [0; 512];
                    let n = client.read(&mut request).unwrap();
                    assert!(n > 0);
                    write!(client,"HTTP/1.1 {status} Rejected\r\nConnection: close\r\nContent-Length: 0\r\n\r\n").unwrap();
                }
            });
            let session = Session {
                endpoint: Endpoint::parse(&format!("http://127.0.0.1:{port}")).unwrap(),
                token: "local-fixture".into(),
                id: 7,
                generation: 3,
            };
            assert_eq!(
                matches!(fetch_avatar(&agent(), &session, 11), AvatarFetch::Expired),
                status == 401
            );
            assert_eq!(
                matches!(
                    mutate_avatar(&agent(), &session, Change::Remove),
                    Notice::Expired
                ),
                status == 401
            );
            worker.join().unwrap();
        }
    }
}

#[cfg(all(test, feature = "gpui-shell"))]
#[test]
fn crop_preview_is_clamped_and_uses_immutable_pixels() {
    use image::{ImageEncoder, Rgba, RgbaImage};
    let img = RgbaImage::from_fn(256, 128, |x, _| {
        if x < 128 {
            Rgba([255, 0, 0, 255])
        } else {
            Rgba([0, 0, 255, 255])
        }
    });
    let mut png = Vec::new();
    image::codecs::png::PngEncoder::new(&mut png)
        .write_image(img.as_raw(), 256, 128, image::ExtendedColorType::Rgba8)
        .unwrap();
    let mut crop = Crop::decode(&png).unwrap();
    png.fill(0);
    crop.adjust(-100.0, 0.0, 1.0);
    assert_eq!(crop.raster().get_pixel(127, 64).0, [255, 0, 0, 255]);
    crop.adjust(100.0, 0.0, 1.0);
    assert_eq!(crop.raster().get_pixel(0, 64).0, [0, 0, 255, 255]);
    crop.adjust(0.0, 0.0, 2.0);
    assert_eq!(crop.raster().dimensions(), (128, 128));
    assert!(Crop::decode(&png).is_none());
    assert!(Crop::decode(&vec![0; MAX_INPUT + 1]).is_none());
}

#[cfg(all(test, feature = "gpui-shell"))]
#[test]
fn replacing_a_native_avatar_pick_rejects_the_original_worker_reply() {
    let (ui, _events) = crate::service_ui::ServiceUi::native();
    let mut avatars = AvatarUi::new(ui.clone());
    avatars.open(
        Endpoint::parse("https://example.test").unwrap(),
        "unused-local-fixture".into(),
        1,
    );
    let stale = avatars.shell_begin_pick().unwrap();
    avatars.shell_cancel();
    let current = avatars.shell_begin_pick().unwrap();
    assert_ne!(stale, current);
    assert!(
        avatars
            .crop_output
            .send(Answer::CropPicked {
                ticket: stale,
                result: Err(Notice::InvalidFile),
            })
            .is_ok()
    );
    assert!(!avatars.tick(&ui));
    assert!(avatars.picking && avatars.notice.is_none());
    assert!(
        avatars
            .crop_output
            .send(Answer::CropPicked {
                ticket: current,
                result: Ok(None),
            })
            .is_ok()
    );
    assert!(!avatars.tick(&ui));
    assert!(!avatars.picking && avatars.notice.is_none());
}
