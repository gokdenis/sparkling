using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;

static class Launcher {
    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, "runtime", "pythonw.exe");
        string script = Path.Combine(root, "windows.py");
        try {
            if (!File.Exists(script) || !File.Exists(Path.Combine(root,"core","fingerprint.exe")))
                throw new FileNotFoundException();
            var info = new ProcessStartInfo(python, "-I -B -X utf8 \"" + script + "\"");
            info.WorkingDirectory = root;
            info.UseShellExecute = false;
            Process.Start(info);
        } catch (Exception) {
            MessageBox.Show("Sparkling could not start. Run the installer again. Your backup history is stored separately.",
                "Sparkling", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
