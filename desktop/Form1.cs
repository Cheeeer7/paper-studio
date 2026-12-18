// Paper Studio adaptation of J7 Surf, Joseph Altieri (MIT, LICENSE-J7.txt).
// The reading panes share a local-only WebView2 profile. External references use another user-data folder.
using System;
using System.Drawing;
using System.IO;
using System.Diagnostics;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Net;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Surf
{
    public partial class SurfUI : Form
    {
        const string Home = "http://127.0.0.1:8765/desk";
        readonly WebView2 webView = new WebView2();
        readonly string root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, @"..\.."));
        bool fullScreen, closing, restarting, sessionLocked, sleeping, foreground;
        [System.Runtime.InteropServices.DllImport("Wtsapi32.dll")]
        static extern bool WTSRegisterSessionNotification(IntPtr handle,int flags);
        [System.Runtime.InteropServices.DllImport("Wtsapi32.dll")]
        static extern bool WTSUnRegisterSessionNotification(IntPtr handle);
        void ReadingFocus(){
            if(!IsHandleCreated || IsDisposed || closing)return;
            NotifyBrowser(new {type="study-focus",active=foreground&&!sessionLocked&&!sleeping&&WindowState!=FormWindowState.Minimized,external=externalOpen && external.ContainsKey(selectedSite) && external[selectedSite].ContainsFocus});
        }
        readonly Dictionary<int,WebView2> external = new Dictionary<int,WebView2>();
        readonly JavaScriptSerializer jsonWeb = new JavaScriptSerializer();
        Task<CoreWebView2Environment> externalEnvironment;
        int selectedSite = -1;
        bool externalOpen;
        RectangleF externalBox;
        double cssWidth;
        static bool ExternalUrl(string value, out Uri uri) {
            if(!Uri.TryCreate(value,UriKind.Absolute,out uri) || uri.Scheme!="https" || uri.UserInfo.Length!=0 || uri.IsLoopback || uri.HostNameType==UriHostNameType.Unknown || value.Length>5000)return false;
            string host=uri.DnsSafeHost.ToLowerInvariant().TrimEnd('.');
            if(host.EndsWith(".localhost") || host.EndsWith(".local") || host.EndsWith(".internal"))return false;
            IPAddress ip;
            if(!IPAddress.TryParse(host,out ip))return host.Contains(".");
            if(ip.IsIPv4MappedToIPv6)ip=ip.MapToIPv4();
            if(IPAddress.IsLoopback(ip))return false;
            byte[] b=ip.GetAddressBytes();
            if(b.Length==16)return !ip.IsIPv6LinkLocal && !ip.IsIPv6Multicast && !ip.IsIPv6SiteLocal && (b[0]&0xfe)!=0xfc && !ip.Equals(IPAddress.IPv6Any);
            return !(b[0]==0 || b[0]==10 || b[0]==127 || b[0]>=224 || b[0]==172 && b[1]>=16 && b[1]<32 || b[0]==192 && b[1]==168 || b[0]==169 && b[1]==254);
        }
        private void NotifyBrowser(object payload){
            if(!closing && !IsDisposed && webView.CoreWebView2!=null && webView.Source!=null && webView.Source.AbsoluteUri==Home)
                webView.CoreWebView2.PostWebMessageAsJson(jsonWeb.Serialize(payload));
        }
        private void SendSite(int id, WebView2 pane){
            if(!external.ContainsKey(id)||pane.IsDisposed||pane.CoreWebView2==null)return;
            var core=pane.CoreWebView2;
            NotifyBrowser(new {type="browser-page",id=id,url=core.Source,title=core.DocumentTitle,back=core.CanGoBack,forward=core.CanGoForward});
        }
        private void PlaceSite(){
            if(closing || IsDisposed)return;
            float sx=cssWidth<1?1:(float)(webView.ClientSize.Width/cssWidth);
            Rectangle r=Rectangle.Round(new RectangleF(webView.Left+externalBox.X*sx,webView.Top+externalBox.Y*sx,externalBox.Width*sx,externalBox.Height*sx));
            r=Rectangle.Intersect(webView.Bounds,r);
            foreach(var pair in external){
                var pane=pair.Value;
                if(pane.IsDisposed)continue;
                bool shown=externalOpen && pair.Key==selectedSite && r.Width>=92 && r.Height>=40 && pane.CoreWebView2!=null;
                if(shown){if(pane.Bounds!=r)pane.Bounds=r;if(!pane.Visible)pane.BringToFront();}
                pane.Visible=shown;
            }
        }
        private async Task<WebView2> NewSite(int id){
            if(id<1||external.Count>=6)throw new InvalidOperationException();
            var pane=new WebView2 {Visible=false,DefaultBackgroundColor=Color.White};
            external[id]=pane;Controls.Add(pane);
            pane.GotFocus+=delegate{ReadingFocus();};pane.LostFocus+=delegate{ReadingFocus();};
            try{
                if(externalEnvironment==null){
                    var profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"PaperStudio","Desktop","References");
#if QA
                    profile=Path.Combine(root,".qa","desktop","qa-references");
#endif
                    externalEnvironment=CoreWebView2Environment.CreateAsync(null,profile);
                }
                var env=await externalEnvironment;
                if(pane.IsDisposed)return null;
                await pane.EnsureCoreWebView2Async(env);
                if(pane.IsDisposed||!external.ContainsKey(id))return null;
                var core=pane.CoreWebView2;var settings=core.Settings;
                settings.AreHostObjectsAllowed=false;settings.IsWebMessageEnabled=false;
                settings.AreDevToolsEnabled=false;settings.AreDefaultContextMenusEnabled=false;
                settings.AreBrowserAcceleratorKeysEnabled=false;settings.AreDefaultScriptDialogsEnabled=false;
                settings.IsGeneralAutofillEnabled=false;settings.IsPasswordAutosaveEnabled=false;settings.IsStatusBarEnabled=false;
                core.PermissionRequested+=(s,e)=>{e.State=CoreWebView2PermissionState.Deny;};
                // Report the fact of interaction only. No key, coordinates, URL or content crosses this bridge.
                await core.AddScriptToExecuteOnDocumentCreatedAsync(@"(()=>{let last=0;for(const k of ['pointerdown','wheel','keydown','touchmove'])addEventListener(k,e=>{if(e.isTrusted&&performance.now()-last>950){last=performance.now();window.__psActive36=Date.now()}},{capture:true,passive:true})})();");
                var heartbeat=new System.Windows.Forms.Timer { Interval=3500 };
                heartbeat.Tick+=async delegate{
                    if(!foreground||sessionLocked||sleeping||!externalOpen||selectedSite!=id||!pane.ContainsFocus||pane.IsDisposed)return;
                    try{if(await core.ExecuteScriptAsync("Date.now()-(Number(window.__psActive36)||0)<3600")=="true" && foreground && pane.ContainsFocus)NotifyBrowser(new {type="study-input"});}catch{}
                };
                pane.Disposed+=delegate{heartbeat.Dispose();};heartbeat.Start();
                core.LaunchingExternalUriScheme+=(s,e)=>{e.Cancel=true;};
                core.NavigationStarting+=(s,e)=>{
                    Uri uri;e.Cancel=!ExternalUrl(e.Uri,out uri);
                    if(e.Cancel)NotifyBrowser(new {type="browser-error",id=id,message="仅支持公开 HTTPS 网页。"});
                };
                core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
                core.WebResourceRequested+=(s,e)=>{
                    Uri u;string raw=e.Request.Uri;
                    if(!raw.StartsWith("data:")&&!raw.StartsWith("blob:")&&!ExternalUrl(raw,out u))
                        e.Response=env.CreateWebResourceResponse(null,403,"Forbidden","Content-Type: text/plain");
                };
                core.NewWindowRequested+=(s,e)=>{e.Handled=true;Uri u;if(e.IsUserInitiated&&ExternalUrl(e.Uri,out u))NotifyBrowser(new {type="browser-open",url=u.AbsoluteUri});};
                core.DownloadStarting+=SaveAs;
                core.SourceChanged+=(s,e)=>SendSite(id,pane);
                core.DocumentTitleChanged+=(s,e)=>SendSite(id,pane);
                core.HistoryChanged+=(s,e)=>SendSite(id,pane);
                core.NavigationCompleted+=(s,e)=>{
                    SendSite(id,pane);
                    if(!e.IsSuccess&&e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled)
                        NotifyBrowser(new {type="browser-error",id=id,message="页面未加载："+e.WebErrorStatus});
                };
                PlaceSite();return pane;
            }catch{external.Remove(id);pane.Dispose();if(externalEnvironment!=null&&externalEnvironment.IsFaulted)externalEnvironment=null;throw;}
        }
        private async void BrowserCommand(string value){
            int id=-1;
            try{
                if(value.Length>12000)return;
                var d=jsonWeb.Deserialize<Dictionary<string,object>>(value);
                string action=(string)d["action"];id=Convert.ToInt32(d["id"]);
                if(action=="hide"){externalOpen=false;PlaceSite();return;}
                if(action=="box"){
                    selectedSite=id;cssWidth=Convert.ToDouble(d["outer"]);
                    externalBox=new RectangleF(Convert.ToSingle(d["x"]),Convert.ToSingle(d["y"]),Convert.ToSingle(d["w"]),Convert.ToSingle(d["h"]));
                    externalOpen=cssWidth>0;PlaceSite();return;
                }
                WebView2 pane;external.TryGetValue(id,out pane);
                if(action=="close"){if(pane!=null){external.Remove(id);Controls.Remove(pane);pane.Dispose();}return;}
                if(action=="navigate"||action=="system"){
                    Uri u;if(!ExternalUrl(d["url"] as string,out u))throw new ArgumentException();
                    if(action=="system"){Process.Start(new ProcessStartInfo(u.AbsoluteUri){UseShellExecute=true});return;}
                    if(pane==null)pane=await NewSite(id);
                    if(pane==null||pane.IsDisposed)return;
                    if(pane.CoreWebView2==null){NotifyBrowser(new {type="browser-error",id=id,message="正在准备网页，稍后请重试。"});return;}
                    pane.CoreWebView2.Navigate(u.AbsoluteUri);return;
                }
                if(pane==null||pane.CoreWebView2==null||id!=selectedSite)return;
                var core=pane.CoreWebView2;
                if(action=="back"&&core.CanGoBack)core.GoBack();
                else if(action=="forward"&&core.CanGoForward)core.GoForward();
                else if(action=="reload")core.Reload();
                else if(action=="find"){
                    string phrase=d["term"] as string;
                    if(String.IsNullOrWhiteSpace(phrase)){core.Find.Stop();return;}
                    if(phrase.Length>220)return;
                    var opt=core.Environment.CreateFindOptions();opt.FindTerm=phrase;
                    opt.ShouldHighlightAllMatches=true;opt.SuppressDefaultFindDialog=true;
                    await core.Find.StartAsync(opt);
                    if(!pane.IsDisposed && id==selectedSite)NotifyBrowser(new {type="browser-match",id=id,count=core.Find.MatchCount});
                }
                else if(action=="find-next")core.Find.FindNext();
                else if(action=="find-prev")core.Find.FindPrevious();
                else if(action=="selection"){
                    string text=await core.ExecuteScriptAsync("String(window.getSelection()).slice(0,6000)");
                    if(!pane.IsDisposed && externalOpen && id==selectedSite)NotifyBrowser(new {type="browser-selection",id=id,text=jsonWeb.Deserialize<string>(text)});
                }
            }catch{NotifyBrowser(new {type="browser-error",id=id,message="无法打开网页，请检查 HTTPS 地址或系统运行时。"});}
        }
        Rectangle original;
        FormWindowState earlier;

        public SurfUI()
        {
            Text = "Paper Studio";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            BackColor = Color.FromArgb(242,245,246);
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.None;
            var area = Screen.FromPoint(Cursor.Position).WorkingArea;
            MinimumSize = new Size(Math.Min(800,area.Width),Math.Min(540,area.Height));
            Size = new Size((int)(area.Width*.935),(int)(area.Height*.925));
            webView.DefaultBackgroundColor = BackColor;
            webView.Dock = DockStyle.Fill;
            Padding = new Padding(4);
            Controls.Add(webView);
            Shown += Form1_Load;
            HandleCreated += delegate{WTSRegisterSessionNotification(Handle,0);};
            HandleDestroyed += delegate{if(IsHandleCreated)WTSUnRegisterSessionNotification(Handle);};
            Activated += delegate{foreground=true;ReadingFocus();};
            Deactivate += delegate{foreground=false;ReadingFocus();};
            webView.GotFocus += delegate{ReadingFocus();};
            Resize += delegate { ReadingFocus(); Padding = new Padding(WindowState==FormWindowState.Normal && !fullScreen?4:0); };
            FormClosing += SavePosition;
            webView.SizeChanged+=delegate{PlaceSite();};
        }
        protected override CreateParams CreateParams {
            get { var cp=base.CreateParams; cp.Style |= 0x000F0000; return cp; }
        }
        protected override void WndProc(ref Message m)
        {
            if(m.Msg==0x2B1){int code=m.WParam.ToInt32();if(code==7||code==8){sessionLocked=code==7;ReadingFocus();}}
            if(m.Msg==0x218){int code=m.WParam.ToInt32();if(code==4||code==7||code==18){sleeping=code==4;ReadingFocus();}}
            if(m.Msg==0x83 && m.WParam!=IntPtr.Zero){m.Result=IntPtr.Zero;return;}
            if(m.Msg==0x84 && !fullScreen && WindowState==FormWindowState.Normal){
                var p=PointToClient(Cursor.Position);
                int x=p.X<6?-1:p.X>=Width-6?1:0, y=p.Y<6?-1:p.Y>=Height-6?1:0;
                if(x!=0 || y!=0){m.Result=(IntPtr)(y<0?13+x:y>0?16+x:x<0?10:11);return;}
            }
            base.WndProc(ref m);
        }
        private bool ShelfHasDesk()
        {
            try {
                var request=WebRequest.CreateHttp("http://127.0.0.1:8765/desk");
                request.Method="GET"; request.Timeout=1500; request.Proxy=null;
                using(var response=(HttpWebResponse)request.GetResponse())
                    return response.StatusCode==HttpStatusCode.OK;
            } catch { return false; }
        }
        private bool ShelfCommand(string python,string arguments,int timeout)
        {
            var info=new ProcessStartInfo(python,arguments){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=root};
            using(var child=Process.Start(info)) {
                if(child==null)return false;
                if(!child.WaitForExit(timeout)){try{child.Kill();}catch{} return false;}
                return child.ExitCode==0;
            }
        }
        private bool StartShelf()
        {
            string python=Path.Combine(root,@".venv\Scripts\python.exe");
            return ShelfCommand(python,"-X utf8 shelf_server.py start --no-browser",25000) && ShelfHasDesk();
        }
        private async void RestartShelf()
        {
            if(restarting)return;
            restarting=true;
            try{
                bool ok=await Task.Run(delegate{
                    string python=Path.Combine(root,@".venv\Scripts\python.exe");
                    return ShelfCommand(python,"-X utf8 shelf_server.py stop",18000)&&StartShelf();
                });
                if(ok && !closing)webView.Reload();
                else if(!closing)MessageBox.Show(this,"未能重新启动。请关闭工作台后重新打开。","Paper Studio");
            }finally{restarting=false;}
        }
        private async void Form1_Load(object sender, EventArgs args)
        {
            try {
                if(!await Task.Run(new Func<bool>(StartShelf))) throw new InvalidOperationException("无法确认本机书架。请检查端口8765，或运行启动书架检查服务。");
                string profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"PaperStudio","Desktop","WebView2");
#if QA
                profile=Path.Combine(root,".qa","desktop","qa-profile");
#endif
                var env = await CoreWebView2Environment.CreateAsync(null,profile);
                await webView.EnsureCoreWebView2Async(env);
                var core=webView.CoreWebView2;
                var prefs=core.Settings;
                prefs.AreDefaultContextMenusEnabled=false;
                prefs.AreDevToolsEnabled=false;
                prefs.AreHostObjectsAllowed=false;
                prefs.AreBrowserAcceleratorKeysEnabled=false;
                prefs.IsNonClientRegionSupportEnabled=true;
                prefs.IsGeneralAutofillEnabled=false;
                prefs.IsPasswordAutosaveEnabled=false;
                prefs.IsStatusBarEnabled=false;
                prefs.IsSwipeNavigationEnabled=false;
                core.NavigationStarting += webView_NavigationStarting;
                core.NavigationCompleted += webView_NavigationCompleted;
                core.NewWindowRequested += OpenLink;
                core.WebMessageReceived += Command;
                core.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs e) {
                    e.State=CoreWebView2PermissionState.Deny;
                };
                core.DownloadStarting += SaveAs;
                HomeButton_Click(this,EventArgs.Empty);
            } catch(Exception e) { Fail(e.Message); }
        }
        private void Fail(string message) {
#if QA
            Record("FAIL "+message);
#else
            MessageBox.Show(this,message+"\n请确认工作台已安装，并检查 Microsoft WebView2 Runtime。","Paper Studio",MessageBoxButtons.OK,MessageBoxIcon.Warning);
#endif
            closing=true; Close();
        }
        private void HomeButton_Click(object sender,EventArgs e){webView.Source=new Uri(Home);}
        private void webView_NavigationStarting(object sender, CoreWebView2NavigationStartingEventArgs e)
        {
            e.Cancel=e.Uri!=Home; if(!e.Cancel){externalOpen=false;PlaceSite();}
        }
        private async void webView_NavigationCompleted(object sender,CoreWebView2NavigationCompletedEventArgs e){
            if(!e.IsSuccess){
                if(e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled) Fail("书架页面暂时不可用。");
                return;
            }
            string title=webView.CoreWebView2.DocumentTitle;
            Text=string.IsNullOrWhiteSpace(title)?"Paper Studio":title;
            // A completed navigation only means the HTML loaded. The borderless
            // window also needs the page's controls and their native message bridge.
            if(webView.Source==null || webView.Source.AbsoluteUri!=Home || closing)return;
            bool ready=false;
            try {
                ready=await webView.ExecuteScriptAsync(
                    "document.documentElement.dataset.studioReady==='1' && "+
                    "!!document.querySelector('.win:not([hidden]) [data-native=close] svg') && "+
                    "['import','preferences','tasks','more'].every(function(id){return typeof document.getElementById(id).onclick==='function'})")=="true";
            } catch(Exception) { ready=false; }
            if(closing||IsDisposed||Disposing)return;
            if(!ready){
                var answer=MessageBox.Show(this,
                    "工作台界面未能加载完整，按钮暂不可用。\n\n请选择“重试”重新加载，或选择“取消”退出。若仍失败，请检查安装文件和 WebView2 Runtime。",
                    "Paper Studio · 界面启动失败",MessageBoxButtons.RetryCancel,MessageBoxIcon.Warning);
                if(answer==DialogResult.Retry)webView.Reload();
                else {closing=true;Close();}
                return;
            }
#if QA
            RunChecks();
#endif
        }
        private void OpenLink(object sender,CoreWebView2NewWindowRequestedEventArgs e){
            e.Handled=true;
            Uri uri;
            if (!Uri.TryCreate(e.Uri,UriKind.Absolute,out uri) || uri.UserInfo.Length!=0) return;
            if(uri.GetLeftPart(UriPartial.Authority)=="http://127.0.0.1:8765"){
                webView.CoreWebView2.PostWebMessageAsString("open:"+uri.PathAndQuery+uri.Fragment);
            } else if (e.IsUserInitiated && ExternalUrl(e.Uri,out uri)) {
                NotifyBrowser(new {type="browser-open",url=uri.AbsoluteUri});
            }
        }
        private void SaveAs(object sender,CoreWebView2DownloadStartingEventArgs e){
            var deferral=e.GetDeferral();
            e.Handled=true;
            BeginInvoke(new Action(delegate{
                try{
                    using(var dialog=new SaveFileDialog()){
                        dialog.FileName=Path.GetFileName(e.ResultFilePath);
                        dialog.Title="导出到本机";
                        if(dialog.ShowDialog(this)==DialogResult.OK)e.ResultFilePath=dialog.FileName;
                        else e.Cancel=true;
                    }
                }catch{e.Cancel=true;}finally{deferral.Complete();}
            }));
        }
        private void Command(object sender,CoreWebView2WebMessageReceivedEventArgs e){
            if(e.Source!=Home)return;
            string message;
            try { message=e.TryGetWebMessageAsString(); } catch {return;}
            if(message!=null && message.StartsWith("browser:",StringComparison.Ordinal)){BrowserCommand(message.Substring(8));return;}
            switch(message){
                case "pick-documents":
                    BeginInvoke(new Action(delegate{
                        using(var picker=new OpenFileDialog()){
                            picker.Title="选择要预览的资料";
                            picker.Multiselect=true;
                            picker.CheckFileExists=true;
                            picker.RestoreDirectory=true;
                            if(picker.ShowDialog(this)==DialogResult.OK && webView.Source.AbsoluteUri==Home) {
                                var json=new System.Web.Script.Serialization.JavaScriptSerializer();
                                webView.CoreWebView2.PostWebMessageAsJson(json.Serialize(new {type="picked-documents",paths=picker.FileNames}));
                            }
                        }
                    }));
                    break;
                case "pick-folder":
                    BeginInvoke(new Action(delegate{
                        using(var picker=new FolderBrowserDialog()){
                            picker.Description="选择空文件夹以复制资料，或选择已有的可信Paper Studio资料库";
                            picker.ShowNewFolderButton=true;
                            if(picker.ShowDialog(this)==DialogResult.OK && webView.Source.AbsoluteUri==Home)
                                webView.CoreWebView2.PostWebMessageAsString("folder:"+picker.SelectedPath);
                        }
                    }));
                    break;
                case "restart-shelf": RestartShelf();break;
                case "min": WindowState=FormWindowState.Minimized;break;
                case "max":
                    if(fullScreen) ExitFullscreenButton_Click(this,EventArgs.Empty);
                    else {
                        MaximizedBounds=Screen.FromControl(this).WorkingArea;
                        WindowState=WindowState==FormWindowState.Maximized ? FormWindowState.Normal:FormWindowState.Maximized;
                    }
                    break;
                case "full":
                    if(fullScreen)ExitFullscreenButton_Click(this,EventArgs.Empty);
                    else FullScreenButton_Click(this,EventArgs.Empty);
                    break;
                case "close": BeginInvoke(new Action(Close));break;
                case "save-failed": MessageBox.Show(this,"阅读位置未能保存，窗口将保持打开。请检查资料盘后再试。","Paper Studio",MessageBoxButtons.OK,MessageBoxIcon.Warning);break;
                case "study-focus": ReadingFocus();break;
                case "ready-to-close": closing=true;BeginInvoke(new Action(Close));break;
                case "back": BackButton_Click(this,EventArgs.Empty);break;
                case "forward": ForwardButton_Click(this,EventArgs.Empty);break;
            }
        }
        private async void SavePosition(object sender,FormClosingEventArgs e){
            if(restarting){e.Cancel=true;return;}
            if(closing||webView.CoreWebView2==null||e.CloseReason==CloseReason.WindowsShutDown)return;
            e.Cancel=true;
            try{
                var result=await webView.ExecuteScriptAsync("typeof window.finishDesk==='function' && window.finishDesk()");
                if(result=="true")return;
            }catch{}
            closing=true; BeginInvoke(new Action(Close));
        }
        private void FullScreenButton_Click(object sender,EventArgs e){
            earlier=WindowState;original=WindowState==FormWindowState.Normal?Bounds:RestoreBounds;
            fullScreen=true;WindowState=FormWindowState.Normal;Padding=Padding.Empty;Bounds=Screen.FromControl(this).Bounds;
        }
        private void ExitFullscreenButton_Click(object sender,EventArgs e){
            fullScreen=false;Bounds=original;WindowState=earlier;Padding=new Padding(earlier==FormWindowState.Normal?4:0);
        }
        // J7 Surf navigation handlers.
        private void BackButton_Click(object sender, EventArgs e)
        {
            if (webView.CanGoBack) {
                webView.GoBack();
            }
        }
        private void ForwardButton_Click(object sender, EventArgs e)
        {
            if (webView.CanGoForward) {
                webView.GoForward();
            }
        }
    }
}
