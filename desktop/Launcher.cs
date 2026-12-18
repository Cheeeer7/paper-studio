using System;
using System.IO;
using System.Windows.Forms;
using System.Diagnostics;

internal static class Launcher {
    [STAThread]
    static int Main() {
        string root=AppDomain.CurrentDomain.BaseDirectory;
        string app=Path.Combine(root,@"desktop\bin\PaperStudio.exe");
        try {
            if(!File.Exists(app) || !File.Exists(Path.Combine(root,@".venv\Scripts\python.exe")))
                throw new FileNotFoundException("请保留整个安装目录，先在目录内运行 install.ps1。");
            Process.Start(new ProcessStartInfo(app){WorkingDirectory=root,UseShellExecute=false});
            return 0;
        } catch(Exception error) {
            MessageBox.Show(error.Message,"Paper Studio",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
