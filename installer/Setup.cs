using System;
using System.IO;
using System.Drawing;
using System.IO.Compression;
using System.Diagnostics;
using System.Linq;
using System.Collections.Generic;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;
using System.Runtime.InteropServices;

[assembly:AssemblyTitle("Paper Studio Setup")]
[assembly:AssemblyDescription("Paper Studio • Windows x64")]
[assembly:AssemblyVersion("3.6.1.0")]

class Setup : Form {
    // Verify Authenticode using only the Windows trust cache. No root update,
    // revocation download, shell, elevation or machine-wide install here.
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct TrustFile {
        public uint Size;
        [MarshalAs(UnmanagedType.LPWStr)] public string Name;
        public IntPtr Handle,KnownSubject;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct TrustData {
        public uint Size; public IntPtr Policy,Sip;
        public uint UI,Revocation,Choice; public IntPtr File;
        public uint Action; public IntPtr State,Url;
        public uint Flags,Context; public IntPtr Settings;
    }
    [DllImport("wintrust.dll",ExactSpelling=true)]
    static extern int WinVerifyTrust(IntPtr window,ref Guid action,ref TrustData data);
    static bool TrustedRuntime(string path){
        var info=FileVersionInfo.GetVersionInfo(path);
        if(info.CompanyName!="Microsoft Corporation"||info.FileMajorPart!=14||
           !StudioFiles.Same.Equals(Path.GetFileName(path),info.OriginalFilename))return false;
        var file=new TrustFile{Size=(uint)Marshal.SizeOf(typeof(TrustFile)),Name=path};
        IntPtr ptr=Marshal.AllocHGlobal((int)file.Size);
        try{
            Marshal.StructureToPtr(file,ptr,false);
            var action=new Guid("00AAC56B-CD44-11D0-8CC2-00C04FC295EE");
            var data=new TrustData{Size=(uint)Marshal.SizeOf(typeof(TrustData)),UI=2,Choice=1,File=ptr,Flags=0x1010};
            return WinVerifyTrust(new IntPtr(-1),ref action,ref data)==0;
        }finally{
            Marshal.DestroyStructure(ptr,typeof(TrustFile));Marshal.FreeHGlobal(ptr);
        }
    }
    static Dictionary<string,string> SystemRuntime(){
        var result=new Dictionary<string,string>(StudioFiles.Same);
        foreach(var name in new[]{"vcruntime140.dll","vcruntime140_1.dll","msvcp140.dll","vcomp140.dll"}){
            string file=Path.Combine(Environment.SystemDirectory,name);
            if(!File.Exists(file)||(File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0||!TrustedRuntime(file))
                throw new IOException("请先从微软安装或修复 Visual C++ v14 x64 运行库，再运行本安装程序。\nhttps://aka.ms/vc14/vc_redist.x64.exe\n离线电脑可提前复制微软安装包。未更改系统组件。");
            result[name]=StudioFiles.HashFile(file);
        }
        return result;
    }
    static void AddWheelAliases(string dir,List<string> written,Dictionary<string,string> system){
        foreach(string alias in StudioFiles.Aliases()){
            string name=StudioFiles.AliasOriginal(alias),dest=StudioFiles.Item(dir,alias);
            Directory.CreateDirectory(Path.GetDirectoryName(dest));
            File.Copy(Path.Combine(Environment.SystemDirectory,name),dest,false);written.Add(alias);
            if(StudioFiles.HashFile(dest)!=system[name])throw new IOException("系统运行库发生变更，请重试。");
        }
        File.WriteAllLines(StudioFiles.Item(dir,".installed"),new[]{"local-vc-1",system["msvcp140.dll"],system["vcomp140.dll"]});
    }
    static readonly Color Ink=Color.FromArgb(25,54,55),Green=Color.FromArgb(18,100,90),Muted=Color.FromArgb(79,99,102);
    static bool WebViewReady(){
        string relative=@"SOFTWARE\Microsoft\EdgeUpdate\Clients";
        foreach(RegistryHive hive in new[]{RegistryHive.LocalMachine,RegistryHive.CurrentUser})
          foreach(RegistryView view in new[]{RegistryView.Registry32,RegistryView.Registry64})
            using(var root=RegistryKey.OpenBaseKey(hive,view))
            using(var clients=root.OpenSubKey(relative)){
                if(clients==null)continue;
                foreach(var product in clients.GetSubKeyNames())
                using(var key=clients.OpenSubKey(product)){
                    if(key!=null && ((string)key.GetValue("name","")).IndexOf("WebView2",StringComparison.OrdinalIgnoreCase)>=0 &&
                        (string)key.GetValue("pv","0.0.0.0")!="0.0.0.0")return true;
                }
            }
        return false;
    }
    // Read only the embedded manifest. Do not invoke the old uninstaller or old Python.
    static void CarryUserFiles(string old,string stage,List<string> written){
        string uninstaller=StudioFiles.Item(old,"Uninstall.exe");
        if((File.GetAttributes(uninstaller)&FileAttributes.ReparsePoint)!=0||new FileInfo(uninstaller).Length>32000000)throw new IOException("旧版安装记录无效。");
        var known=new HashSet<string>(StudioFiles.Same);known.Add(uninstaller);
        foreach(var alias in StudioFiles.LocalCopies(old))known.Add(alias.Item2);
        var previous=Assembly.Load(File.ReadAllBytes(uninstaller));
        using(var stream=previous.GetManifestResourceStream("files.list")){
            if(stream==null)throw new IOException("无法识别旧版文件清单，未改动原安装。");
            using(var f=new StreamReader(stream)){
                string row;while((row=f.ReadLine())!=null){
                    if(row.Length<66||row[64]!=' ')throw new InvalidDataException();
                    known.Add(StudioFiles.Item(old,row.Substring(65)));
                }
            }
        }
        foreach(string name in new[]{".installed","PaperStudio.exe","shelf_server.py",@".venv\Scripts\python.exe"})
            if(!known.Contains(StudioFiles.Item(old,name)))throw new IOException("旧版文件清单不完整。");
        var pending=new Stack<string>();pending.Push(old);
        while(pending.Count>0){
            string root=pending.Pop();
            foreach(string item in Directory.EnumerateFileSystemEntries(root)){
                var flags=File.GetAttributes(item);
                if((flags&FileAttributes.ReparsePoint)!=0)throw new IOException("旧安装中存在目录联接或符号链接，升级已取消。");
                if((flags&FileAttributes.Directory)!=0){pending.Push(item);continue;}
                if(known.Contains(item))continue;
                string rel=item.Substring(old.Length+1);
                if((rel.StartsWith(@"__pycache__\")||rel.Contains(@"\__pycache__\"))&&rel.EndsWith(".pyc",StringComparison.OrdinalIgnoreCase))continue;
                string dest=StudioFiles.Item(stage,rel);
                if(File.Exists(dest)||Directory.Exists(dest))throw new IOException("旧版个人文件与新版程序同名，未覆盖："+rel);
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                File.Copy(item,dest,false);written.Add(rel);
                if(StudioFiles.HashFile(item)!=StudioFiles.HashFile(dest))throw new IOException("个人文件复制校验失败。");
            }
        }
    }
    static void Install(string target,bool desktop,bool cli,bool portable,bool upgrade,Action<int,string> progress){
        if(!Environment.Is64BitOperatingSystem)throw new InvalidOperationException("需要 64 位 Windows。");
        var runtimeHashes=SystemRuntime();
        if(!Path.IsPathRooted(target)||target.StartsWith("\\")||target.Length<4||target[1]!=':'||target[2]!='\\'||target.Contains(";"))throw new IOException("请选择本地磁盘上的绝对路径，不含分号。");
        string dir=Path.GetFullPath(target).TrimEnd('\\');
        if(dir.Length<4||dir.Length>104||dir==Path.GetPathRoot(dir))throw new IOException("请选择长度不超过 104 个字符的独立文件夹。");
        StudioFiles.RejectLinks(dir);
        if(upgrade&&!StudioFiles.Installed(dir))throw new IOException("请选择完整的 Paper Studio 原安装目录。");
        if(!upgrade&&(File.Exists(dir)||Directory.Exists(dir)&&Directory.EnumerateFileSystemEntries(dir).Any()))throw new IOException("此文件夹不为空。请指定空文件夹，或明确选择升级原安装。");
        if(upgrade){
            foreach(string name in new[]{@"desktop\bin\PaperStudio.exe",@".venv\Scripts\python.exe"}){
                string asset=StudioFiles.Item(dir,name);StudioFiles.RejectLinks(Path.GetDirectoryName(asset));
                if((File.GetAttributes(asset)&FileAttributes.ReparsePoint)!=0)throw new IOException("安装文件异常。");
                if(name.StartsWith("desktop"))using(File.Open(asset,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}
            }
        }
        var root=Directory.GetParent(dir);
        if(root==null)throw new IOException("不能安装到磁盘根目录。");
        long required=Release.Required+100L*1024*1024;
        if(new DriveInfo(Path.GetPathRoot(dir)).AvailableFreeSpace<required)throw new IOException("可用空间不足。请预留至少 "+(required/1048576+1)+" MB。");
        string stage=Path.Combine(root.FullName,".ps-"+Guid.NewGuid().ToString("N").Substring(0,10));
        bool moved=false,existed=Directory.Exists(dir),registered=false,retained=false;
        string rollback=Path.Combine(root.FullName,".PaperStudio-rollback-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Guid.NewGuid().ToString("N").Substring(0,6));
        object priorVersion=null;
        if(upgrade&&!portable)using(var prior=Registry.CurrentUser.OpenSubKey(StudioFiles.Key(dir))){
            if(prior!=null)priorVersion=prior.GetValue("DisplayVersion");
        }
        var written=new List<string>();
        var dirs=new HashSet<string>(StudioFiles.Same);
        try{
            Directory.CreateDirectory(stage);
            using(var data=Assembly.GetExecutingAssembly().GetManifestResourceStream("studio.zip")){
                progress(2,"检查程序完整性");
                if(data==null||StudioFiles.Hash(data)!=Release.Hash)throw new InvalidDataException("安装文件损坏，请重新下载。");
                data.Seek(0,SeekOrigin.Begin);
                long done=0;int last=-1;
                using(var entries=new ZipArchive(data,ZipArchiveMode.Read)){
                    var buf=new byte[1024*256];
                    foreach(var entry in entries.Entries){
                        var p=StudioFiles.Item(stage,entry.FullName);
                        string parent=Path.GetDirectoryName(p);
                        if(dirs.Add(parent))Directory.CreateDirectory(parent);
                        using(var output=new FileStream(p,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                        using(var input=entry.Open()){
                            written.Add(entry.FullName);int n;
                            while((n=input.Read(buf,0,buf.Length))>0){
                                output.Write(buf,0,n);done+=n;
                                int value=6+(int)(done*86/Release.Required);
                                if(value>last){last=value;progress(value,entry.FullName.StartsWith(".science/")?"展开离线科研环境":entry.FullName.StartsWith(".venv/")?"展开内置运行环境":entry.FullName.Contains("codex")?"展开 Codex 组件":"安装研读工作台");}
                            }
                        }
                    }
                }
                if(done!=Release.Required)throw new InvalidDataException("安装文件数量不匹配。");
            }
            progress(94,"检查本地运行环境");
            AddWheelAliases(stage,written,runtimeHashes);
            string py=Path.Combine(stage,@".venv\Scripts\python.exe");
            if(StudioFiles.Run(py,"-B -X utf8 -c \"import pymupdf, sqlite3, pptx, jinja2, mcp, uvicorn, win32api, pythoncom\"",45)!=0)
                throw new IOException("内置运行环境无法加载，未更改原安装。请检查 Windows 版本与运行库。");
            if(!portable && !WebViewReady()){
                progress(97,"从离线包安装 WebView2");
                string runtime=Path.Combine(stage,@".science\WebView2.exe");
                if(StudioFiles.HashFile(runtime)!="00e9d4b9a1fc262393234092f4aa5ec565479caed2801d2df01634a7429674eb")throw new InvalidDataException("WebView2 校验失败");
                int exit=StudioFiles.Run(runtime,"/silent /install",480);
                if(!WebViewReady())throw new IOException("未能安装 WebView2（"+exit+"）。请检查系统安装权限后重试。");
            }
            if(upgrade){
                progress(98,"检查使用状态与备份资料库");
                CarryUserFiles(dir,stage,written);
                string helper=StudioFiles.Item(stage,@"tools\upgrade_snapshot.py");
                if(!File.Exists(helper)||StudioFiles.Run(py,"-B -X utf8 \""+helper+"\" \""+dir+"\"",180)!=0)
                    throw new IOException("未能备份资料库。请连接资料盘，等待研读结束或暂停后重试。");
                // Reject a live copy rather than killing a worker or losing its current output.
                using(File.Open(StudioFiles.Item(dir,@".venv\Scripts\python.exe"),FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}
                progress(99,"保留旧版并切换程序");Directory.Move(dir,rollback);retained=true;
            }else if(existed)Directory.Delete(dir);
            Directory.Move(stage,dir);moved=true;
            if(upgrade){
                // Validate from the destination, not the staging path (older storage IDs used this directory).
                string current=StudioFiles.Item(dir,@".venv\Scripts\python.exe");
                string check="-B -X utf8 -c \"from paperstudio import __version__,storage,reading_state,webapp;assert __version__=='"+StudioFiles.Version+"' and storage.available()\"";
                if(StudioFiles.Run(current,check,75)!=0)throw new IOException("新版加载或原资料库校验失败，已回滚程序。");
            }
            if(!portable){
                registered=true;
                if(priorVersion!=null){using(var k=Registry.CurrentUser.OpenSubKey(StudioFiles.Key(dir),true))k.SetValue("DisplayVersion",StudioFiles.Version);}
                else StudioFiles.Register(dir,desktop,cli);
            }
            progress(100,"安装完成");
        }catch{
            if(registered)try{
                if(priorVersion!=null){using(var k=Registry.CurrentUser.OpenSubKey(StudioFiles.Key(dir),true))k.SetValue("DisplayVersion",priorVersion);}
                else StudioFiles.Deregister(dir);
            }catch{}
            if(retained){
                if(moved){Directory.Move(dir,stage);moved=false;}
                Directory.Move(rollback,dir);
            }
            string path=moved?dir:stage;
            StudioFiles.RejectLinks(path);
            var empty=new HashSet<string>(StudioFiles.Same);
            foreach(var file in written){
                string absolute=StudioFiles.Item(path,file);
                var folder=Path.GetDirectoryName(absolute);
                if(!empty.Contains(folder))StudioFiles.RejectLinks(folder);
                while(!StudioFiles.Same.Equals(path,folder)&&empty.Add(folder))folder=Path.GetDirectoryName(folder);
                try{File.Delete(absolute);}catch(IOException){}
            }
            foreach(string d in empty.OrderByDescending(d=>d.Length))StudioFiles.RemoveEmpty(d);
            if(!(moved&&existed))StudioFiles.RemoveEmpty(path);
            if(existed&&!Directory.Exists(dir))Directory.CreateDirectory(dir);
            throw;
        }
    }
    [STAThread] static int Main(string[] args){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool quiet=args.Contains("/S",StringComparer.OrdinalIgnoreCase);
        string location=quiet?StudioFiles.Default:StudioFiles.Existing();
        foreach(string a in args)if(a.StartsWith("/DIR=",StringComparison.OrdinalIgnoreCase))location=a.Substring(5);
        if(quiet){
            try{
                Install(location,args.Contains("/DESKTOP"),args.Contains("/ADDPATH"),args.Contains("/PORTABLE"),args.Contains("/UPGRADE",StringComparer.OrdinalIgnoreCase),(x,l)=>{});
                return 0;
            }catch(InvalidDataException){return 3;}catch(UnauthorizedAccessException){return 5;}catch(IOException){return 4;}catch{return 1;}
        }
        Application.Run(new Setup(location));
        return 0;
    }
    TextBox folder=new TextBox();
    CheckBox desk=new CheckBox(),path=new CheckBox();
    Button next=new Button(),cancel=new Button(),pick=new Button();
    Label hint=null,caption=null;
    ProgressBar progress=new ProgressBar();
    Panel options=new Panel();
    bool done=false,running=false,webview;
    Label LabelAt(string text,int x,int y,int w,int h,int size,Color color,bool bold){
        var l=new Label{Location=new Point(x,y),Size=new Size(w,h),Text=text,ForeColor=color,Font=new Font("Microsoft YaHei UI",size,bold?FontStyle.Bold:FontStyle.Regular),TextAlign=ContentAlignment.MiddleLeft};
        Controls.Add(l);return l;
    }
    void ButtonAt(Button b,string title,int x,int y,int w,bool primary){
        b.Text=title;b.SetBounds(x,y,w,36);b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.BackColor=primary?Green:Color.FromArgb(236,241,240);b.ForeColor=primary?Color.White:Ink;
        b.Cursor=Cursors.Hand;Controls.Add(b);
    }
    Setup(string dest){
        Text="安装 Paper Studio";Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);BackColor=Color.White;ForeColor=Ink;
        StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;Font=new Font("Microsoft YaHei UI",10);ClientSize=new Size(610,445);
        AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);
        var logo=new PictureBox{Image=Icon.ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom};logo.SetBounds(32,31,42,42);Controls.Add(logo);
        LabelAt("Paper Studio",88,25,290,52,21,Ink,true);
        LabelAt(StudioFiles.Version+"    /    Windows x64",405,31,180,36,10,Muted,false);
        caption=LabelAt("安装位置",33,99,535,26,10,Ink,true);
        folder.Text=dest;folder.SetBounds(36,138,434,34);folder.Font=new Font("Segoe UI",11);Controls.Add(folder);
        ButtonAt(pick,"浏览…",483,132,92,false);
        pick.Click+=delegate{
            using(var dialog=new FolderBrowserDialog{Description="选择安装目录的上级文件夹",ShowNewFolderButton=true}){
                if(dialog.ShowDialog()==DialogResult.OK)folder.Text=Path.Combine(dialog.SelectedPath,"Paper Studio");
            }
        };
        options.SetBounds(32,178,545,108);Controls.Add(options);
        desk.SetBounds(4,0,506,30);desk.Text="创建桌面快捷方式";desk.Checked=true;
        path.SetBounds(4,34,520,30);path.Text="将 paperstudio-cli 加入当前用户的 PATH";
        options.Controls.Add(desk);options.Controls.Add(path);
        webview=WebViewReady();
        var info=new Label{Text=webview?"WebView2 已就绪":"缺少 WebView2，将从安装包离线安装",ForeColor=Muted};
        info.SetBounds(3,74,520,28);
        options.Controls.Add(info);
        progress.SetBounds(36,154,538,10);progress.Visible=false;Controls.Add(progress);
        hint=LabelAt("仅为当前用户安装 · 约 "+(Release.Required/1048576+1)+" MB\n内含科研环境。使用代码工作区请选择 NTFS 磁盘。",33,285,540,67,10,Muted,false);
        var line=new Panel{BackColor=Color.FromArgb(222,231,230)};line.SetBounds(0,362,610,1);Controls.Add(line);
        ButtonAt(cancel,"取消",345,384,100,false);ButtonAt(next,"安装",457,384,118,true);
        CancelButton=cancel;AcceptButton=next;cancel.Click+=delegate{Close();};
        FormClosing+=delegate(object sender,FormClosingEventArgs e){if(running)e.Cancel=true;};
        EventHandler update=delegate{
            bool upgrade=StudioFiles.Installed(folder.Text.Trim());next.Text=upgrade?"升级":"安装";
            if(upgrade)hint.Text="将保留旧版程序和资料库快照。请先关闭工作台，暂停或完成研读任务。";
            else hint.Text="仅为当前用户安装 · 约 "+(Release.Required/1048576+1)+" MB\n内含科研环境。使用代码工作区请选择 NTFS 磁盘。";
        };
        folder.TextChanged+=update;update(null,EventArgs.Empty);
        next.Click+=OnInstall;
    }
    async void OnInstall(object sender,EventArgs args){
        if(done){
            if(webview)Process.Start(new ProcessStartInfo(Path.Combine(folder.Text,"PaperStudio.exe")){WorkingDirectory=folder.Text});
            else MessageBox.Show("请从安装目录的 .science 文件夹运行 WebView2.exe。","Paper Studio");
            Close();return;
        }
        string target=folder.Text.Trim();bool desktop=desk.Checked,cli=path.Checked,upgrade=StudioFiles.Installed(target);
        if(upgrade&&MessageBox.Show(this,"将升级此目录的 Paper Studio，并保留旧版和数据库快照：\n"+target,"升级 Paper Studio",MessageBoxButtons.OKCancel,MessageBoxIcon.Information)!=DialogResult.OK)return;
        try{
            if(Path.IsPathRooted(target)&&new DriveInfo(Path.GetPathRoot(target)).DriveFormat!="NTFS"&&
                MessageBox.Show("此磁盘不能隔离运行 Python 代码。仍可阅读和编辑文稿。继续安装到这里吗？","建议选择 NTFS 磁盘",MessageBoxButtons.YesNo,MessageBoxIcon.Information,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        }catch(IOException){}catch(ArgumentException){}
        running=true;next.Enabled=cancel.Enabled=folder.Visible=pick.Visible=options.Visible=false;progress.Visible=true;
        var feedback=new Progress<Tuple<int,string>>(v=>{caption.Text=v.Item2+"   "+v.Item1+"%";progress.Value=Math.Min(100,v.Item1);});
        IProgress<Tuple<int,string>> sink=feedback;
        try{
            await Task.Run(()=>Install(target,desktop,cli,false,upgrade,(x,text)=>sink.Report(Tuple.Create(x,text))));
            webview=WebViewReady();done=true;folder.Text=target;next.Text=webview?"打开工作台":"获取运行时";cancel.Text="完成";
            hint.Text="已安装至 "+target+"\n"+(webview?"从开始菜单打开 Paper Studio。":"首次使用前，请安装 Microsoft Edge WebView2 Runtime。");
        }catch(Exception ex){
            MessageBox.Show(this,ex.Message,"未能安装",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            folder.Visible=pick.Visible=options.Visible=true;progress.Visible=false;caption.Text="安装位置";
        }finally{running=false;next.Enabled=cancel.Enabled=true;}
    }
}
