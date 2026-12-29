# Как пригласить друзей в Relayhush

Эта инструкция относится к разрабатываемому клиенту **GPUI**. Для опубликованной текстовой версии Windows есть [отдельная инструкция](WINDOWS-TEXT-PREVIEW.md).

**Если вы владелец группы.** Откройте её и нажмите **Пригласить → Скопировать ссылку**. Отправьте ссылку первому другу лично. Для второго нажмите **Пригласить → Скопировать ссылку** ещё раз, не покидая группу. Каждая ссылка действует 24 часа и пускает одного человека. Новое приглашение не отменяет предыдущее. Вставить одну и ту же ссылку в общий чат на десять человек не получится.

**Если вас пригласили.** На первом экране **Войти к своим** нажмите **Вставить приглашение** или вставьте полный адрес в поле **Ссылка-приглашение**. Проверьте строку **Сервер**, введите **Имя в чате** и нажмите **Войти в группу**. Не нужно отдельно создавать аккаунт, вводить ключ или настраивать голосовой сервер. На своём компьютере Windows можно включить **Запомнить вход**: в следующий раз появится **Продолжить на …**. Вход не включает микрофон и не делится экраном.

**Если вы уже вошли.** Для другой группы на этом же сервере нажмите **Войти по приглашению**, вставьте ссылку или короткий код в **Приглашение на этот сервер** и нажмите **Войти**. Если адрес сервера другой, сначала выйдите: ваш текущий ключ входа не передаётся по новому адресу. Использованная или просроченная ссылка не работает. Попросите владельца создать новую. Если ссылка открылась в браузере, скопируйте её целиком, вместе с `#…`; сам браузер вас не регистрирует.

**Чтобы созвониться.** В версии с голосом откройте голосовой канал группы или личный чат друга и нажмите **Войти в звонок**. Затем явно включите микрофон. Настройка частного сервера, LiveKit и TURN нужна [администратору](../deploy/README.md), а не приглашённому другу. Для входа из другой сети владелец должен использовать доступный HTTPS-адрес. Ссылка на `127.0.0.1` ведёт только на тот компьютер, где её открыли.

## Implementation and verification

A normal link is `https://your-private-server/invite#<one-use code>`. No credentials or external resources leave the browser landing page. There is no global directory or built-in public hosting. Merely pasting a link makes no network request. Incoming account-recovery tokens require a plain server origin; raw invite codes work only on the already selected origin. Private input/link is not persisted, and registration does not reuse a session bearer. The copy action writes one explicit string with [GPUI’s clipboard API](https://docs.rs/gpui/latest/gpui/struct.App.html#method.write_to_clipboard); it never visits the link. [RFC 3986 §3.5](https://www.rfc-editor.org/rfc/rfc3986#section-3.5), [url::Url](https://docs.rs/url/latest/url/struct.Url.html), [axum routing](https://docs.rs/axum/latest/axum/routing/fn.get.html).

Tests: `cargo test -p relayhush-desktop --test invite_onboarding --test http_e2e --locked` and `cargo test -p relayhush-server --test api --locked`. Actual separate HTTP workers register, create, join once, reject replay and exchange a message; no external server is required. The Linux job of **GPUI member workbench** also runs the normal client in an owned Xvfb desktop: a new member creates a group, copies two different real links from its header, and the same loopback server must accept both recipients and reject both replays. The [pre-fix native window](https://github.com/paintdrip/relayhush/actions/runs/52624656615/job/162847593234) copied the first, then never offered Invite again. This test never prints or follows a clipboard URL.


In GPUI the explicit “Paste invitation” action reads only on click, validates the one-use invite locally and moves focus to the name. Joining still requires a separate action; this does not capture audio or sign the user in automatically. `can_manage` on authenticated create/join/group-list responses enables owner-only controls; it reveals no other owner's account ID and is not an authorization credential.
