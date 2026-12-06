"""Self-update of the Rivals 2 Mod Manager exe from the releases published on GitHub (no window code here).

   The newest release is read from the GitHub API; its .exe is downloaded next to the running exe, checked (size, GitHub's
   checksum, is it a program), put in the running exe's place and started. Nothing is ever downloaded from anywhere else.
   Running from source, a newer version is only reported (get it with git pull)."""
import os, re, sys, json, time, hashlib, subprocess

REPO = "Watherum/Rivals-2-Mod-Manager"
UPDATE_API = "https://api.github.com/repos/%s/releases/latest" % REPO       # the newest published release
UPDATE_FROM = "https://github.com/%s/releases/download/" % REPO            # the only place an update is ever downloaded from
AGENT = "rivals-2-mod-manager"
FROZEN = getattr(sys, "frozen", False)                                      # the packaged exe (build_exe.py)

def ver_tuple(txt):
    """'v1.2' -> (1, 2, 0, 0)"""
    n = [int(x) for x in re.findall(r"\d+", txt or "")][:4]; return tuple(n + [0] * (4 - len(n)))

def latest_release():
    """the newest release published on GitHub -> dict(version, notes, url, size, sha256); url is None when the release has no exe.
       RuntimeError (with a message for the user) when it cannot be read"""
    import urllib.request, urllib.error
    try:
        with urllib.request.urlopen(urllib.request.Request(UPDATE_API, headers={"User-Agent": AGENT, "Accept": "application/vnd.github+json"}), timeout=15) as r: j = json.load(r)
    except urllib.error.HTTPError as e: raise RuntimeError("No published version was found." if e.code == 404 else "GitHub answered with error %d. Try again later." % e.code)
    except Exception as e: raise RuntimeError("Could not reach GitHub to look for updates (%s). Check your internet connection." % (getattr(e, "reason", None) or e))
    exes = [a for a in j.get("assets") or [] if str(a.get("name", "")).lower().endswith(".exe") and str(a.get("browser_download_url", "")).startswith(UPDATE_FROM)]
    a = exes[0] if exes else {}; dig = str(a.get("digest") or "")
    return dict(version=str(j.get("tag_name") or "").lstrip("vV"), notes=str(j.get("body") or "").strip(), url=a.get("browser_download_url"), size=a.get("size"),
                sha256=dig[7:].lower() if dig.startswith("sha256:") else None)

def download_update(rel, dest, progress=lambda f: None):
    """downloads the release's exe to dest and checks it (size, GitHub's checksum, is it a program); a bad download is deleted and raises RuntimeError"""
    import urllib.request
    h = hashlib.sha256(); n = 0; head = b""
    try:
        if not str(rel.get("url") or "").startswith(UPDATE_FROM): raise RuntimeError("the release has no program file")
        with urllib.request.urlopen(urllib.request.Request(rel["url"], headers={"User-Agent": AGENT}), timeout=30) as r, open(dest, "wb") as f:
            total = rel.get("size") or int(r.headers.get("Content-Length") or 0)
            while True:
                b = r.read(1 << 18)
                if not b: break
                f.write(b); h.update(b); head = head or b[:2]; n += len(b); progress(min(1.0, n / total) if total else 0.0)
        if rel.get("size") and n != rel["size"]: raise RuntimeError("the download is incomplete (%d of %d bytes)" % (n, rel["size"]))
        if rel.get("sha256") and h.hexdigest() != rel["sha256"]: raise RuntimeError("the downloaded file does not match the checksum GitHub lists for it")
        if head != b"MZ": raise RuntimeError("the downloaded file is not a program")
    except Exception as e:
        try: os.remove(dest)
        except OSError: pass
        if isinstance(e, PermissionError):
            raise RuntimeError("The update could not be saved next to the program (%s).\n\nIf the program sits in a protected folder, move it somewhere like the Desktop or Documents and try again." % (e.strerror or e))
        raise RuntimeError("The update could not be downloaded: %s" % (getattr(e, "reason", None) or e))

def swap_exe(new):
    """puts the downloaded exe in the place of the running one and starts it. Windows lets a running exe be renamed but not deleted,
       so the old one becomes <name>.old and the new copy removes it when it starts (clean_update_files)"""
    exe = sys.executable; old = exe + ".old"
    if os.path.exists(old): os.remove(old)
    os.replace(exe, old)
    try: os.replace(new, exe)
    except OSError: os.replace(old, exe); raise
    # the new exe must start as a program of its own, not as a child that shares this one's unpacked files
    env = {k: v for k, v in os.environ.items() if k not in ("_MEIPASS2", "TCL_LIBRARY", "TK_LIBRARY") and not k.startswith("_PYI_")}; env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([exe], env=env, cwd=os.path.dirname(exe), close_fds=True)

def clean_update_files():
    """removes what an update left next to the exe (the previous exe may still be closing: try for a few seconds)"""
    for i in range(30):
        left = [p for p in (sys.executable + ".old", sys.executable + ".new") if os.path.exists(p)]
        for p in left:
            try: os.remove(p)
            except OSError: pass
        if not left: return
        time.sleep(0.5)
