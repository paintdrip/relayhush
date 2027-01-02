# Обновление Linux/VDS-сервера Relayhush после выпуска

Условная инструкция оператору, не разрешение на выпуск или развёртывание. Основание: 8bae82bc79ce554d7222f5f1e0f613373ba2f5a3, UX уже включён в main, workspace ещё 0.2.0. В этом дереве нет Linux-пакета, systemd unit или установщика VDS; исторический release workflow перечисляет source ZIP и Windows text-preview, а не Linux tar/deb. Проверьте перечень assets фактического будущего стабильного релиза и утверждённые tag/SHA. Если отдельного проверенного Linux server asset нет, собирайте только server из точного исходника релиза. Windows MSI/EXE не обновляет VDS. Никогда не ставьте diagnostic branch/draft.

## 1. Инвентаризация только чтением

Репозиторий не предписывает /opt, /var/lib, имя unit или пользователя. На существующем VDS получите фактические данные; пример для systemd:

```bash
systemctl list-units --type=service --state=running
read -r -p 'Фактический unit Relayhush: ' RH_UNIT
systemctl show "$RH_UNIT" -p MainPID -p User -p Group -p WorkingDirectory \
    -p FragmentPath -p DropInPaths -p EnvironmentFiles -p ExecMainStartTimestamp
systemctl is-active "$RH_UNIT"
PID=$(systemctl show "$RH_UNIT" -p MainPID --value)
sudo readlink -e "/proc/$PID/exe"
sudo readlink -e "/proc/$PID/cwd"
```

Проверьте фактический ELF, launcher/ExecStart (в приватном редакторе), UID/GID и права на файл/родителя, абсолютный путь RELAYHUSH_DB. Относительный путь разрешается от cwd; если не задан, relayhush.sqlite в cwd. [Исходник main.rs](../crates/server/src/main.rs) читает переменные окружения, **не** CLI --livekit-*. Если прежний внешний launcher принимает флаги, сохраните его проверенное отображение в окружение; не передавайте неподдерживаемые параметры напрямую. Не выгружать /proc/.../environ, systemctl show -p Environment, systemctl cat, nginx -T в чат/CI: секреты. Только локально уточните нужные значения/пути.

- Проверить реальные units LiveKit/coturn/proxy: systemctl is-active и show -p MainPID -p ActiveState -p SubState. Если используется nginx, sudo nginx -t без reload; sudo ss -ltnup только в приватном терминале. Сохранить private topology: Relayhush по умолчанию 127.0.0.1:8080, LiveKit signaling обычно 127.0.0.1:7880, private admin/direct signaling без внешнего доступа. TLS/WSS proxy ведёт /rtc, /rtc/v1, /rtc/validate, /rtc/v1/validate в Relayhush с Upgrade/Bearer. Наружу только разрешённый ICE/media и authenticated TURN. Никогда не открывать direct /rtc, Twirp/WHIP или admin.
- Сохранить точно RELAYHUSH_BIND, RELAYHUSH_DB, RELAYHUSH_LIVEKIT_URL, RELAYHUSH_LIVEKIT_UPSTREAM, RELAYHUSH_LIVEKIT_KEY, RELAYHUSH_LIVEKIT_SECRET, RELAYHUSH_TURN_URL, RELAYHUSH_TURN_SHARED_SECRET. Все четыре LiveKit и оба TURN обязательны при включении. Не заменять dedicated key, realm, URL или secret. Не передавать эти данные членам группы или выводить bearer/query strings, invites, ответы с данными, сырые журналы в общий канал.
- Сохранить текущие ограничения регистрации и proxy/firewall policy. POST /api/register в [server API](../crates/server/src/lib.rs) сам по себе допускает создание аккаунта; invite не заменяет ограничение регистрации. GET /health проверяет только HTTP-процесс, не SFU/TURN/аутентификацию. Проверить локальный bind и существующий TLS origin без токена.
- Если контейнер, root service, нестандартный launcher, ещё прямая LiveKit-топология либо не определена БД, остановиться и адаптировать установку с оператором. Для старой прямой схемы сначала согласованная отдельная миграция и ротация dedicated LiveKit ключа после завершения старых комнат (см. [deploy guide](README.md)), не менять инфраструктуру заодно.

## 2. Сборка заранее

