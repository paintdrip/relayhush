"""Verify Windows process invocation for fixed Chromium tool commands on a disposable runner."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

PIN = "f16280dcfa3b87960a46ddd57f019f0f6a66c683"
REMOTE = "https://chromium.googlesource.com/chromium/tools/depot_tools.git"

def line(comspec, args):
    words = [str(x) for x in args]
    if any(not x or re.search(r'[&|<>^%!"\t\r\n]', x) for x in [comspec, *words]):
        raise ValueError("invalid batch argument")
    # cmd /s strips the first and last quotes: pass a raw command line rather than
    # a Python argv list. list2cmdline escapes internal quotes for the CRT, not cmd.
    return subprocess.list2cmdline([comspec]) + ' /d /v:off /s /c "' + ' '.join('"' + x + '"' for x in words) + '"'

def main():
    if os.name != "nt" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        sys.exit("requires opted-in standard Windows hosted runner")
    cmd = os.environ["ComSpec"]
    env = {k: v for k,v in os.environ.items() if not re.search(r'TOKEN|CREDENTIAL|PASSWORD|SECRET|ASKPASS|AUTHORIZATION', k, re.I)}
    env.update(DEPOT_TOOLS_UPDATE="0", DEPOT_TOOLS_WIN_TOOLCHAIN="0", GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        base=Path(temp); marker=base/"batch fixture.cmd"; depot=base/"depot"
        marker.write_bytes(b'@echo off\r\nif not "%~1"=="argument with spaces" exit /b 31\r\necho RH_WINDOWS_COMMAND_OK\r\n')
        args=[str(marker), "argument with spaces"]
        old=subprocess.run([cmd,"/d","/s","/c",'"'+subprocess.list2cmdline(args)+'"'],cwd=base,env=env,capture_output=True,timeout=10)
        good=subprocess.run(line(cmd,args),executable=cmd,cwd=base,env=env,capture_output=True,timeout=10)
        print(f"historical_argv_exit={old.returncode}; fixed_argv_exit={good.returncode}",flush=True)
        if good.returncode or b"RH_WINDOWS_COMMAND_OK" not in good.stdout: sys.exit("raw fixed-marker failed")
        subprocess.run(["git","init","-q",str(depot)],check=True,env=env,timeout=30)
        subprocess.run(["git","-C",str(depot),"fetch","--depth=1",REMOTE,PIN],check=True,env=env,timeout=180)
        subprocess.run(["git","-C",str(depot),"checkout","--detach","FETCH_HEAD"],check=True,env=env,timeout=60)
        if subprocess.check_output(["git","-C",str(depot),"rev-parse","HEAD"],env=env,text=True,timeout=10).strip()!=PIN: sys.exit("pin mismatch")
        env["PATH"]=str(depot)+os.pathsep+env["PATH"]
        run=subprocess.run(line(cmd,[depot/"gclient.bat","help","sync"]),executable=cmd,cwd=base,env=env,capture_output=True,timeout=240)
        text=(run.stdout+run.stderr).decode(errors="replace").lower()
        # Output fixed diagnostic facts only, never dump environment, command-line URLs or headers.
        print("gclient_help_exit=%d; cipd_vpython_exists=%s; has_jobs=%s; has_no_history=%s; help_len=%d" % (run.returncode,(depot/".cipd_bin/vpython3.exe").is_file(),"--jobs" in text,"--no-history" in text,len(text)),flush=True)
        for keyword in ["not recognized","not found","cannot find","cipd","vpython","not supported","denied","timed out","proxy","ssl","python","fetch","failed","bad interpreter","git"]:
            if keyword in text: print("diagnostic_token="+keyword)
        if run.returncode or "--no-history" not in text or "--jobs" not in text: sys.exit("gclient sync options or bootstrap unverified; not starting a build")
        print("PINNED_GCLIENT_BOOTSTRAP_PASS (no sync/build/publication)")
if __name__=="__main__": main()
