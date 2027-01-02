//! Localized interface text only. Never translate user names, messages, credentials or URLs.
use serde::{Deserialize, Serialize};
use std::sync::atomic::{AtomicU8, Ordering};

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[repr(u8)]
pub enum Language {
    English = 0,
    #[default]
    Russian = 1,
}

static LANGUAGE: AtomicU8 = AtomicU8::new(Language::Russian as u8);

pub fn set_language(value: Language) {
    LANGUAGE.store(value as u8, Ordering::Relaxed);
}
pub fn language() -> Language {
    match LANGUAGE.load(Ordering::Relaxed) {
        1 => Language::Russian,
        _ => Language::English,
    }
}
/// Choose interface text at render time so existing notices and controls switch immediately.
pub fn tr<'a>(en: &'a str, ru: &'a str) -> &'a str {
    match language() {
        Language::English => en,
        Language::Russian => ru,
    }
}

/// Shared by the native member UI and the historical desktop preferences.
pub fn reduced_animations_label() -> &'static str {
    tr("Reduce animations", "Уменьшить количество анимаций")
}

/// Format translated literals with the same dynamic values; Rust checks each format string.
#[macro_export]
macro_rules! tr_format {
    ($en:literal, $ru:literal $(, $arg:expr)* $(,)?) => {{
        match $crate::language() {
            $crate::Language::English => format!($en $(, $arg)*),
            $crate::Language::Russian => format!($ru $(, $arg)*),
        }
    }};
}

