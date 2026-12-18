using System;
using System.IO;
using System.Drawing;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class EmptyWebView : Form {
    readonly WebView2 browser=new WebView2 {Dock=DockStyle.Fill};
    readonly JavaScriptSerializer json=new JavaScriptSerializer();
    readonly List<string> sent=new List<string>();
    readonly string[] args;
    int failed=0;

    EmptyWebView(string[] a) {
        args=a;
        ShowInTaskbar=false;
        StartPosition=FormStartPosition.Manual;
        Location=new Point(-20000,-20000);
        ClientSize=new Size(1800,960);
        Opacity=0; Controls.Add(browser);
        Shown+=Start;
    }
    protected override bool ShowWithoutActivation {get{return true;}}
    [STAThread] static int Main(string[] args) {
        Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        Application.EnableVisualStyles();
        using(var form=new EmptyWebView(args)){Application.Run(form);return form.failed;}
    }
    async Task<bool> Check(string exp,int count) {
        for(int i=0;i<count;i++){
            if(await browser.ExecuteScriptAsync("Boolean("+exp+")")=="true")return true;
            await Task.Delay(80);
        }
        return false;
    }
    new async Task Click(string selector,string expected) {
        string q=json.Serialize(selector);
        var code="(()=>{let b=document.querySelector("+q+");if(!b||b.disabled)return null;let r=b.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;return r.width&&r.height&&b.contains(document.elementFromPoint(x,y))?[x,y]:null})()";
        var xy=json.Deserialize<double[]>(await browser.ExecuteScriptAsync(code));
        if(xy==null)throw new Exception("not clickable: "+selector);
        foreach(string action in new[]{"mouseMoved","mousePressed","mouseReleased"}){
            var data=new{type=action,x=xy[0],y=xy[1],button=action=="mouseMoved"?"none":"left",clickCount=action=="mouseMoved"?0:1};
            await browser.CoreWebView2.CallDevToolsProtocolMethodAsync("Input.dispatchMouseEvent",json.Serialize(data));
        }
        if(expected!=null&&!await Check(expected,45))throw new Exception("no effect: "+selector);
        await Task.Delay(220);
        Console.WriteLine("PASS click "+selector);
    }
    async Task Escape() {
        foreach(string action in new[]{"keyDown","keyUp"})
            await browser.CoreWebView2.CallDevToolsProtocolMethodAsync("Input.dispatchKeyEvent",json.Serialize(new{type=action,key="Escape",code="Escape",windowsVirtualKeyCode=27}));
        await Task.Delay(200);
        if(!await Check("!document.querySelector('dialog[open],#menu:not([hidden])')",15))
            throw new Exception("overlay did not close on Escape");
    }
    async void Start(object sender,EventArgs e){
        try{
            var env=await CoreWebView2Environment.CreateAsync(null,args[1]);
            Console.WriteLine("WebView2: "+env.BrowserVersionString);
            await browser.EnsureCoreWebView2Async(env);
            var core=browser.CoreWebView2;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.Settings.AreDefaultContextMenusEnabled=false;
            core.Settings.AreBrowserAcceleratorKeysEnabled=false;
            core.Settings.IsNonClientRegionSupportEnabled=true;
            core.WebMessageReceived+=(o,m)=>{
                var command=m.TryGetWebMessageAsString();
                if(command.StartsWith("error:"))Console.WriteLine(command);
                else sent.Add(command);
            };
            await core.AddScriptToExecuteOnDocumentCreatedAsync(@"(()=>{
                const error=t=>chrome.webview.postMessage('error:'+String(t).slice(0,250));
                addEventListener('error',e=>error(e.message||e.target?.src||e.target?.href),true);
                addEventListener('unhandledrejection',e=>error(e.reason));
                const old=console.error;console.error=(...args)=>{error(args[0]);old(...args)};
            })()");
            var loaded=new TaskCompletionSource<bool>();
            core.NavigationCompleted+=(o,nav)=>loaded.TrySetResult(nav.IsSuccess);
            core.Navigate(args[0]);
            if(!await loaded.Task)throw new Exception("navigation failed");
            bool ready=await Check("document.querySelector('#list .empty') && document.querySelector('#count').textContent==='0'",55);
            Console.WriteLine(await browser.ExecuteScriptAsync(@"JSON.stringify({icons:document.querySelectorAll('button[data-icon] svg').length,windowVisible:!!document.querySelector('.win:not([hidden])'),importHandler:typeof document.getElementById('import').onclick,empty:document.getElementById('list').innerText.slice(0,75)})"));
            if(args.Length>2)using(var stream=File.Create(args[2]))await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream);
            if(!ready)throw new Exception("empty library did not initialize");
            if(!await Check("document.getElementById('welcome')?.open",40))throw new Exception("missing onboarding");
            await Click("#welcome footer button:first-child","!document.getElementById('welcome').open");
            await browser.ExecuteScriptAsync(@"(()=>{
              window.checkTabs={bad:0,count:0,first:null};
              const check=()=>{
                const log=window.checkTabs;
                if(!log)return;
                log.count++;
                const work=document.querySelector('#work'),shelf=document.querySelector('#shelf');
                if(!work.hidden){
                  const d=work.querySelector('iframe')?.contentDocument;
                  if(!log.first)log.first=d;
                  if(!d||d!==log.first||!d.querySelector('#rows > *')||
                    !d.querySelector('h1')?.offsetHeight||d.querySelector('header')?.offsetHeight||
                    d.querySelector('h1').textContent==='研究书架'||
                    d.defaultView.getComputedStyle(d.querySelector('.lead')).backgroundColor==='rgb(23, 61, 57)')log.bad++;
                }else if(shelf.hidden&&document.getElementById('lab').hidden)log.bad++;
                requestAnimationFrame(check)
              };check()
            })()");
            for(int round=0;round<2;round++){
                foreach(string tab in new[]{"概念","笔记","知识库","书架"}){
                    string expected=tab=="知识库"?"!document.getElementById('lab').hidden && !!document.getElementById('lab-input').offsetHeight":tab=="书架"?"!document.getElementById('shelf').hidden":
                        "!document.getElementById('work').hidden && document.querySelector('#work iframe').contentDocument.querySelector('h1').textContent==="+json.Serialize(tab=="概念"?"概念与用法":tab=="笔记"?"研究笔记":"我的专题");
                    await Click("#nav [data-section="+tab+"]",expected);
                }
            }
            Console.WriteLine(await browser.ExecuteScriptAsync("'Workspace frames: '+checkTabs.count+'; transient or incorrect: '+checkTabs.bad"));
            if(!await Check("checkTabs.count>0 && !!checkTabs.first && !checkTabs.bad",2))throw new Exception("workspace flash or reload");
            await browser.ExecuteScriptAsync("window.checkTabs=null");
            await Click("#import","document.querySelector('#import-studio[open]')");
            await Escape();
            await Click("#preferences","document.querySelector('#settings[open] #pref-body button')");
            await Escape();
            await Click("#more","document.querySelector('#menu:not([hidden]) button')");
            await Escape();
            await Click("#tasks","document.querySelector('#jobs[open]')");
            await Escape();
            await Click("#sort","document.querySelector('#sort').innerText.includes('发表年份')");
            foreach(string command in new[]{"min","max","close"}){
                await Click("[data-native="+command+"]",null);
                if(!sent.Contains(command))throw new Exception("native command not received: "+command);
            }
            Console.WriteLine("PASS real WebView2, fresh data, visible and interactive controls");
        }catch(Exception error){Console.Error.WriteLine("FAIL "+error.Message);failed=1;}
        finally{Close();}
    }
}
