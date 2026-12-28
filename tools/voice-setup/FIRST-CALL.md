# Первый звонок и демонстрация экрана / First call and screen share

**Экспериментальная сборка из исходников, не общедоступный voice-релиз.** Оба собеседника должны собрать собственный нативный voice-клиент. Нельзя копировать готовый бинарник друг другу или выкладывать его. При физическом тесте не используйте секретные данные; разрешение на захват окна и звука выдаётся явно.

## 1. Перед первым тестом

- На Windows x64 установите сами Rust/MSVC-предпосылки и PowerShell 7.2+. Следуйте [главному руководству](README.md): команда `-Action Check` проверяет инструменты; `-Action Build -DownloadSdk -AllowNetwork` получает официальный, проверенный по SHA SDK и собирает EXE. `-Action Verify` проверяет локальный процесс, доступ по приглашению и подписанные JWT, но не микрофон, ICE или кадры.
- Для теста SFU на одном изолированном Windows-компьютере самостоятельно скачайте [официальный LiveKit Server v1.14.1 Windows AMD64 ZIP](https://github.com/livekit/livekit/releases/download/v1.14.1/livekit_1.14.1_windows_amd64.zip). Опубликованный [SHA-256 архива](https://github.com/livekit/livekit/releases/expanded_assets/v1.14.1): `e97e314cde8907ed0a99aebca43f569f9e1ddb0a04e995c37bd04c4acf202734`.
- Проверьте скачанный ZIP командой `Get-FileHash -LiteralPath 'C:\Downloads\livekit_1.14.1_windows_amd64.zip' -Algorithm SHA256`. Только при точном совпадении распакуйте в новый локальный каталог, например через Проводник. Не передавайте архив/EXE через Relayhush.
- После скачивания и сборки используйте изолированный тестовый хост без доступа из Интернета или чужих устройств. Не разрешайте входящий доступ в Windows Firewall, не открывайте/пробрасывайте порты. Флаг `--bind` относится к сигналингу; RTC TCP/UDP-сокеты имеют отдельную конфигурацию, и одна лишь привязка сигналинга к loopback не доказывает отсутствие внешнего доступа. Следующий сценарий рассчитан только на закрытый локальный тест. Он не подтверждён на физических Windows-устройствах. Ранее Linux-тест с одним loopback-интерфейсом не смог установить ICE; успешный hosted SFU тест использовал изолированную TEST-NET сеть. Если локальный ICE не работает, не отключайте защиту и не расширяйте сетевой доступ вслепую.

## 2. Только один компьютер: два локальных клиента, отдельный SFU

В PowerShell 7 перейдите в каталог с распакованным официальным LiveKit Server. Генерируем отдельные случайные ключ и 256-битный секрет на каждый запуск. Не добавляем их в файлы, аргументы процесса и историю команд.

```powershell
$env:RELAYHUSH_LIVEKIT_KEY = "rh-" + [Guid]::NewGuid().ToString("N")
$env:RELAYHUSH_LIVEKIT_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAYHUSH_LIVEKIT_URL = 'ws://127.0.0.1:7880'
$env:LIVEKIT_CONFIG = @"
port: 7880
bind_addresses:
  - 127.0.0.1
rtc:
  tcp_port: 7881
  udp_port: 7882
  use_external_ip: false
  enable_loopback_candidate: true
  ips:
    includes:
      - 127.0.0.0/8
turn:
  enabled: false
keys:
  $($env:RELAYHUSH_LIVEKIT_KEY): $($env:RELAYHUSH_LIVEKIT_SECRET)
"@
$sfup = $null
try {
    # Имя .exe проверьте после распаковки; не запускайте вместо него неизвестный файл.
    $sfup = Start-Process -FilePath '.\livekit-server.exe' -ArgumentList '--bind','127.0.0.1','--node-ip','127.0.0.1' -NoNewWindow -PassThru
    Remove-Item Env:LIVEKIT_CONFIG
    # Вставьте ПОЛНЫЙ ПУТЬ к уже собранному исходному checkout:
    & 'C:\relayhush\tools\voice-setup\voice-setup.ps1' -Action Run
} finally {
    if ($null -ne $sfup -and !$sfup.HasExited) { Stop-Process -InputObject $sfup }
    Remove-Item Env:LIVEKIT_CONFIG,Env:RELAYHUSH_LIVEKIT_KEY,Env:RELAYHUSH_LIVEKIT_SECRET,Env:RELAYHUSH_LIVEKIT_URL -ErrorAction SilentlyContinue
}
```

Дождитесь сообщения о запуске официального SFU перед запуском Relayhush. Если сервер ещё не стартовал, launcher завершится с диагностикой; запустите заново после исправления. Launcher проверяет подписанный JWT на `/rtc/validate`, затем запускает собственный Relayhush control server на `127.0.0.1:8080` и нативный UI. При закрытии первого UI останавливает свой control server; внешний блок finally останавливает именно свой SFU. Не закрывайте первое окно раньше второго клиента. Если владелец порта уже существует, не завершайте чужой процесс.

В новом чистом терминале (не наследующем переменные SFU) запустите второй локальный EXE:

```powershell
& 'C:\relayhush\target\voice-assisted\x86_64-pc-windows-msvc\release\relayhush-desktop.exe'
```

Оба клиента используют `http://127.0.0.1:8080`. Создайте два разных тестовых имени, создайте приватное пространство от первого, выдайте приглашение, введите код во втором. Используйте один голосовой канал. Выберите **Join voice • SFU / Голос • SFU** в обоих клиентах, а не P2P. Включите микрофон явно; по возможности используйте наушники, избегайте акустической обратной связи на одном устройстве. Проверьте речь в обе стороны, mute/deafen и выход из вызова. Два физических независимых устройства на одном компьютере предпочтительнее; два процесса могут конкурировать за звуковые устройства.

Для видео: Settings → список окон/мониторов → выберите безопасное тестовое окно → локальный preview → отдельно нажмите Share. Во втором клиенте явно выберите входящий удалённый экран. Проверьте обновление кадров, кнопку Stop, закрытие выбранного окна. Превью не отправляется автоматически. Для независимого app-audio отдельно разрешите именно нужный PID/дерево процесса; захват всей системы не подставляется. Сначала используйте программный 480p/720p, не обещайте strict hardware. Закройте второй UI, затем первый.

## 3. Два отдельных компьютера: только вручную подготовленный приватный тестовый сервер

**127.0.0.1 на компьютере друга — это компьютер друга, не ваш.** Не запускайте два независимых control server, если хотите одну общую комнату. Для отдельного компьютера используйте выделенный приватный тестовый сервер H, два клиента A/B. Этот проект не предоставляет публичный хостинг, automatic NAT punch-through или production-ready TLS setup.

- На A и B: собственная сборка desktop с `voice` из одного согласованного исходного ревизионного состояния; запускается **только** свой локальный desktop EXE. На H: один Relayhush control server и один официальный LiveKit server. Control server намеренно слушает только loopback (8080), поэтому оператору H нужен свой проверенный reverse proxy и валидный TLS-сертификат для приватного имени, например `https://relay.example.test` (условный URL, не готовый адрес). DNS/частный VPN доступа к этому H и ACL должны быть настроены отдельно; сервер не открывается в Интернет.
- SFU signalling должен иметь своё достижимое клиентам TLS/WSS имя, например `wss://rtc.example.test` (условное). Control server H запускается с `RELAYHUSH_LIVEKIT_URL` именно этого WSS origin и совпадающими уникальными key/secret; секреты не передаются A/B. Серверный JWT содержит короткоживущие room/member grants. Оператор настраивает отдельно доступные клиентам приватные ICE media IP/UDP/TCP по [официальным портам LiveKit](https://docs.livekit.io/transport/self-hosting/ports-firewall/). HTTPS proxy для сигналинга сам по себе не передаёт RTC-трафик. Не использовать localhost или loopback ICE candidate для клиента с другой машины. Не отключать проверку сертификатов/ACL; недоверенный сертификат или HTTP вместо HTTPS вне loopback будет отклонён.
- A и B вводят одинаковый точный HTTPS origin H в поле Server (без /path, токена или query). Проверяют HTTPS доступность `/health` и создают отдельные учётные записи, используют приглашение в одно приватное пространство, тот же голосовой канал. Сначала проверяют текст; затем SFU-вызов и screen sharing как выше. Для отдельного P2P режима нужен отдельный аутентифицированный TURN с короткоживущими credentials, на обоих клиентах; прямой путь только с взаимным согласием. Не путать TURN relay для P2P и SFU. Если сигналинг проходит, но медиа нет, проверьте ICE: достижимость advertise IP, UDP/TCP, NAT/VPN routing; не выключайте TLS или firewall. При 401/403 SFU проверьте соответствие key/secret, срок JWT и членство. При timeout HTTP проверьте host/порт/proxy/DNS; при ошибке TLS проверьте имя и цепочку сертификата. При захвате проверьте Windows privacy permissions и выбранное окно/процесс.
 
Развёртывание такой схемы напрямую не реализовано мастером и не проверено как реальный WAN. Используйте только свою закрытую тестовую инфраструктуру. Нет утверждения о production security, E2EE, evict active SFU sessions, античите или физическом тесте. Источники: [LiveKit v1.14.1 sample config](https://github.com/livekit/livekit/blob/v1.14.1/config-sample.yaml), [official CLI config env options](https://github.com/livekit/livekit/blob/v1.14.1/cmd/server/main.go), [схема self-host Relayhush](../../deploy/README.md), [проверенный исторический изолированный SFU lab](../../docs/SFU-LOOPBACK-LAB.md).