В отдельном чистом каталоге на Linux той же архитектуры и совместимом glibc обычным непривилегированным пользователем сборки, не root и не повышая права runtime account. Нужны официальный Rust 1.101.0, C compiler/linker, git, Python3; bundled SQLite собирается Cargo. GPUI desktop, MSVC, Windows SDK и WebRTC stock SDK здесь не требуются. Если VDS мал, соберите на отдельно доверенном Linux build host.

```bash
read -r -p 'Выпущенный tag (например v0.2.1): ' TAG
read -r -p 'Утверждённый полный SHA release commit: ' EXPECTED_COMMIT
git clone --no-checkout https://github.com/paintdrip/relayhush.git relayhush-release
cd relayhush-release || exit 1
git fetch origin "refs/tags/$TAG:refs/tags/$TAG" || exit 1
test "$(git rev-parse "refs/tags/$TAG^{commit}")" = "$EXPECTED_COMMIT" || exit 1
git checkout --detach "$EXPECTED_COMMIT" || exit 1
test -z "$(git status --porcelain)" || exit 1
rustc -Vv
cargo -V
# Сверить точную версию toolchain с CI/конфигурацией выпуска (здесь 1.101.0).
export CARGO_TARGET_DIR="$(mktemp -d)"
export CARGO_BUILD_BUILD_DIR="$(mktemp -d)"
cargo build --locked --release -p relayhush-server --bin relayhush-server \
    --no-default-features --features sfu-gateway || exit 1
file "$CARGO_TARGET_DIR/release/relayhush-server"
sha256sum "$CARGO_TARGET_DIR/release/relayhush-server"
```

Запишите release tag/SHA, host/target, toolchain и SHA ELF. SFU feature обязателен для gateway; никакой сборки всего workspace. Ошибка, неверная архитектура, mismatch или непроверенный исходник = стоп. Передать файл через доверенный канал владельца, проверить SHA на VDS. Это не Windows native rights review.

## 3. Снимок SQLite и репетиция

[Startup](../crates/server/src/lib.rs) использует WAL, foreign keys, busy_timeout=5000. Новые таблицы/индексы создаются автоматически; [pin migration](../crates/server/src/chat_meta.rs) транзакционно добавляет room index, [PNG](../crates/server/src/chat_image.rs) хранятся в SQLite. Старые ID, membership, reactions и token hashes сохраняются; но каждый restart очищает calls/routes/signals и помечает сохранённые SFU admissions revoked. Gateway пробует подтверждённое удаление старых identities. Presence in-memory, после restart может быть неизвестен. Поэтому два процесса со старым/новым ELF над одной SQLite не rolling upgrade: второй startup разрушает leases первого.

Проверьте место для обоих ELF и нескольких копий DB с PNG/WAL. Закрытый каталог backup (0700), файлы 0600, отдельное шифрованное хранение по политике владельца. Даже хеши, сообщения, изображения, invites и signaling metadata чувствительны. Не копировать только live .sqlite, не удалять WAL/SHM, не запускать VACUUM/checkpoint ради backup. Использовать Online Backup API (Python3 stdlib) из доверенного локального shell с необходимым правом чтения DB/WAL; каталог назначения закрыт. Введите реальные абсолютные пути, новый уникальный backup:

