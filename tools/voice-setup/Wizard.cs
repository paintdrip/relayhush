// MIT, first-party Relayhush Windows setup; compiled on the user's own machine.
// No application, media SDK, privileged installer or verifier is embedded here.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

internal sealed class VoiceWizard : Form
{
    readonly string root, helper, pwsh, desktop, server, guide;
    readonly Button check = new Button(), build = new Button(), verify = new Button(),
                    launch = new Button(), folder = new Button(), stop = new Button();
    readonly CheckBox consent = new CheckBox();
    readonly Label state = new Label(), elapsed = new Label();
    readonly TextBox log = new TextBox();
    readonly ProgressBar busy = new ProgressBar();
    readonly Timer timer = new Timer();
    readonly Stopwatch clock = new Stopwatch();
    readonly Queue<string> lines = new Queue<string>();
    readonly object sync = new object();
    Process proc;
    string phase = "";
    bool prerequisites, verified, halt, dirty, openAfterVerify;

    static T Id<T>(T c, string id, string label) where T : Control {
        c.Name = id; c.Text = label; c.AccessibleName = label; return c;
    }
    static Label Description(string text) {
        return new Label { Text=text, AutoSize=true, MaximumSize=new Size(780,0),
            ForeColor=Color.FromArgb(48,58,66), Margin=new Padding(3,3,3,8) };
    }
    static Button ActionButton(Button button,string id,string label) {
        Id(button,id,label); button.AutoSize=true; button.AutoSizeMode=AutoSizeMode.GrowAndShrink;
        button.Padding=new Padding(8,3,8,3); button.Margin=new Padding(3,3,8,3); return button;
    }
    static FlowLayoutPanel Row() {
        return new FlowLayoutPanel {AutoSize=true, Dock=DockStyle.Fill, WrapContents=true, Margin=new Padding(0)};
    }
    static string Quote(string value) {
        if(value.IndexOfAny(new char[]{'"','\r','\n'})>=0) throw new InvalidDataException("Недопустимый путь.");
        return "\"" + value + "\"";
    }
    static void OpenOfficial(string url) {
        // Only the three fixed https documentation constants at the call sites below.
        Process.Start(new ProcessStartInfo(url) { UseShellExecute=true });
    }
    void Link(FlowLayoutPanel row,string title,Action action) {
        LinkLabel l=Id(new LinkLabel(),"",title); l.AutoSize=true; l.Margin=new Padding(3,4,16,5);
        l.LinkClicked += delegate { try { action(); } catch(Exception e) { ShowError(e.Message); } }; row.Controls.Add(l);
    }
    void Mark(string message, string caption=null) { state.Text=message; state.AccessibleName=message; if(caption!=null) Text=caption; }
    void ShowError(string s) { Mark("Ошибка: " + s,"Ошибка | Relayhush"); Append(s); }
    void Append(string s) {
        if(String.IsNullOrWhiteSpace(s)) return;
        s=Regex.Replace(s,@"\x1B\[[0-9;]*[a-zA-Z]","").Trim();
        if(s.Length>500) s=s.Substring(0,500)+"…";
        lock(sync) { if(lines.Count>=90) lines.Dequeue(); lines.Enqueue(s); dirty=true; }
    }
    void FlushLog() {
        string[] buffered;
        lock(sync) { if(!dirty) return; buffered=lines.ToArray(); dirty=false; }
        log.Lines=buffered; log.SelectionStart=log.TextLength; log.ScrollToCaret();
    }
    FileStream heldDesktop, heldServer;
    readonly Button portable = new Button();
    bool packing;
    static string Digest(Stream input) {
        using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(input)).Replace("-","");
    }
    static MemoryStream Notice(string path,string pin) {
        using(var source=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read)) {
            if(source.Length>4*1024*1024 || !String.Equals(Digest(source),pin,StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Проверьте оригинал лицензии: "+Path.GetFileName(path));
            source.Position=0;
            var bytes=new MemoryStream();
            source.CopyTo(bytes);
            return bytes;
        }
    }
    static string ExportPersonalZip(FileStream client,string sourceRoot) {
        string directory=Path.GetDirectoryName(client.Name);
        string output=Path.Combine(directory,"Relayhush-Portable-Local.zip");
        if(File.Exists(output)) output=Path.Combine(directory,"Relayhush-Portable-Local-"+Guid.NewGuid().ToString("N")+".zip");
        string temp=Path.Combine(directory,Path.GetRandomFileName());
        bool owned=false;
        const string guide="Личная сборка Windows x64. Не распространяйте архив или EXE.\r\n"+
            "Распакуйте всю папку в доступное для записи место и запустите Relayhush.exe.\r\n"+
            "Сохраните имена файлов. Настройки и адрес сервера могут остаться в Relayhush.settings.json.\r\n"+
            "Данные входа остаются в хранилище Windows. На другом ПК войдите заново.\r\n\r\n"+
            "Personal build only. Do not redistribute. Extract all files to a writable folder and run Relayhush.exe.\r\n"+
            "Keep file names unchanged. Settings may contain server and participant metadata. Credentials stay in Windows.\r\n";
        using(var license=Notice(Path.Combine(sourceRoot,"LICENSE"),"7c2c390a67b6b18231a8148a0638154bb7d0e74e17dafa284bddd2caad1a5427"))
        using(var sdk=Notice(Path.Combine(sourceRoot,@"target\voice-assisted\WebRTC-LICENSE.md"),"118329b312ed24efd1ae1a7b16c1ce51f7890d30ddc7e7075a04a9cd30c096c2"))
        using(var marker=new MemoryStream(Encoding.ASCII.GetBytes("relayhush-local-portable-v1\n")))
        using(var instructions=new MemoryStream(Encoding.UTF8.GetBytes(guide))) {
            // Never enumerate the build directory or read an existing user profile.
            var files=new Dictionary<string,Stream> {
                {"Relayhush.exe",client}, {"LICENSE",license}, {"WebRTC-LICENSE.md",sdk},
                {"Relayhush.local.txt",marker}, {"README.txt",instructions}
            };
            try {
                using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)) {
                    owned=true;
                    using(var zip=new ZipArchive(stream,ZipArchiveMode.Create,true)) {
                        foreach(var pair in files) {
                            pair.Value.Position=0;
                            using(var dest=zip.CreateEntry(pair.Key,CompressionLevel.Fastest).Open()) pair.Value.CopyTo(dest);
                        }
                    }
                    stream.Position=0;
                    using(var zip=new ZipArchive(stream,ZipArchiveMode.Read,true)) {
                        if(zip.Entries.Count!=files.Count) throw new InvalidDataException("Неверный состав ZIP.");
                        foreach(var pair in files) {
                            var entry=zip.GetEntry(pair.Key);
                            if(entry==null || entry.Length!=pair.Value.Length) throw new InvalidDataException(pair.Key);
                            pair.Value.Position=0;
                            using(var copy=entry.Open()) {
                                if(Digest(copy)!=Digest(pair.Value)) throw new InvalidDataException("Ошибка SHA-256: "+pair.Key);
                            }
                        }
                    }
                }
                File.Move(temp,output);
                owned=false;
                return output;
            } finally { if(owned) File.Delete(temp); }
        }
    }
    async void CreatePortable(object sender,EventArgs e) {
        if(packing || proc!=null || !verified || heldDesktop==null || heldServer==null) return;
        packing=true; ControlsForState();
        Mark("Создаём личный ZIP и проверяем файлы…","Portable ZIP | Relayhush");
        try {
            string path=await Task.Run(()=>ExportPersonalZip(heldDesktop,root));
            Append(path);
            Mark("Готово. Нажмите «Папка сборки» и распакуйте "+Path.GetFileName(path)+". Только для личного использования.","ZIP готов | Relayhush");
        } catch(Exception error) { ShowError(error.Message); }
        finally { packing=false; FlushLog(); ControlsForState(); }
    }
    void ReleaseCandidate() {
        verified=false;
        if(heldServer!=null) { heldServer.Dispose(); heldServer=null; }
        if(heldDesktop!=null) { heldDesktop.Dispose(); heldDesktop=null; }
    }
    void HoldCandidate() {
        try {
            heldDesktop=new FileStream(desktop,FileMode.Open,FileAccess.Read,FileShare.Read);
            heldServer=new FileStream(server,FileMode.Open,FileAccess.Read,FileShare.Read);
        } catch { ReleaseCandidate(); throw; }
    }
    void ControlsForState() {
        bool running=proc!=null||packing; check.Enabled=!running;
        consent.Enabled=!running; build.Enabled=!running&&prerequisites&&consent.Checked;
        verify.Enabled=!running&&File.Exists(desktop)&&File.Exists(server);
        launch.Enabled=folder.Enabled=portable.Enabled=!running&&verified&&File.Exists(desktop);
        stop.Enabled=running&&!halt&&phase=="Build";
        busy.MarqueeAnimationSpeed=running?24:0; busy.Visible=running;
    }
    void StartPhase(string name, bool openWhenReady=false) {
        if(proc!=null||packing) return;
        openAfterVerify=name=="Verify" && openWhenReady;
        ReleaseCandidate();
        if(!File.Exists(pwsh)) { prerequisites=false; ShowError("Установите 64-разрядный PowerShell 7.2+ по ссылке выше, затем повторите проверку."); FlushLog(); ControlsForState(); return; }
        if(!File.Exists(helper)) { ShowError("Распакуйте архив целиком: tools/voice-setup/voice-setup.ps1 отсутствует."); FlushLog(); return; }
        if(name=="Build"&&(!prerequisites||!consent.Checked)) return;
        string args;
        if(name=="Check") { prerequisites=false; verified=false; args="-Action Check"; }
        else if(name=="Build") { verified=false; args="-Action Build -DownloadSdk -AllowNetwork"; }
        else if(name=="Verify") { verified=false; args="-Action Verify"; }
        else throw new InvalidOperationException();
        try {
            if(name=="Verify") HoldCandidate();
            ProcessStartInfo pi=new ProcessStartInfo(pwsh,"-NoLogo -NoProfile -NonInteractive -File "+Quote(helper)+" "+args) {
                UseShellExecute = false, WorkingDirectory=root, CreateNoWindow=true,
                RedirectStandardOutput=true, RedirectStandardError=true, StandardOutputEncoding=Encoding.UTF8, StandardErrorEncoding=Encoding.UTF8 };
            Process p=new Process(); p.StartInfo=pi; p.OutputDataReceived+=delegate(object x,DataReceivedEventArgs v){Append(v.Data);};
            p.ErrorDataReceived+=delegate(object x,DataReceivedEventArgs v){Append(v.Data);};
            if(!p.Start()) { p.Dispose(); throw new InvalidOperationException("Не удалось запустить помощник."); }
            proc=p; phase=name; halt=false; clock.Restart();
            Append("› "+args); p.BeginOutputReadLine(); p.BeginErrorReadLine();
            Mark(name=="Check"?"Проверяю установленные инструменты…":name=="Build"?"Скачиваю зависимости и собираю клиент…":"Проверяю голосовую сборку и локальную авторизацию…", name=="Build"?"Сборка | Relayhush":"Проверка | Relayhush");
            timer.Start(); ControlsForState();
        } catch(Exception e) { ReleaseCandidate(); if(proc==null) {clock.Stop(); timer.Stop();} ShowError(e.Message); FlushLog(); ControlsForState(); }
    }
    void OnTimer(object sender,EventArgs e) {
        if(proc==null) { timer.Stop(); return; }
        elapsed.Text=clock.Elapsed.ToString(@"hh\:mm\:ss"); FlushLog();
        if(!proc.HasExited) return;
        proc.WaitForExit(); int result=proc.ExitCode; proc.Dispose(); proc=null; timer.Stop(); clock.Stop(); FlushLog();
        string finished=phase; phase="";
        if(result!=0) {
            ReleaseCandidate();
            if(finished=="Check") prerequisites=false;
            Mark(finished=="Check" ? "Проверьте Rust, C++ и Windows SDK. Подробности в журнале. После установки откройте мастер заново." :
                 "Ошибка ("+result+"). Подробности в журнале ниже.","Ошибка | Relayhush");
        }
        else if(finished=="Check") { prerequisites=true; Mark("Инструменты готовы. Разрешите загрузку, чтобы начать сборку.","Инструменты готовы | Relayhush"); }
        else if(finished=="Build"&&!halt) { StartPhase("Verify"); return; }
        else if(finished=="Build") { Mark("Сборка закончилась. Следующий шаг отменён; доступна отдельная проверка."); }
        else if(finished=="Verify"&&heldDesktop!=null&&heldServer!=null) { verified=true; Mark("Клиент GPUI проверен. Теперь можно открыть приглашение друга.","Голосовая сборка проверена | Relayhush"); }
        else { ReleaseCandidate(); Mark("Не найден итоговый EXE. Проверьте журнал и путь к исходникам."); }
        ControlsForState();
        if(openAfterVerify && verified) launch.PerformClick();
        openAfterVerify=false;
    }
    VoiceWizard(string directory) {
        root=Path.GetFullPath(directory);
        helper=Path.Combine(root,@"tools\voice-setup\voice-setup.ps1");
        guide=Path.Combine(root,@"tools\voice-setup\FIRST-CALL.md");
        desktop=Path.Combine(root,@"target\voice-assisted\x86_64-pc-windows-msvc\release\relayhush-desktop.exe");
        server=Path.Combine(Path.GetDirectoryName(desktop),"relayhush-server.exe");
        pwsh=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),@"PowerShell\7\pwsh.exe");
        Text="Relayhush | Мастер голосовой связи"; Name="RelayhushVoiceWizard";
        Font=new Font("Segoe UI",10); AutoScaleMode=AutoScaleMode.Dpi; StartPosition=FormStartPosition.CenterScreen;
        Size=new Size(890,750); MinimumSize=new Size(640,500);
        BackColor=Color.FromArgb(244,247,247);
        Panel scroll=new Panel { Dock=DockStyle.Fill, AutoScroll=true };
        Controls.Add(scroll);
        TableLayoutPanel page=new TableLayoutPanel { Dock=DockStyle.Top, AutoSize=true, ColumnCount=1, Padding=new Padding(20,14,20,16) };
        page.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100)); scroll.Controls.Add(page);
        Label title=Description("Голос и демонстрация экрана"); title.Font=new Font(Font.FontFamily,18,FontStyle.Bold); page.Controls.Add(title);
        page.Controls.Add(Description("Relayhush 0.2.0 собирается на этом компьютере один раз. Оставьте папку на месте. Для следующего запуска нажмите «Проверить и открыть»."));
        page.Controls.Add(Description("Для первой сборки нужны PowerShell 7.2+ x64, Rust 1.101.0 MSVC x64 и Build Tools с компонентом «Разработка классических приложений на C++» и Windows SDK. Освободите около 15 ГБ."));
        FlowLayoutPanel links=Row(); page.Controls.Add(links);
        Link(links,"PowerShell 7",delegate{OpenOfficial("https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows");});
        Link(links,"Rustup / Rust",delegate{OpenOfficial("https://rust-lang.org/tools/install/");});
        Link(links,"C++ Build Tools",delegate{OpenOfficial("https://visualstudio.microsoft.com/visual-cpp-build-tools/");});
        Link(links,"Скопировать команду Rust",delegate{Clipboard.SetText("rustup toolchain install 1.101.0-x86_64-pc-windows-msvc"); Mark("Команда rustup скопирована.");});
        FlowLayoutPanel toolrow=Row(); page.Controls.Add(toolrow); toolrow.Controls.Add(ActionButton(check,"CheckTools","1. Проверить инструменты"));
        check.Click+=delegate { StartPhase("Check"); };
        Id(consent,"NetworkConsent","Разрешаю скачать официальный SDK (~114 МБ) и зависимости Cargo для этой сборки"); consent.AutoSize=true; consent.FlatStyle=FlatStyle.System; consent.Checked=false; consent.Margin=new Padding(3,10,3,5);
        consent.CheckedChanged+=delegate{ControlsForState();}; page.Controls.Add(consent);
        FlowLayoutPanel actions=Row(); page.Controls.Add(actions);
        actions.Controls.Add(ActionButton(build,"BuildAndVerify","2. Собрать и проверить"));
        actions.Controls.Add(ActionButton(verify,"VerifyExisting","Проверить и открыть"));
        actions.Controls.Add(ActionButton(stop,"StopAfterStep","Остановиться после сборки"));
        build.Click+=delegate{StartPhase("Build");}; verify.Click+=delegate{StartPhase("Verify",true);};
        stop.Click+=delegate{halt=true; Mark("Текущая сборка завершится; автоматическая проверка отменена."); ControlsForState();};
        Id(state,"Status","Сначала проверьте инструменты. Интернет пока не используется."); state.AccessibleName="Состояние"; state.AutoSize=true; state.MaximumSize=new Size(790,0); state.Margin=new Padding(3,8,3,5); state.Font=new Font(Font,FontStyle.Bold); page.Controls.Add(state);
        FlowLayoutPanel progress=Row(); page.Controls.Add(progress); busy.Style=ProgressBarStyle.Marquee; busy.Width=210; busy.Height=14; busy.MarqueeAnimationSpeed=0; progress.Controls.Add(busy);
        elapsed.AutoSize=true; elapsed.Name="Elapsed"; elapsed.Text=""; progress.Controls.Add(elapsed);
        Id(log,"BuildLog",""); log.AccessibleName="Журнал текущего запуска"; log.ReadOnly=true; log.Multiline=true; log.WordWrap=false; log.Dock=DockStyle.Fill;
        log.Height=125; log.ScrollBars=ScrollBars.Both; log.Font=new Font("Consolas",9); log.BackColor=Color.White; page.Controls.Add(log);
        FlowLayoutPanel last=Row(); page.Controls.Add(last); last.Controls.Add(ActionButton(launch,"LaunchVerified","3. Открыть проверенный клиент")); last.Controls.Add(ActionButton(folder,"OpenOutput","Папка сборки"));
        last.Controls.Add(ActionButton(portable,"CreatePortable","Создать Portable ZIP"));
        portable.Click+=CreatePortable;
        launch.Click+=delegate { try { if(!verified || heldDesktop==null || heldServer==null)return;
            ProcessStartInfo pi=new ProcessStartInfo(desktop) {UseShellExecute = false, WorkingDirectory=Path.GetDirectoryName(desktop)};
            foreach(string name in new string[]{"RELAYHUSH_BIND","RELAYHUSH_DB","RELAYHUSH_LIVEKIT_URL","RELAYHUSH_LIVEKIT_UPSTREAM","RELAYHUSH_LIVEKIT_KEY","RELAYHUSH_LIVEKIT_SECRET","RELAYHUSH_TURN_URL","RELAYHUSH_TURN_SHARED_SECRET"}) pi.EnvironmentVariables.Remove(name);
            using(Process child=Process.Start(pi)) { if(child==null) throw new InvalidOperationException("Не удалось открыть клиент GPUI."); }
        } catch(Exception e){ShowError(e.Message);FlushLog();}};
        folder.Click+=delegate{try { if(verified) Process.Start(new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"explorer.exe"),Quote(Path.GetDirectoryName(desktop))){UseShellExecute = false}); } catch(Exception e){ShowError(e.Message);FlushLog();}};
        page.Controls.Add(Description("Проверка ненадолго запускает локальный сервер без доступа к микрофону и экрану. Для звонков понадобится приглашение на сервер вашей группы."));
        FlowLayoutPanel docs=Row(); page.Controls.Add(docs);
        Link(docs,"Первый звонок: инструкция",delegate{if(File.Exists(guide)) Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"notepad.exe"),Quote(guide)){UseShellExecute = false});});
        timer.Interval=250; timer.Tick+=OnTimer;
        FormClosed+=delegate { ReleaseCandidate(); };
        FormClosing+=delegate(object sender,FormClosingEventArgs e){if(proc!=null||packing){e.Cancel=true;Mark("Сейчас идёт операция. Можно свернуть окно; дождитесь окончания текущего шага.");}};
        ControlsForState();
        if(verify.Enabled) {
            Mark("Сборка найдена. Нажмите «Проверить и открыть». Повторная загрузка не нужна.");
            ActiveControl=verify;
        }
    }
    [STAThread] static int Main(string[] args) {
        if(args.Length!=1||!Directory.Exists(args[0])) return 2;
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        try { using(VoiceWizard w=new VoiceWizard(args[0])) Application.Run(w); return 0; }
        catch(Exception e){MessageBox.Show(e.Message,"Relayhush",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
    }
}
