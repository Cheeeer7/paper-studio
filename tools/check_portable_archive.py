"""Verify the ZIP, not the checkout. All registration goes into temporary test paths."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile
from package_portable import CLI_HASHES, CLI_VERSION, FILES, VENDOR


def main(zip_path,cli=None,*,powerpoint=True):
    base=Path(tempfile.gettempdir()).resolve()
    root=Path(tempfile.mkdtemp(prefix="paper-studio-portable-",dir=base)).resolve()
    dest=root/"Portable 工作台";dest.mkdir()
    skills=root/"skills";home=root/"codex-home";home.mkdir();foreign=root/"scratch";foreign.mkdir()
    try:
        with ZipFile(zip_path) as z:
            info=json.loads(z.read("MANIFEST.json"))
            assert info["layout"]==3 and info["platform"]=="windows-x64" and info["codex"]==CLI_VERSION
            manifest=info["files"]
            names={f["path"] for f in manifest}
            assert names==set(FILES) and len(names)==len(manifest)
            assert len(z.namelist())==1+len(names) and set(z.namelist())==names|{"MANIFEST.json"}
            for f in manifest:
                n=f["path"];path=(dest/n).resolve()
                assert path.is_relative_to(dest) and "\\" not in n and ":" not in n
                with z.open(n) as source:digest=hashlib.file_digest(source,"sha256").hexdigest()
                assert z.getinfo(n).file_size==f["bytes"] and digest==f["sha256"]
                if n in CLI_HASHES:assert digest==CLI_HASHES[n]
            z.extractall(dest)
        env=dict(os.environ,CODEX_HOME=str(home),PYTHONUTF8="1",UV_LINK_MODE="copy")
        for k in ("OPENAI_API_KEY","CODEX_API_KEY","CODEX_AUTH_JSON"):env.pop(k,None)
        def run(*cmd,capture=False):
            return subprocess.run(cmd,cwd=foreign,env=env,check=True,encoding="utf-8",capture_output=capture)
        native=str(dest/VENDOR/"bin/codex.exe")
        assert run(native,"--version",capture=True).stdout.strip()=="codex-cli "+CLI_VERSION
        help_text=run(native,"exec","--help",capture=True).stdout
        assert all(flag in help_text for flag in ("--ephemeral","--output-schema","--json","--ignore-user-config"))
        installer=["pwsh","-NoProfile","-NonInteractive","-File",str(dest/"install.ps1"),"-SkillRoot",str(skills)]
        if cli:installer.extend(["-CodexBin",cli])
        run(*installer)
        run(*installer)
        cfg=json.loads(run(cli or native,"mcp","get","paper-studio","--json",capture=True).stdout)
        assert Path(cfg["transport"]["command"]).resolve()==(dest/".venv/Scripts/python.exe").resolve()
        assert Path(cfg["transport"]["args"][-1]).resolve()==(dest/"run_mcp.py").resolve()
        assert (skills/"paper-studio").resolve()==(dest/"skills/paper-studio").resolve()
        assert not list((dest/"library").glob("*/paper.json"))
        run(str(dest/".venv/Scripts/python.exe"),"-X","utf8",str(dest/"tools/verify_install.py"),*(["--powerpoint"] if powerpoint else []))
        print("PASS: allowlist & native CLI, relocated install twice, isolated Codex registry, Skill link, empty library, MCP. PowerPoint: "+("passed" if powerpoint else "skipped"))
    finally:
        # Detach the tested junction first; only clean our unique child of the system temp directory.
        if root.parent!=base or not root.name.startswith("paper-studio-portable-"):raise ValueError("Invalid cleanup root")
        link=skills/"paper-studio"
        if link.exists() and link.resolve()==(dest/"skills/paper-studio").resolve():
            os.rmdir(link)
        shutil.rmtree(root)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("zip",type=Path);ap.add_argument("--codex-bin")
    ap.add_argument("--skip-powerpoint",action="store_true")
    args=ap.parse_args();main(args.zip.resolve(),args.codex_bin,powerpoint=not args.skip_powerpoint)
