# Пригласить друга в Relayhush

**Владелец:** в своём пространстве создайте приглашение, нажмите **Скопировать приглашение** и отправьте ссылку другу лично. Ссылка одноразовая, срок действия — 24 часа. Создавайте отдельную для каждого участника. Для другого компьютера нужен доступный адрес вашего частного сервера по HTTPS: ссылка на `127.0.0.1` сработает только на компьютере, где запущен сервер.

**Новый участник:** откройте приложение → **Создать аккаунт** → вставьте ссылку в **Приглашение или сервер**. Проверьте показанный адрес, введите имя и нажмите **Создать аккаунт и войти**. В Windows можно включить **Запомнить вход на этом компьютере**. При следующем запуске нажмите **Продолжить на …** для нужного сервера; токен вручную вводить не нужно. Откроется пространство; микрофон и захват экрана не включатся сами. Для группы перейдите в голосовой канал и нажмите **Групповой звонок**. Для связи администратор должен заранее настроить собственную медиаслужбу. Отдельно работающий текстовый предпросмотр не содержит голосового движка.

**Уже вошли:** в том же сервере выберите **Войти по приглашению**; можно вставить как ссылку, так и старый короткий код. На другом сервере сначала выйдите: существующий токен никогда не используется на сервере из ссылки. Код уже использован или срок истёк? Попросите владельца прислать новую ссылку. Если приглашение открылось в браузере, скопируйте **весь** адрес вместе с `#…`; веб-страница не совершает вход.

**Личный звонок:** добавьте друг друга в друзья, откройте личный чат и нажмите **Личный звонок**. Если владелец заранее настроил ретранслятор, никаких TURN-адресов или паролей вводить не нужно. Если сервер ещё не настроен, попросите владельца включить голосовую связь.

## Implementation and verification

A normal link is `https://your-private-server/invite#<one-use code>`. No credentials or external resources leave the browser landing page. There is no global directory or built-in public hosting. Merely pasting a link makes no network request. Incoming account-recovery tokens require a plain server origin; raw invite codes work only on the already selected origin. Private input/link is not persisted, and registration does not reuse a session bearer. [RFC 3986 §3.5](https://www.rfc-editor.org/rfc/rfc3986#section-3.5), [url::Url](https://docs.rs/url/latest/url/struct.Url.html), [axum routing](https://docs.rs/axum/latest/axum/routing/fn.get.html).

Tests: `cargo test -p relayhush-desktop --test invite_onboarding --test http_e2e --locked` and `cargo test -p relayhush-server --test api --locked`. Actual separate HTTP workers register, create, join once, reject replay and exchange a message; no external server is required.


In GPUI the explicit “Paste invitation” action reads only on click, validates the one-use invite locally and moves focus to the name. Joining still requires a separate action; this does not capture audio or sign the user in automatically. `can_manage` on authenticated create/join/group-list responses enables owner-only controls; it reveals no other owner's account ID and is not an authorization credential.
