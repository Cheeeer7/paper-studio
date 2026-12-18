# Paper Studio Desktop

A compact WinForms/WebView2 reading shell adapted from [J7 Surf](https://github.com/J7Technology/J7-Surf-Browser) at commit `91cfacc7f648712679cf96658d578aee6f9376a8`. The adaptation replaces its generic search, browser-history and download UI with a local paper shelf, two independent paper panes, reading-position memory, side notes and a quiet reading mode.

J7 Surf is MIT-licensed; its required notice is retained in `LICENSE-J7.txt`. Microsoft WebView2 SDK 1.0.4370.26 is pinned by SHA-256 in `build.ps1`; the NuGet package's `LICENSE.txt` and `NOTICE.txt` are included in the app output. The distribution script records hashes in MANIFEST.json.

## Build

Run `desktop\build.ps1` in PowerShell 7 from the Paper Studio installation. It verifies the pinned SDK package and compiles an x64 WinForms executable. Build output is `desktop\bin\PaperStudio.exe`.

## Runtime and privacy

The app embeds Microsoft Edge WebView2 Runtime; it does not launch the Chrome or Edge browser UI. Windows may use the shared Evergreen runtime. WebView2 Runtime must be installed on the device. The dedicated WebView2 profile and remembered Key are scoped to this app profile; Chromium-based WebView2 renders the pages, so this is not a separate browser engine.

Default WebView right-click menus, developer tools, browser shortcuts, autofill, password saving, status bar, swipe navigation, site permissions and unrequested popup navigation are disabled. A user-clicked HTTPS citation link can be opened in the Windows default browser after confirmation.

The shell is a thin local view. Paper Studio's loopback service still provides the shelf and knowledge-store APIs. AI requests remain explicit opt-in requests; without a user-supplied Key in the AI connection panel or the separately configured Windows credential, no AI request is sent. Never place a Key in source code, build files or the distribution archive.

## Reading

- Select a second published paper with **对读**; each pane retains its own scroll anchor, notes, mode and outline. Resize or swap panes without losing the current place.
- Optionally synchronize normalized document progress; it is off by default because papers can have different lengths.
- Click **专注阅读** or press Ctrl+Shift+F. Esc exits. Ctrl+Shift+D opens or collapses comparison; Ctrl+Shift+X swaps; Ctrl+K searches within the selected paper.
- Paper web pages and paper content are served from the existing fixed loopback shelf. The desktop shell itself makes no third-party request for paper content.
