// Private synthetic test-only WinForms executable, compiled on the hosted runner.
// A fixed form writes its created window handle; the controller independently revalidates it.
using System;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;

internal static class SyntheticPattern {
    [STAThread]
    static int Main(string[] args) {
        if (Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true" || args.Length != 1
            || !Regex.IsMatch(args[0], @"\A[0-9a-f]{32}\z")) return 2;
        string nonce=args[0];
        Application.EnableVisualStyles();
        using (var form=new Form()) using (var right=new Panel()) {
            form.Text="Relayhush WGC fixture "+nonce;
            form.StartPosition=FormStartPosition.Manual;
            form.Location=new Point(8,8);
            form.ClientSize=new Size(360,180);
            form.BackColor=Color.FromArgb(216,49,157);
            right.Dock=DockStyle.Right; right.Width=180; right.BackColor=Color.FromArgb(43,167,90);
            form.Controls.Add(right);
            form.Shown+=delegate {
                string path=Path.Combine(Environment.CurrentDirectory,nonce+".hwnd");
                using(var fs=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                using(var w=new StreamWriter(fs)) {w.Write(form.Handle.ToInt64().ToString(CultureInfo.InvariantCulture));}
            };
            Application.Run(form);
        }
        return 0;
    }
}
