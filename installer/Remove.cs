using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Reflection;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Threading;

static class Remove {
    [STAThread] static int Main(string[] args){
        Application.EnableVisualStyles();
        bool quiet=args.Contains("/S",StringComparer.OrdinalIgnoreCase);
        try{
            if(args.Length==3 && args[0]=="--cleanup"){
                // This small temporary copy can safely remove the original uninstaller.
                string root=Path.GetFullPath(args[1]).TrimEnd('\\');
                StudioFiles.RejectLinks(root);
                int id=Int32.Parse(args[2]);
                try{using(var prev=Process.GetProcessById(id))prev.WaitForExit(10000);}catch(ArgumentException){}
                string self=Assembly.GetExecutingAssembly().Location,path=StudioFiles.Item(root,"Uninstall.exe");
                if(File.Exists(path)&&StudioFiles.HashFile(self)==StudioFiles.HashFile(path)){
                    File.Delete(path);StudioFiles.RemoveEmpty(root);
                }
                return 0;
            }
            string dir=Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            StudioFiles.RejectLinks(dir);
            if(!File.Exists(Path.Combine(dir,".installed")))throw new IOException("找不到此安装的标记。请从安装目录启动卸载程序。");
            if(!quiet && MessageBox.Show("仅卸载此目录下的 Paper Studio 程序：\n"+dir+"\n\n论文、笔记和个人设置将保留。请先退出桌面程序并停止当前任务。","卸载 Paper Studio",MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.OK)return 2;
            var entries=new List<Tuple<string,string>>();
            var folders=new HashSet<string>(StudioFiles.Same);
            foreach(var alias in StudioFiles.LocalCopies(dir)){
                entries.Add(alias);
                folders.Add(Path.GetDirectoryName(alias.Item2));
            }
            using(var f=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("files.list"))){
                string line;
                while((line=f.ReadLine())!=null){
                    if(line.Length<66||line[64]!=' ')throw new InvalidDataException();
                    string path=StudioFiles.Item(dir,line.Substring(65));
                    if(!File.Exists(path))continue;
                    string folder=Path.GetDirectoryName(path);
                    if(!folders.Contains(folder))StudioFiles.RejectLinks(folder);
                    if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)continue;
                    while(!StudioFiles.Same.Equals(folder,dir)&&folders.Add(folder))folder=Path.GetDirectoryName(folder);
                    entries.Add(Tuple.Create(line.Substring(0,64),path));
                }
            }
            string app=Path.Combine(dir,@"desktop\bin\PaperStudio.exe");
            if(File.Exists(app))using(File.Open(app,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}
            string py=Path.Combine(dir,@".venv\Scripts\python.exe"),server=Path.Combine(dir,"shelf_server.py");
            if(File.Exists(py)&&File.Exists(server)&&entries.Any(v=>v.Item2==py&&v.Item1==StudioFiles.HashFile(py))
              &&entries.Any(v=>v.Item2==server&&v.Item1==StudioFiles.HashFile(server))){
                // This command only requests shutdown when the listener belongs to this directory.
                StudioFiles.Run(py,"-B -X utf8 \""+server+"\" stop",12);
            }
            var known=new List<string>();
            foreach(var item in entries){
                string path=item.Item2;
                if(item.Item1!=StudioFiles.HashFile(path))continue;
                using(File.Open(path,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}
                known.Add(path);
            }
            foreach(string p in known.Where(p=>!p.EndsWith(@"\.installed"))){
                if(p.EndsWith(".py",StringComparison.OrdinalIgnoreCase)){
                    string cache=Path.Combine(Path.GetDirectoryName(p),"__pycache__");
                    string file=Path.Combine(cache,Path.GetFileNameWithoutExtension(p)+".cpython-311.pyc");
                    if(File.Exists(file)){
                        StudioFiles.RejectLinks(cache);
                        using(var h=File.OpenRead(file)){
                            byte[] head=new byte[16];
                            bool generated=h.Read(head,0,16)==16&&head[0]==167&&head[1]==13&&head[2]==13&&head[3]==10&&BitConverter.ToInt32(head,12)==new FileInfo(p).Length;
                            h.Close();if(generated)File.Delete(file);
                        }
                        StudioFiles.RemoveEmpty(cache);
                    }
                }
                File.Delete(p);
            }
            StudioFiles.Deregister(dir);
            foreach(string place in folders.OrderByDescending(f=>f.Length))StudioFiles.RemoveEmpty(place);
            string helper=Path.Combine(Path.GetTempPath(),"PaperStudio-Remove-"+Guid.NewGuid().ToString("N")+".exe");
            File.Copy(Assembly.GetExecutingAssembly().Location,helper,false);
            File.Delete(Path.Combine(dir,".installed"));
            Process.Start(new ProcessStartInfo(helper,"--cleanup \""+dir+"\" "+Process.GetCurrentProcess().Id){CreateNoWindow=true,UseShellExecute=false,WorkingDirectory=Path.GetTempPath()});
            if(!quiet)MessageBox.Show("已卸载程序，保留个人资料和修改过的文件。","Paper Studio");
            return 0;
        }catch(Exception e){
            if(!quiet)MessageBox.Show("请关闭 Paper Studio 和正在使用其文件的程序，再重试。\n"+e.Message,"Paper Studio",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
