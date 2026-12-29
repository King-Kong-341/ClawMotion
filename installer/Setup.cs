// ClawMotion Setup: one window, one button. Installs only for the current user account, without administrator rights.
// Built with the compiler that is part of Windows (build_setup.py). Two kinds: with attached parts (--full) everything is included
// and no internet is needed for installing. Without them it downloads everything else straight from the makers:
// uv (GitHub, fixed checksum), Python and packages (uv.lock, fixed checksums), speech recognition (Hugging Face, fixed checksums).
// Switches: /target=FOLDER /quiet /noshortcuts /nostart /remove
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("ClawMotion Setup")]
[assembly: AssemblyProduct("ClawMotion")]
[assembly: AssemblyCompany("The ClawMotion contributors")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

class SetupError : Exception { public SetupError(string t) : base(t) { } }

// A section of a file, for the parts attached at the end
class Section : Stream
{
    readonly FileStream f; readonly long start, size; long pos; public Action<long> OnRead;
    public Section(string p, long start, long size) { f = new FileStream(p, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 16); this.start = start; this.size = size; }
    public override int Read(byte[] b, int o, int n)
    {
        n = (int)Math.Min(n, size - pos); if (n <= 0) return 0;
        if (f.Position != start + pos) f.Position = start + pos;
        n = f.Read(b, o, n); pos += n; if (OnRead != null) OnRead(pos); return n;
    }
    public override long Seek(long o, SeekOrigin s) { return pos = s == SeekOrigin.Begin ? o : s == SeekOrigin.Current ? pos + o : size + o; }
    public override bool CanRead { get { return true; } } public override bool CanSeek { get { return true; } } public override bool CanWrite { get { return false; } }
    public override long Length { get { return size; } } public override long Position { get { return pos; } set { pos = value; } }
    public override void Flush() { } public override void SetLength(long v) { throw new NotSupportedException(); } public override void Write(byte[] b, int o, int n) { throw new NotSupportedException(); }
    protected override void Dispose(bool d) { if (d) f.Dispose(); base.Dispose(d); }
}

// End of the file: 32 bytes SHA-256 of the parts, 8 bytes length of the setup without parts, 8 bytes mark
static class Parts
{
    const string MARK = "CLAWPART"; public static readonly long Head, Size; static readonly string sum; static readonly string Self = Application.ExecutablePath;
    public static bool Present { get { return Size > 0; } }

    static Parts()
    {
        using (var f = File.OpenRead(Self))
        {
            Head = f.Length; if (f.Length < 48) return;
            var b = new byte[48]; f.Position = f.Length - 48; for (int n = 0; n < 48; ) { int k = f.Read(b, n, 48 - n); if (k == 0) return; n += k; }
            if (Encoding.ASCII.GetString(b, 40, 8) != MARK) return;
            Head = BitConverter.ToInt64(b, 32); Size = f.Length - 48 - Head; sum = BitConverter.ToString(b, 0, 32);
        }
    }

    public static Section Open() { return new Section(Self, Head, Size); }

    public static bool Intact(Action<long> progress)
    {
        using (var h = new SHA256Cng()) using (var s = Open()) { s.OnRead = progress; return BitConverter.ToString(h.ComputeHash(s)) == sum; }
    }

    // Only the setup itself, without the large parts: for uninstalling
    public static void HeadTo(string target)
    {
        using (var s = new Section(Self, 0, Head)) using (var z = File.Create(target)) s.CopyTo(z);
    }
}

class Installer
{
    const string UV = "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip";
    const string UV_SHA256 = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f";
    public const string MARKER = "installed-by-setup.txt", REG = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\ClawMotion";
    public string Target = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\ClawMotion");
    public bool Shortcuts = true, Start = true, ClaudeMissing;
    public Action<int, string> Status = delegate { };
    Process running; bool cancelled; readonly object gate = new object();

    string P(string x) { return Path.Combine(Target, x); }
    string Python { get { return P(@"app\.venv\Scripts\python.exe"); } }

    public void Cancel()
    {
        cancelled = true;
        lock (gate) if (running != null && !running.HasExited) RunSilently("taskkill", "/PID " + running.Id + " /T /F");
    }

    static void RunSilently(string program, string arguments)
    {
        using (var p = Process.Start(new ProcessStartInfo(program, arguments) { CreateNoWindow = true, UseShellExecute = false })) p.WaitForExit(20000);
    }

    void Log(string z) { try { File.AppendAllText(P("setup.log"), z + Environment.NewLine, Encoding.UTF8); } catch (IOException) { } }

    void Run(string program, string arguments, Action<string> onLine, string error)
    {
        if (cancelled) throw new OperationCanceledException();
        var i = new ProcessStartInfo(program, arguments) { CreateNoWindow = true, UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, WorkingDirectory = Target, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        foreach (string k in new[] { "VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH", "UV_PROJECT_ENVIRONMENT", "UV_INDEX_URL", "UV_DEFAULT_INDEX", "UV_EXTRA_INDEX_URL", "UV_PYTHON" }) i.EnvironmentVariables.Remove(k);
        i.EnvironmentVariables["PYTHONUTF8"] = "1"; i.EnvironmentVariables["PYTHONUNBUFFERED"] = "1"; i.EnvironmentVariables["UV_NO_CONFIG"] = "1"; i.EnvironmentVariables["UV_HTTP_TIMEOUT"] = "120";
        i.EnvironmentVariables["UV_PYTHON_INSTALL_DIR"] = P(@"tools\python"); i.EnvironmentVariables["UV_CACHE_DIR"] = P(@"tools\cache");
        DataReceivedEventHandler h = (o, e) => { if (e.Data != null) { Log(e.Data); if (onLine != null) lock (gate) onLine(e.Data); } };
        var p = new Process { StartInfo = i }; p.OutputDataReceived += h; p.ErrorDataReceived += h; p.Start(); running = p; p.BeginOutputReadLine(); p.BeginErrorReadLine(); p.WaitForExit();
        if (cancelled) throw new OperationCanceledException();
        if (p.ExitCode != 0) throw new SetupError(error);
    }

    public void Install()
    {
        if (!Environment.Is64BitOperatingSystem) throw new SetupError("ClawMotion needs 64-bit Windows.");
        if (File.Exists(P("ClawMotion.exe"))) throw new SetupError("Another version of ClawMotion is already here. Please remove it first.");
        if (Directory.Exists(Target) && Directory.GetFileSystemEntries(Target).Length > 0 && !File.Exists(P(MARKER))) throw new SetupError("The folder is not empty: " + Target);
        if (new DriveInfo(Path.GetPathRoot(Path.GetFullPath(Target))).AvailableFreeSpace < 3500000000L) throw new SetupError("About 3.5 GB of free space is needed.");
        Status(1, "Copying the program");
        Directory.CreateDirectory(P("tools")); File.WriteAllText(P(MARKER), "ClawMotion 1.0.0"); File.Delete(P("setup.log"));
        if (File.Exists(Python) && File.Exists(P(@"app\stop.py"))) Run(Python, "app\\stop.py", null, "ClawMotion is still running. Please close it first.");
        string fresh = P(@"tools\new"); if (Directory.Exists(fresh)) Directory.Delete(fresh, true);
        using (var z = new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip"))) z.ExtractToDirectory(fresh);
        Directory.CreateDirectory(P("app")); foreach (string f in Directory.GetFiles(fresh)) { string n = @"app\" + Path.GetFileName(f); if (n != @"app\config.toml" || !File.Exists(P(n))) File.Copy(f, P(n), true); }  // the user's own settings stay

        if (Parts.Present) Unpack(); else Download();
        AddRuntime();
        if (!HasClaude()) GetClaude();

        Status(95, "Finishing up");
        string failed = "Setting up did not work.";
        Run(Python, "\"" + Path.Combine(fresh, "create_shortcuts.py") + "\" --profiles \"" + P(@"app\profiles") + "\"", null, failed);
        if (Shortcuts) Run(Python, "app\\create_shortcuts.py --startmenu", null, failed);
        Parts.HeadTo(P("Uninstall.exe")); Directory.Delete(fresh, true);
        try { if (Directory.Exists(P(@"tools\cache"))) Directory.Delete(P(@"tools\cache"), true); } catch (Exception x) { Log(x.Message); }  // only a cache
        if (Shortcuts) using (var k = Registry.CurrentUser.CreateSubKey(REG))
        {
            k.SetValue("DisplayName", "ClawMotion"); k.SetValue("DisplayVersion", "1.0.0"); k.SetValue("Publisher", "The ClawMotion contributors"); k.SetValue("DisplayIcon", P(@"app\app.ico")); k.SetValue("InstallLocation", Target);
            k.SetValue("UninstallString", "\"" + P("Uninstall.exe") + "\" /remove"); k.SetValue("NoModify", 1, RegistryValueKind.DWord); k.SetValue("NoRepair", 1, RegistryValueKind.DWord); k.SetValue("EstimatedSize", 1500000, RegistryValueKind.DWord);
        }
        Status(100, "ClawMotion is ready.");
        if (Start) Process.Start(new ProcessStartInfo(P(@"app\.venv\Scripts\pythonw.exe"), "\"" + P(@"app\main.py") + "\"") { WorkingDirectory = Target, UseShellExecute = false });
    }

    // Everything is included in the setup: check it, unpack it next to the old files, swap only at the end
    void Unpack()
    {
        Status(3, "Checking the file");
        if (!Parts.Intact(n => { if (cancelled) throw new OperationCanceledException(); Status(3 + (int)(12 * n / Parts.Size), null); })) throw new SetupError("The setup file is damaged. Please copy or download it again.");
        Status(15, "Unpacking files");
        string t = P(@"tools\unpacked"); if (Directory.Exists(t)) Directory.Delete(t, true);
        string root = Path.GetFullPath(t) + "\\";
        using (var s = Parts.Open()) using (var z = new ZipArchive(s))
        {
            long total = 0, done = 0; foreach (var e in z.Entries) total += e.Length;
            foreach (var e in z.Entries)
            {
                if (cancelled) throw new OperationCanceledException();
                string p = Path.GetFullPath(Path.Combine(t, e.FullName)); if (!p.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new SetupError("setup");
                Directory.CreateDirectory(Path.GetDirectoryName(p));
                using (var from = e.Open()) using (var to = File.Create(p))
                {
                    var b = new byte[1 << 17]; int n;
                    while ((n = from.Read(b, 0, b.Length)) > 0) { if (cancelled) throw new OperationCanceledException(); to.Write(b, 0, n); done += n; Status(15 + (int)(75 * done / total), null); }
                }
            }
        }
        string py = Path.GetFileName(Directory.GetDirectories(Path.Combine(t, "python"))[0]), sk = Path.Combine(t, @".venv\Scripts"), nt = Path.Combine(t, "python", py, @"Lib\venv\scripts\nt");
        Directory.CreateDirectory(sk); File.Copy(Path.Combine(nt, "python.exe"), Path.Combine(sk, "python.exe"), true); File.Copy(Path.Combine(nt, "pythonw.exe"), Path.Combine(sk, "pythonw.exe"), true);
        File.WriteAllText(Path.Combine(t, @".venv\pyvenv.cfg"), "home = " + P(@"tools\python\" + py) + "\nimplementation = CPython\nversion_info = 3.12\ninclude-system-site-packages = false\n");
        Status(91, null);
        Swap(Path.Combine(t, ".venv"), P(@"app\.venv")); Swap(Path.Combine(t, "python"), P(@"tools\python")); Swap(Path.Combine(t, "models"), P(@"app\models")); Directory.Delete(t, true);
    }

    static void Swap(string fresh, string old)
    {
        for (int i = 0; ; i++)  // the virus scanner sometimes keeps new files open for a moment
            try { if (Directory.Exists(old)) Directory.Delete(old, true); Directory.Move(fresh, old); return; }
            catch (Exception x) { if (i > 19 || !(x is IOException || x is UnauthorizedAccessException)) throw; MakeWritable(old); Thread.Sleep(500); }
    }

    // A fresh Windows lacks two components from Microsoft that speech recognition needs. Qt brings them along.
    void AddRuntime()
    {
        foreach (string o in Directory.GetDirectories(P(@"tools\python"), "cpython-3.12.*"))
            foreach (string d in new[] { "msvcp140.dll", "msvcp140_1.dll" }) { string from = P(@"app\.venv\Lib\site-packages\PySide6\" + d); if (File.Exists(from)) File.Copy(from, Path.Combine(o, d), true); }
    }

    // Claude Code belongs to the user and is not included. The same places as in connection.py.
    public static bool HasClaude()
    {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), pk = Path.Combine(local, @"Microsoft\WinGet\Packages");
        var places = new List<string> { Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @".local\bin\claude.exe"), Path.Combine(local, @"Microsoft\WinGet\Links\claude.exe"), Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), @"npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe") };
        if (Directory.Exists(pk)) foreach (string o in Directory.GetDirectories(pk, "Anthropic.ClaudeCode_*")) places.Add(Path.Combine(o, "claude.exe"));
        foreach (string o in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';')) try { if (Path.IsPathRooted(o)) places.Add(Path.Combine(o, "claude.exe")); } catch (ArgumentException) { }
        return places.Exists(File.Exists);
    }

    // Gets Claude Code from Anthropic through the package manager of Windows. If that does not work, ClawMotion is still installed and says what is missing.
    void GetClaude()
    {
        Status(92, "Installing Claude Code from Anthropic");
        try { Run("winget", "install --id Anthropic.ClaudeCode --exact --source winget --silent --disable-interactivity --accept-source-agreements --accept-package-agreements", null, "winget"); }
        catch (SetupError x) { Log(x.Message); } catch (System.ComponentModel.Win32Exception x) { Log(x.Message); }
        ClaudeMissing = !HasClaude();
    }

    void Download()
    {
        string uv = P(@"tools\uv.exe");
        if (!File.Exists(uv)) GetUv(uv);

        Status(6, "Downloading components");
        var sizes = new Dictionary<string, double>(); double finished = 0;
        Run(uv, "sync --project app --frozen --no-dev --managed-python --no-progress", z =>
        {
            Match m = Regex.Match(z, @"Downloading (\S+) \(([\d.]+)\s*([KMG])iB\)"), d = Regex.Match(z, @"Downloaded (\S+)"); double g;
            if (m.Success) sizes[m.Groups[1].Value] = double.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture) * (m.Groups[3].Value == "G" ? 1024 : m.Groups[3].Value == "K" ? 1 / 1024.0 : 1);
            else if (d.Success && sizes.TryGetValue(d.Groups[1].Value, out g)) { finished += g; double total = 0; foreach (double x in sizes.Values) total += x; Status(6 + (int)(44 * finished / Math.Max(total, 300)), null); }
        }, "The components could not be downloaded. Please check your internet connection and try again.");

        Status(50, "Downloading speech recognition");
        Run(Python, "app\\download_models.py", z => { Match m = Regex.Match(z, @"(\d+) %"); if (m.Success) Status(50 + int.Parse(m.Groups[1].Value) * 44 / 100, null); },
            "Speech recognition could not be downloaded. Please check your internet connection and try again.");
    }

    void GetUv(string uv)
    {
        Status(2, "Downloading components"); ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12; string zip = uv + ".zip";
        try { using (var w = new WebClient()) w.DownloadFile(UV, zip); }
        catch (WebException) { throw new SetupError("No internet or the site does not respond. Please try again."); }
        using (var h = SHA256.Create()) using (var f = File.OpenRead(zip))
            if (BitConverter.ToString(h.ComputeHash(f)).Replace("-", "").ToLowerInvariant() != UV_SHA256) throw new SetupError("The downloaded file is damaged or was changed. Please try again.");
        using (var z = ZipFile.OpenRead(zip)) foreach (var e in z.Entries) if (e.Name == "uv.exe") e.ExtractToFile(uv, true);
        File.Delete(zip);
    }

    public void Remove()
    {
        Target = Path.GetFullPath(Target);
        if (!File.Exists(P(MARKER)) || !File.Exists(P(@"app\main.py"))) throw new SetupError("There is no ClawMotion here that I can remove.");  // never delete somebody else's folder
        Status(20, "Removing ClawMotion");
        if (File.Exists(Python)) Run(Python, "app\\stop.py", null, "ClawMotion is still running. Please close it first.");
        foreach (var o in new[] { Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.Programs })
        {
            string l = Path.Combine(Environment.GetFolderPath(o), "ClawMotion.lnk");
            if (!File.Exists(l)) continue;
            dynamic sh = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell")); string z = sh.CreateShortcut(l).TargetPath;
            if (z.StartsWith(Target + "\\", StringComparison.OrdinalIgnoreCase)) File.Delete(l);  // only our own icon
        }
        Status(50, null);
        for (int i = 0; ; i++)
            try { Directory.Delete(Target, true); break; }
            catch (Exception x) { if (i > 9 || !(x is IOException || x is UnauthorizedAccessException)) throw new SetupError("Some files are still open: " + x.Message); MakeWritable(Target); Thread.Sleep(500); }
        using (var k = Registry.CurrentUser.OpenSubKey(REG)) if (k != null && string.Equals(k.GetValue("InstallLocation") as string, Target, StringComparison.OrdinalIgnoreCase)) Registry.CurrentUser.DeleteSubKey(REG, false);
        Status(100, "ClawMotion has been removed.");
    }

    static void MakeWritable(string o) { try { foreach (string f in Directory.GetFiles(o, "*", SearchOption.AllDirectories)) if ((File.GetAttributes(f) & FileAttributes.ReadOnly) != 0) File.SetAttributes(f, FileAttributes.Normal); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
}

class ProgressStrip : Control
{
    int current; public int Current { get { return current; } set { if (value > current || value == 0) { current = Math.Min(100, value); Invalidate(); } } }
    public ProgressStrip() { DoubleBuffered = true; AccessibleRole = AccessibleRole.ProgressBar; }
    protected override void OnPaint(PaintEventArgs e) { e.Graphics.Clear(Color.FromArgb(58, 56, 52)); using (var b = new SolidBrush(SetupWindow.BLUE)) e.Graphics.FillRectangle(b, 0, 0, Width * current / 100, Height); }
}

class SetupWindow : Form
{
    public static readonly Color BLUE = Color.FromArgb(61, 155, 255);
    readonly Installer e; readonly bool remove; readonly Label title = new Label(), text = new Label(); readonly ProgressStrip strip = new ProgressStrip(); readonly Button button = new Button(); bool working, finished; public int Result = 1;

    public SetupWindow(Installer e, bool remove, bool quiet)
    {
        this.e = e; this.remove = remove; Text = remove ? "Remove ClawMotion" : "ClawMotion Setup"; AutoScaleDimensions = new SizeF(96, 96); AutoScaleMode = AutoScaleMode.Dpi; ClientSize = new Size(460, 262); FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(38, 38, 36); ForeColor = Color.FromArgb(240, 238, 230); Font = new Font("Segoe UI", 10f); var ico = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.ico"); Icon = new Icon(ico); ico.Position = 0;
        var picture = new PictureBox { Image = LargestImage(ico), SizeMode = PictureBoxSizeMode.Zoom, Bounds = new Rectangle(28, 26, 60, 60) };
        title.SetBounds(104, 30, 330, 40); title.Font = new Font("Segoe UI Semibold", 18f); title.Text = "ClawMotion";
        text.SetBounds(28, 102, 404, 70);
        text.Text = remove ? "Removes ClawMotion with its settings and history."
            : Parts.Present ? "Everything is included. ClawMotion uses the Claude Code on this PC." : "Downloads about 1.5 GB once. ClawMotion uses the Claude Code on this PC.";
        if (!remove && !Installer.HasClaude()) text.Text = "ClawMotion needs Claude Code from Anthropic. It is not on this PC and will be downloaded too (about 330 MB). By clicking Install you accept Anthropic's terms.";
        strip.SetBounds(28, 182, 404, 6); strip.Visible = false;
        button.SetBounds(282, 206, 150, 36); button.FlatStyle = FlatStyle.Flat; button.FlatAppearance.BorderSize = 0; button.BackColor = BLUE; button.ForeColor = Color.FromArgb(16, 24, 34); button.Font = new Font("Segoe UI Semibold", 10f); button.Text = remove ? "Remove" : "Install"; button.Click += (o, a) => { if (finished) Close(); else Go(); };
        Controls.AddRange(new Control[] { picture, title, text, strip, button }); AcceptButton = button;
        e.Status = (w, t) => { try { BeginInvoke((Action)(() => { strip.Current = w; if (t != null) text.Text = t; })); } catch (InvalidOperationException) { } };
        FormClosing += OnClosingAsk; if (quiet) Shown += (o, a) => Go();
        closeWhenDone = quiet;
    }

    readonly bool closeWhenDone;

    static Image LargestImage(Stream s)
    {   // the largest picture in the icon is a PNG that Icon.ToBitmap does not read correctly
        var d = new byte[s.Length]; s.Read(d, 0, d.Length); int best = 0, start = 0, size = 0;
        for (int i = 0; i < BitConverter.ToUInt16(d, 4); i++) { int o = 6 + 16 * i, g = d[o] == 0 ? 256 : d[o], n = BitConverter.ToInt32(d, o + 12); if (g > best && d[n] == 0x89) { best = g; start = n; size = BitConverter.ToInt32(d, o + 8); } }
        return best == 0 ? SystemIcons.Application.ToBitmap() : Image.FromStream(new MemoryStream(d, start, size));
    }

    void Go()
    {
        working = true; button.Visible = false; strip.Current = 0; strip.Visible = true;
        new Thread(() =>
        {
            string f = null;
            try { if (remove) e.Remove(); else e.Install(); }
            catch (OperationCanceledException) { f = "Cancelled."; }
            catch (Exception x) { f = x is SetupError ? x.Message : "That did not work: " + x.Message; }
            BeginInvoke((Action)(() =>
            {
                working = false; finished = f == null; Result = finished ? 0 : 1; button.Visible = true; button.Text = finished ? "Close" : "Try again";
                if (f != null) text.Text = f; else if (!remove && e.ClaudeMissing) text.Text = "ClawMotion is installed. Claude Code is still missing: the guide opens in your browser. Install it, then open ClawMotion."; else if (!remove) text.Text = "ClawMotion is installed and starting now. If you are not signed in to Claude Code yet, your browser opens.";
                if (closeWhenDone) Close();
            }));
        }) { IsBackground = true }.Start();
    }

    void OnClosingAsk(object o, FormClosingEventArgs a)
    {
        if (!working) return;
        if (remove || MessageBox.Show(this, "Cancel the installation?", "ClawMotion", MessageBoxButtons.YesNo) != DialogResult.Yes) { a.Cancel = working; return; }
        e.Cancel();
    }
}

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        var e = new Installer(); bool quiet = false, remove = false, copy = false;
        foreach (string a in args)
        {
            if (a.StartsWith("/target=")) e.Target = Path.GetFullPath(a.Substring(8).Trim('"')).TrimEnd('\\'); else if (a == "/quiet") quiet = true; else if (a == "/noshortcuts") e.Shortcuts = false; else if (a == "/nostart") e.Start = false; else if (a == "/remove") remove = true; else if (a == "/copy") copy = true;
        }
        if (remove && !copy)
        {   // work from a copy, otherwise our own folder could not be deleted
            string z = Path.Combine(Path.GetTempPath(), "ClawMotion-Uninstall.exe"); Parts.HeadTo(z);
            Process.Start(new ProcessStartInfo(z, "/remove /copy \"/target=" + Path.GetDirectoryName(Application.ExecutablePath) + "\"" + (quiet ? " /quiet" : "") + (e.Shortcuts ? "" : " /noshortcuts")) { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() }); return 0;
        }
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false); var f = new SetupWindow(e, remove, quiet); Application.Run(f); return f.Result;
    }
}