/// Exact known notices. Unknown details remain verbatim; callers must never pass user content.
fn russian_notice(source: &str) -> Option<String> {
    let translated = match source {
        crate::invite_link::INVALID_LINK => {
            "Неверное приглашение. Вставьте всю ссылку от владельца пространства"
        }
        crate::invite_link::WRONG_SERVER => {
            "Это приглашение на другой сервер. Чтобы сменить сервер, выйдите из текущей сессии"
        }
        crate::invite_link::RECOVERY_LINK => {
            "Для входа в существующий аккаунт введите адрес сервера, а не приглашение"
        }
        crate::invite_link::INVALID_OR_EXPIRED => {
            "Срок приглашения истёк, код уже использован или неверен. Попросите владельца прислать новую ссылку"
        }
        "The private call relay is unavailable. Ask the server owner to check the voice service" => {
            "Личный звонок не подключился. Попросите владельца сервера проверить голосовую связь"
        }
        "Complete all manual relay fields or clear them to use the server's relay" => {
            "Для настройки вручную заполните все поля или очистите их и используйте ретранслятор сервера"
        }
        "Windows could not save this login" => "Windows не удалось сохранить этот вход",
        "Forget the previously saved server before saving another" => {
            "Чтобы сохранить вход на новый сервер, сначала забудьте предыдущий"
        }
        "Login saved on this Windows account" => "Вход сохранён для этого пользователя Windows",
        "No login is saved for this server" => "Сохранённого входа на этот сервер нет",
        "Windows credential storage is unavailable. Use manual sign-in or try again" => {
            "Хранилище учётных данных Windows недоступно. Войдите вручную или повторите попытку"
        }
        crate::invite_link::INVALID_DISPLAY_NAME => "Укажите имя: от 1 до 64 байт UTF-8",
        "No recovery key in clipboard" => "Скопируйте личный ключ входа и повторите попытку",
        "Invalid server URL" => "Некорректный адрес сервера",
        "Use a server origin without credentials, path or query" => {
            "Укажите только адрес сервера, без учётных данных, пути и параметров запроса"
        }
        "HTTPS is required except for loopback development servers" => {
            "Требуется HTTPS, кроме локальных серверов разработки"
        }
        "Request queue is busy; try again" => "Очередь запросов занята. Попробуйте ещё раз",
        "Control worker unavailable; restart the app" => {
            "Обработка запросов недоступна. Перезапустите приложение"
        }
        "Connection failed (check URL, server and TLS)" => {
            "Не удалось подключиться (проверьте адрес, сервер и TLS)"
        }
        "Invalid or oversized response" => "Некорректный или слишком большой ответ сервера",
        "Invalid JSON response" => "Некорректный JSON-ответ сервера",
        "Unexpected response; check server version" => {
            "Неожиданный ответ. Проверьте версию сервера"
        }
        "Wait for the current voice operation" => "Дождитесь окончания текущей голосовой операции",
        "Your sign-in expired. Sign in again." => "Срок входа истёк. Войдите снова.",
        "Disconnected locally" => "Локальное подключение закрыто",
        "Invitation created" => "Приглашение создано",
        "Couldn't copy the invitation. Try Copy invitation again." => {
            "Не удалось скопировать приглашение. Нажмите «Скопировать ссылку» ещё раз."
        }
        "Clipboard result not confirmed. If the link doesn’t paste, choose Copy again." => {
            "Буфер обмена не подтвердил копирование. Если ссылка не вставилась, нажмите «Скопировать снова»."
        }
        "Invitation copied. Create a new one for the next person." => {
            "Ссылка скопирована. Для другого друга создайте новую."
        }
        "Media engine unavailable in this build" => "Медиафункции недоступны в этой сборке",
        "Wait for active network request" => "Дождитесь окончания текущего сетевого запроса",
        "Token copied; keep it private" => "Токен скопирован. Не передавайте его другим",
        "Voice stopped: authorization timeout" => {
            "Голосовая связь остановлена: истекло время ожидания авторизации"
        }
        "Voice stopped: authorization expired or ended" => {
            "Голосовая связь остановлена: авторизация истекла или завершена"
        }
        "Video paused to protect voice / hardware-only constraint" => {
            "Видео приостановлено для защиты голосовой связи или соблюдения требования аппаратного кодирования"
        }
        "Could not apply same-source quality transition" => {
            "Не удалось изменить качество с сохранением того же источника"
        }
        "Unsupported capture geometry" => "Размеры захватываемого изображения не поддерживаются",
        "Voice worker busy" => "Модуль голосовой связи занят",
        "Configure temporary TURN credentials in Settings before joining a peer call" => {
            "Перед прямым звонком укажите временные учётные данные TURN в настройках"
        }
        "Peer worker stopped" => "Модуль прямого звонка остановлен",
        "Peer call failed; verify TURN and network" => {
            "Ошибка прямого звонка. Проверьте TURN и сеть"
        }
        "Room requires SFU: peer call closed. Join SFU explicitly." => {
            "Для комнаты нужен SFU: прямой звонок завершён. Подключитесь к SFU явно."
        }
        "Peer call ended" => "Прямой звонок завершён",
        "Screen capture source enumeration unavailable" => {
            "Список источников захвата экрана недоступен"
        }
        "Capture unavailable or selection expired; choose the source again" => {
            "Захват недоступен или выбор устарел. Выберите источник заново"
        }
        "Platform worker busy; retry" => "Модуль платформы занят. Попробуйте ещё раз",
        "Hardware probe unavailable" => "Проверка аппаратных кодеков недоступна",
        "HUD unavailable" => "Игровой оверлей недоступен",
        "invalid media credentials or insecure endpoint" => {
            "Недействительные учётные данные медиа или небезопасный адрес"
        }
        "another native voice session is active" | "another media session is active" => {
            "Другая медиасессия уже активна"
        }
        "native audio devices unavailable" => {
            "Не удалось запустить звук. Проверьте устройства ввода и вывода Windows."
        }
        "audio device operation failed" => "Не удалось выполнить операцию с аудиоустройством",
        "media connection failed" => {
            "Нет связи с голосовым сервером. Проверьте сеть и повторите вход в канал."
        }
        "media session is not connected" => "Медиасессия не подключена",
        "microphone requires connected, undeafened session" => {
            "Для микрофона нужно активное подключение со включённым звуком"
        }
        "could not publish microphone" => "Не удалось начать передачу звука микрофона",
        "could not close media session" => "Не удалось закрыть медиасессию",
        "screen frame geometry or stride is invalid" => {
            "Некорректный размер или шаг строки кадра экрана"
        }
        "screen source is not active or selected" => "Источник экрана не выбран или неактивен",
        "app audio requires exactly 960 interleaved stereo PCM16 samples" => {
            "Для звука приложения требуется ровно 960 чередующихся стереосэмплов PCM16"
        }
        "app audio source is not active or selected" => {
            "Источник звука приложения не выбран или неактивен"
        }
        "invalid microphone selection" => "Некорректный выбор микрофона",
        "microphone selection unavailable" => "Выбор микрофона недоступен",
        "Could not switch peer output; reopen Voice settings and select it again" => {
            "Не удалось переключить звук. Откройте настройки голоса и выберите наушники или колонки снова."
        }
        "peer call stopped" => "Прямой звонок остановлен",
        "peer command unavailable" => "Команда прямого звонка недоступна",
        "invalid peer credentials" => "Недействительные учётные данные прямого звонка",
        "could not start microphone guard" => "Не удалось запустить защиту микрофона",
        "could not start peer worker" => "Не удалось запустить модуль прямого звонка",
        "invalid server origin" => "Некорректный адрес сервера",
        "HTTPS origin required (HTTP only on loopback)" => {
            "Требуется HTTPS (HTTP допустим только локально)"
        }
        "Unsupported" => "Не поддерживается",
        "NotApproved" => "Доступ не разрешён",
        "InvalidTarget" => "Некорректный источник",
        "InvalidFrame" => "Некорректный кадр",
        "Hardware" => "Аппаратная",
        "Software" => "Программная",
        "None" => "Нет",
        "Unknown" | "unknown" => "Неизвестно",
        _ => {
            if let Some(status) = source
                .strip_prefix("Server rejected request (HTTP ")
                .and_then(|s| s.strip_suffix(')'))
                .filter(|s| s.parse::<u16>().is_ok())
            {
                return Some(format!("Сервер отклонил запрос (HTTP {status})"));
            }
            return None;
        }
    };
    Some(translated.to_owned())
}

