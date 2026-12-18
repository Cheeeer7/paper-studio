using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Reflection;
using System.Collections.Generic;
using System.Text;
using Microsoft.Win32;

internal static class StudioFiles {
    public const string Name="Paper Studio";
    public const string Version="3.6.1";
    public static readonly StringComparer Same=StringComparer.OrdinalIgnoreCase;
    public static readonly string Default=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"Programs\Paper Studio");
    public static bool Installed(string dir){
        if(String.IsNullOrEmpty(dir)||!Path.IsPathRooted(dir)||!Directory.Exists(dir))return false;
        return new[]{".installed","PaperStudio.exe","Uninstall.exe",@".venv\Scripts\python.exe",@"desktop\bin\PaperStudio.exe",@"paperstudio\__init__.py","shelf_server.py"}
            .All(x=>File.Exists(Path.Combine(dir,x)));
    }
    public static string Existing(){
        using(var uninstall=Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall")){
            if(uninstall==null)return Default;
            var found=new List<string>();
            foreach(var id in uninstall.GetSubKeyNames().Where(n=>n.StartsWith("PaperStudio-",StringComparison.OrdinalIgnoreCase)))
                using(var key=uninstall.OpenSubKey(id)){
                    string dir=key==null?null:key.GetValue("InstallLocation") as string;
                    if(Installed(dir)&&Same.Equals(Key(dir).Split('\\').Last(),id))found.Add(dir);
                }
            return found.Count==1?found[0]:Default;
        }
    }
    public static string Hash(Stream s){
        using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(s)).Replace("-","").ToLowerInvariant();
    }
    public static string HashFile(string path){using(var s=File.OpenRead(path))return Hash(s);}
    // The setup resource contains names only, never Microsoft redistributables.
    // Only these wheel-specific names require app-local aliases. Python and
    // torch load the ordinary DLL names directly from the OS.
    public static IEnumerable<string> Aliases(){
        using(var reader=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("vc.aliases"))){
            string line;
            while((line=reader.ReadLine())!=null){
                if(!String.IsNullOrWhiteSpace(line))yield return ".science/pkgs/"+line;
            }
        }
    }
    public static string AliasOriginal(string alias){
        return Path.GetFileName(alias)=="vcomp140.dll"?"vcomp140.dll":"msvcp140.dll";
    }
    public static IEnumerable<Tuple<string,string>> LocalCopies(string dir){
        string marker=Item(dir,".installed");
        if(!File.Exists(marker)||new FileInfo(marker).Length>256||(File.GetAttributes(marker)&FileAttributes.ReparsePoint)!=0)yield break;
        var lines=File.ReadAllLines(marker);
        if(lines.Length!=3||lines[0]!="local-vc-1")yield break;
        foreach(string name in Aliases()){
            string file=Item(dir,name);
            RejectLinks(Path.GetDirectoryName(file));
            if(!File.Exists(file)||(File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0)continue;
            var expected=lines[AliasOriginal(name)=="msvcp140.dll"?1:2];
            if(expected.Length==64 && HashFile(file)==expected)yield return Tuple.Create(expected,file);
        }
    }
    public static string Key(string root){
        string hash=Hash(new MemoryStream(Encoding.UTF8.GetBytes(root.ToUpperInvariant())));
        return @"Software\Microsoft\Windows\CurrentVersion\Uninstall\PaperStudio-"+hash.Substring(0,16);
    }
    public static string Item(string root,string name){
        if(String.IsNullOrEmpty(name)||Path.IsPathRooted(name)||name.Contains(":")||name.Split('/','\\').Any(x=>x==".."||x=="."||x.Length==0))throw new InvalidDataException("安装文件名无效。");
        string path=Path.GetFullPath(Path.Combine(root,name));
        if(!path.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("文件不在安装目录内。");
        return path;
    }
    public static void RejectLinks(string path){
        for(var d=new DirectoryInfo(path); d!=null; d=d.Parent)
            if(d.Exists && (d.Attributes & FileAttributes.ReparsePoint)!=0)throw new IOException("请选择不含目录联接的本地文件夹。");
    }
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern IntPtr SendMessageTimeout(IntPtr h,uint message,UIntPtr w,string l,uint flags,uint timeout,out UIntPtr result);
    public static bool UpdatePath(string dir,bool add){
        using(var key=Registry.CurrentUser.CreateSubKey("Environment")){
            string old=(string)key.GetValue("Path","",RegistryValueOptions.DoNotExpandEnvironmentNames);
            var items=old.Split(';').ToList();
            var index=items.FindIndex(v=>Same.Equals(v.Trim().Trim('"').TrimEnd('\\'),dir.TrimEnd('\\')));
            if(add==(index>=0))return false;
            if(add)items.Add(dir);else items.RemoveAt(index);
            string updated=String.Join(";",items);
            if(old.Length==0&&add)updated=dir;
            if(updated.Length>32000)throw new IOException("当前用户 PATH 太长。");
            var type=key.GetValue("Path")==null?RegistryValueKind.ExpandString:key.GetValueKind("Path");
            key.SetValue("Path",updated,type);
        }
        UIntPtr result;
        SendMessageTimeout(new IntPtr(0xffff),0x1a,UIntPtr.Zero,"Environment",2,1500,out result);
        return true;
    }
    public static string Link(string dir,Environment.SpecialFolder special,bool remove){
        string exe=Path.Combine(dir,"PaperStudio.exe"),folder=Environment.GetFolderPath(special);
        string path=Path.Combine(folder,Name+".lnk");
        if(!Directory.Exists(folder)||remove&&!File.Exists(path))return null;
        dynamic sh=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic l=sh.CreateShortcut(path);
        if(File.Exists(path)){
            if(!Same.Equals((string)l.TargetPath,exe))return null;
            if(remove)File.Delete(path);
        }else if(!remove){
            l.TargetPath=exe;l.WorkingDirectory=dir;l.IconLocation=exe+",0";l.Description=Name;l.Save();
        }
        return path;
    }
    public static void Deregister(string dir){
        using(var k=Registry.CurrentUser.OpenSubKey(Key(dir))){
            if(k==null||!Same.Equals((string)k.GetValue("InstallLocation"),dir))return;
            if((int)k.GetValue("CliPathAdded",0)==1)UpdatePath(dir,false);
            if((int)k.GetValue("StartLink",0)==1)Link(dir,Environment.SpecialFolder.Programs,true);
            if((int)k.GetValue("DesktopLink",0)==1)Link(dir,Environment.SpecialFolder.DesktopDirectory,true);
        }
        Registry.CurrentUser.DeleteSubKey(Key(dir),false);
    }
    public static void Register(string dir,bool desktop,bool cli){
        using(var k=Registry.CurrentUser.CreateSubKey(Key(dir))){
            string u="\""+Path.Combine(dir,"Uninstall.exe")+"\"";
            k.SetValue("InstallLocation",dir);k.SetValue("DisplayName",Name);
            k.SetValue("DisplayVersion",Version);k.SetValue("DisplayIcon",Path.Combine(dir,"PaperStudio.exe"));
            k.SetValue("UninstallString",u);k.SetValue("QuietUninstallString",u+" /S");
            k.SetValue("NoModify",1);k.SetValue("NoRepair",1);
            if(Link(dir,Environment.SpecialFolder.Programs,false)!=null)k.SetValue("StartLink",1);
            if(desktop && Link(dir,Environment.SpecialFolder.DesktopDirectory,false)!=null)k.SetValue("DesktopLink",1);
            if(cli&&UpdatePath(dir,true))k.SetValue("CliPathAdded",1);
        }
    }
    public static void RemoveEmpty(string path){
        try{if(Directory.Exists(path)&&!Directory.EnumerateFileSystemEntries(path).Any())Directory.Delete(path);}
        catch(IOException){}catch(UnauthorizedAccessException){}
    }
    public static int Run(string exe,string args,int seconds){
        var info=new ProcessStartInfo(exe,args){WorkingDirectory=Path.GetDirectoryName(exe),UseShellExecute=false,CreateNoWindow=true};
        using(var p=Process.Start(info)){
            if(!p.WaitForExit(seconds*1000)){try{p.Kill();}catch{}return -1;}
            return p.ExitCode;
        }
    }
}
