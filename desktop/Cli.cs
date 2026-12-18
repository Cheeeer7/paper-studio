using System;
using System.Diagnostics;
using System.IO;
using System.Text;

// Preserve Unicode, empty arguments and the caller's current directory.
internal static class PaperCommand {
    static string Quote(string value) {
        StringBuilder s = new StringBuilder("\"");
        int n=0;
        foreach(char ch in value) {
            if(ch=='\\'){n++;continue;}
            s.Append('\\',ch=='"'?2*n+1:n);n=0;
            s.Append(ch);
        }
        s.Append('\\',2*n);
        return s.Append('\"').ToString();
    }
    static int Main(string[] args) {
        var root=AppDomain.CurrentDomain.BaseDirectory;
        string python=Path.Combine(root,@".venv\Scripts\python.exe");
        var line=new StringBuilder("-X utf8 ");
        line.Append(Quote(Path.Combine(root,"paper.py")));
        foreach(var arg in args)line.Append(' ').Append(Quote(arg));
        try {
            var cfg=new ProcessStartInfo(python,line.ToString()){UseShellExecute=false};
            cfg.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
            using(var child=Process.Start(cfg)){child.WaitForExit();return child.ExitCode;}
        } catch(Exception e){Console.Error.WriteLine("Paper Studio: "+e.Message);return 2;}
    }
}