pub fn localized_notice(source: &str) -> String {
    if language() == Language::Russian {
        russian_notice(source).unwrap_or_else(|| source.to_owned())
    } else {
        source.to_owned()
    }
}

/// Unknown errors preserve original diagnostic text and identify it as technical information.
pub fn localized_error(source: &str) -> String {
    if let Some(known) = russian_notice(source) {
        return if language() == Language::Russian {
            known
        } else {
            source.to_owned()
        };
    }
    format!(
        "{}: {source}",
        tr("Technical details", "Технические сведения")
    )
}

/// Key legends retain the physical keyboard designation where useful.
pub fn hotkey_label(key: &str) -> &str {
    match key {
        "Pause" => tr(key, "Пауза (Pause)"),
        "Scroll Lock" => tr(key, "Scroll Lock"),
        "Insert" => tr(key, "Вставка (Insert)"),
        "Home" => tr(key, "В начало (Home)"),
        "End" => tr(key, "В конец (End)"),
        "Page Up" => tr(key, "Страница вверх (Page Up)"),
        "Page Down" => tr(key, "Страница вниз (Page Down)"),
        "Mouse X1" => tr(key, "Мышь X1"),
        "Mouse X2" => tr(key, "Мышь X2"),
        "Unknown" => tr(key, "Неизвестно"),
        _ => key,
    }
}

#[cfg(test)]
mod device_errors {
    use super::*;

    #[test]
    fn personal_output_failure_offers_an_action_in_russian() {
        let message = russian_notice(
            "Could not switch peer output; reopen Voice settings and select it again",
        )
        .expect("known peer output error needs a Russian message");
        assert!(message.contains("наушники") && message.contains("снова"));
    }
}