```bash
umask 077
read -r -p 'Absolute existing DB path: ' DB
read -r -p 'Absolute NEW backup path in private directory: ' SNAP
# GNU timeout: outer wall-clock limit, including SQLite integrity checks.
if ! timeout --kill-after=5s 120s python3 - "$DB" "$SNAP" <<'PY'
import os, sqlite3, sys, tempfile, time
from contextlib import closing
from pathlib import Path

def verify_backup(src, dst):
    if not (src.is_absolute() and dst.is_absolute() and src.is_file()):
        raise ValueError('paths must be absolute; source must exist')
    if src.resolve() == dst.resolve():
        raise ValueError('source and destination overlap')
    if not dst.parent.is_dir() or dst.parent.stat().st_mode & 0o077:
        raise ValueError('destination directory must be private')
    if dst.exists() or dst.is_symlink():
        raise FileExistsError('destination already exists')
    fd, filename = tempfile.mkstemp(prefix='.INVALID-backup-', dir=dst.parent)
    stage = Path(filename)
    os.close(fd)
    deadline = time.monotonic() + 110
    def progress(_status, _remaining, _total):
        if time.monotonic() >= deadline:
            raise TimeoutError('backup exceeded its budget')
    with closing(sqlite3.connect(src.resolve().as_uri() + '?mode=ro', uri=True, timeout=5)) as live:
        with closing(sqlite3.connect(stage, timeout=5)) as saved:
            live.backup(saved, pages=128, progress=progress, sleep=.05)
            if saved.execute('PRAGMA journal_mode=DELETE').fetchone() != ('delete',):
                raise ValueError('snapshot not standalone')
    with closing(sqlite3.connect(stage.resolve().as_uri() + '?mode=ro', uri=True)) as saved:
        saved.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
        if saved.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('integrity check failed')
        if saved.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('foreign key check failed')
    if time.monotonic() >= deadline:
        raise TimeoutError('verification exceeded its budget')
    # Same private directory: publish verified snapshot without clobbering.
    os.link(stage, dst)
    stage.unlink()

try:
    verify_backup(*map(Path, sys.argv[1:]))
except (Exception, KeyboardInterrupt):
    print('backup failed or cancelled; do not use', file=sys.stderr)
    sys.exit(1)
print('backup integrity + foreign keys: OK')
PY
then
    echo 'Backup not confirmed; stop, no checksum or cutover.' >&2
    exit 1
fi
sha256sum "$SNAP" || exit 1
```

Ошибка/прерывание = не считать backup подтверждённым, не проводить cutover. Удалять только отдельный явно помеченный временный .INVALID-backup-* по согласованию, не исходную БД; при ошибке после публикации конечного файла всё равно не считать его подтверждённым. 110 секунд внутренний бюджет, 120 секунд GNU timeout + 5 секунд принудительного завершения; при timeout подобрать отдельное согласованное окно для большой БД. Непрерывные writers могут продлить backup; первую копию делать заранее, **финальную** после остановки записи. Зафиксировать timestamp/SHA лишь успешного результата, защитить от модификации. Запускать в отдельной shell-сессии/скрипте; exit прерывает весь шаг.

Репетиция только в отдельной среде без public proxy, production LiveKit/TURN или секретов. Synthetic old DB/аккаунты; если необходимо исследовать конкретный production schema snapshot, только отдельная рабочая копия с согласием владельца и приватной изоляцией. Не указывать production DB в тестах. Сверить SHA snapshot до/после; новый server на отдельном loopback port с RELAYHUSH_DB на рабочую копию, без production environment; проверить старые сообщения, друзей, membership, смену ника, pin/unpin/PNG, запрет outsider, новый restart, целостность. Затем старый ELF на отдельной восстановленной предмиграционной копии. Для окончательного tag повторить cargo test --locked -p relayhush-server --features sfu-gateway. [Исторический реальный двухбинарный loopback и rollback e5bf731](../docs/2027-01-02-UX-ACCEPTANCE-RU.md#совместимость-двух-реальных-control-server-бинарников-и-восстановление-копии) включал старые данные и новые функции, но не финальный VDS/tag.

## 4. Согласованное окно обслуживания

Никакого обещания «без разрыва разговора» при restart одного процесса. Отложите до завершения DM/group calls и screen shares, предупредите группу, приостановите новые звонки и записи через существующий maintenance/access механизм. Согласуйте, кто проверяет отсутствие активных/new join и риск отката; не выдумывайте admin endpoint. Если это невозможно, не начинайте. Нет необходимости перезапускать LiveKit, coturn, nginx, VDS или ротировать ключи.

Дополнительная подсказка о дренировании (не доказательство отсутствия медиа): при уже закрытых новых joins локальный оператор может считать только агрегаты из известной SQLite, read-only. Схема актуального исходника: calls.expires — Unix seconds (active, если expires > now), sfu_admissions.revoked=0 — неотозванные, =1 — pending подтверждение удаления. Никаких identity, user ID, leases, токенов, перечня комнат или журналов. Ошибка, отсутствующая таблица или неизвестный результат = отложить.

```bash
# DB — подтверждённый абсолютный путь к существующей SQLite из шага 1.
timeout --kill-after=2s 10s python3 - "$DB" <<'PY'
import sqlite3, sys, time
from pathlib import Path
p = Path(sys.argv[1])
try:
    if not p.is_absolute() or not p.is_file():
        raise ValueError('invalid db path')
    with sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True, timeout=2) as c:
        c.execute('BEGIN')
        now = int(time.time())
        active, = c.execute('SELECT COUNT(*) FROM calls WHERE expires > ?', (now,)).fetchone()
        admitted, = c.execute('SELECT COUNT(*) FROM sfu_admissions WHERE revoked=0').fetchone()
        pending, = c.execute('SELECT COUNT(*) FROM sfu_admissions WHERE revoked=1').fetchone()
    print(f'active local leases={active}; SFU admitted={admitted}; pending removal={pending}')
    if active or admitted or pending:
        sys.exit(1)
except Exception:
    print('state could not be verified; postpone', file=sys.stderr)
    sys.exit(1)
PY
```

Даже три нуля и зелёный SFU/admin health не доказывают отсутствие реального медиатрафика (истёкшие leases, задержка revocation, незавершённый P2P/TURN transport, другой процесс/маршрут). Получить независимое подтверждение завершения звонков и демонстраций у фактических участников; при имеющейся авторизованной операторской метрике сверить агрегаты LiveKit rooms/participants и TURN sessions без идентификаторов или новых раскрывающих запросов. Если remote peer не подтвердил либо данные неоднозначны, отложить. Не считать health заменой теста privacy/revocation.


1. Сохранить текущий точный ELF (SHA), owner/mode, private unit/launcher конфигурацию, DB path и ограничивающую proxy policy. Подготовить новый ELF отдельным файлом на том же filesystem с требуемыми owner/mode. Никаких root cargo builds, chmod 777 или расширения runtime разрешений. Не трогать symlink, пока не выяснен layout.
2. Остановить только подтверждённый Relayhush unit (sudo systemctl stop "$RH_UNIT"). Проверить inactive, PID завершён, нет других SQLite writers, listener освобождён. Не убивать другие процессы и не начинать новый сервер, если старый ещё жив. Снять финальный backup шагом 3 с **новым** путём.
3. С владельцем установки заменить только фактический executable атомарным rename из подготовленного same-filesystem файла либо переключить уже существующий versioned-file symlink атомарным rename. Исходный ELF отдельно. Не менять unit, UID/GID, cwd, environment, DB path, proxy/TLS/LiveKit/TURN. Конкретную операцию адаптировать к реальному layout, не копировать случайный путь.
4. sudo systemctl start "$RH_UNIT"; systemctl is-active, MainPID и exe identity. Перепроверить SHA фактически загруженного файла (/proc/$PID/exe). Проверить loopback curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8080/health с реальным портом, затем /health существующего доверенного TLS origin. Просмотреть необходимые журналы локально без публикации. Ошибки DB/revocation/proxy, публичная доступность, потеря данных или startup failure = удержать maintenance.
5. Не снимать ограничения регистрации. По согласованию авторизованный тестовый аккаунт в отдельной комнате: старое чтение, допустимый pin/image и отрицательный membership test. Отдельно TLS/WSS и два согласных участника для DM relay-only, group LiveKit и точного удаления одного identity без отключения оставшихся. Не открывать production admin signaling для проверки; не читать приватное содержимое других участников. Отдельная [физическая WAN](../docs/WINDOWS-WAN-ACCEPTANCE-RU.md). После успеха разрешить обычную работу в прежних рамках.

## 5. Откат: старый ELF + предмиграционная БД как пара

Если проверка не прошла, удержать закрытым вход/записи, согласоваться с оператором и **остановить новый процесс**, убедиться в отсутствии writers. Сначала сохранить отдельный целостный backup post-upgrade DB (шаг 3), новый ELF и metadata. Записать интервал после cutover; возврат предмиграционного snapshot сознательно теряет новые записи за этот интервал. Не перетирать их и не обещать обратную миграцию.

Восстановление: проверить SHA/целостность предмиграционного backup, подготовить **копию** на том же filesystem с правами фактического service. Переместить закрытую текущую DB и её sidecars -wal/-shm (если есть) вместе в отдельный закрытый quarantine каталог. Не смешивать sidecars двух состояний. Установить восстановленную копию на исходное DB имя атомарным rename, права должны позволять SQLite создавать sidecars только service UID. Вернуть сохранённый старый ELF (SHA/mode/owner) тем же механизмом, unit/env/proxy прежние. Начать старый unit. При ошибке остановиться, ничего из копий не удалять. Снова проверить health/private topology/integrity/foreign keys и контрольные старые данные/авторизацию. Не возвращаться на неподдерживаемый stock direct-signaling сервер, обходящий private lease authorization; если прежняя версия не обеспечивает эту топологию, удержать maintenance и решать отдельно с владельцем. Хранить rollback sets закрыто с ограниченной retention; уничтожение данных только по отдельному согласию.

## Дополнение: фактическая pre-release репетиция Linux

До выпуска отдельно проверен exact public product candidate [6ca6c0ee880039ce6dd05b413601ac79380b4017](https://github.com/paintdrip/relayhush/commit/6ca6c0ee880039ce6dd05b413601ac79380b4017), tree b516c99532cb2f0e1f218ffd68271497dc458e50. Не release asset. Linux host x86_64-unknown-linux-gnu, glibc 2.41, Rust 1.101.0 (commit 4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25), Cargo 1.101.0 (6b5fa4792). Чистые отдельные target/build directories, без общих компилированных артефактов. Команда из шага 2 с --offline -j 2, Cargo release [optimized], 2m51s. ELF 11 456 312 B SHA-256 36f3436eaf072a2eb06a3ecc31d3db9559b478f613dfa2dadcc3b71cdc4ba291, x86-64 PIE, динамические libgcc_s/libm/libc/loader. Максимальная требуемая symbol version GLIBC_2.38 (readelf --version-info); это **не** универсальный Linux бинарник. На более старом glibc обязательно пересобрать в совместимой среде, не обновлять libc на VDS по этому поводу.

Старый build2 независимо заново собран из [0c50f5da0ffff5f65174d32a9fc7f5f063bcb784](https://github.com/paintdrip/relayhush/commit/0c50f5da0ffff5f65174d32a9fc7f5f063bcb784), tree 1ecbe06fb8d4cc392b46576cd25b09f47150e605, тем же Rust/Cargo, отдельно cargo build --locked --offline -p relayhush-server --bin relayhush-server --no-default-features --features sfu-gateway -j 1, dev CARGO_PROFILE_DEV_DEBUG=0, 2m07s. ELF 22 132 824 B SHA-256 6e3c7f75b14a0129ab690aedb4fefbd352591af0cfc738a5c1944690d988b312. Это реальные два процесса на приватном loopback, последовательно с разными бинарниками и синтетическими аккаунтами/БД; не физические устройства или production VDS.

| Проверка | Фактический результат |
| --- | --- |
| Старый HTTP + backup | 3 synthetic users, 2 room members, 1 friendship, 1 message; authorized access, outsider 403. Old pin/image 404, legacy friend response without online. Предмиграционный SQLite snapshot integrity/FK clean. |
| Запуск нового | Durable users/spaces/members/friendships/messages полностью совпали, включая все сохранённые значения. Синтетические stale calls, call_routes, signals очищены, сохранённый sfu_admissions row revoked=1. Не доказательство удалённого SFU eviction. |
| Новые API | Invalid auth 401; outsider room/image/pins 403; member pin/unpin 403; owner pin/unpin success; друг online с opt-in, старый клиент без нового поля; rename сохраняется; PNG upload, original+thumbnail 200 image/png no-store. |
| Restart | Pin/PNG сохраняются, owner unpin работает, 2 сообщения, integrity/FK clean. |
| Rollback пары | Отдельная восстановленная предмиграционная SQLite + старый ELF: исходные durable rows/auth/message, старые routes по-прежнему без pin; нет новых writes, updated DB и SHA неизменного snapshot сохранены. |

Не использовались LiveKit/TURN credentials, public endpoints, реальное медиа, physical WAN или VDS. Ни ELF, ни БД не публиковались. Повторить с окончательным выпущенным tag, реальным совместимым build host и приватной operator topology; обычное локальное доказательство не разрешает Windows native distribution, развёртывание или обещание нулевого перерыва.

Официальные источники: [Cargo build](https://doc.rust-lang.org/cargo/commands/cargo-build.html), [SQLite Online Backup](https://www.sqlite.org/backup.html), [WAL](https://www.sqlite.org/wal.html), [integrity and foreign key checks](https://www.sqlite.org/pragma.html), [Python SQLite backup](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup), [systemd execution](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html), [nginx CLI](https://nginx.org/en/docs/switches.html), [LiveKit self-hosting](https://docs.livekit.io/transport/self-hosting/).
