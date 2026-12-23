"""Adding mods from GameBanana (gamebanana.com) to the library: a pasted mod page link is looked up with GameBanana's public API,
   the chosen files are downloaded, checked (size and GameBanana's MD5) and unpacked into a library folder named after the mod.
   No window code here. Only Rivals of Aether II mods are accepted, and nothing is downloaded from anywhere but gamebanana.com."""
import os, re, json, shutil, hashlib, tempfile, zipfile, urllib.request, urllib.error, urllib.parse
import modlib as L

GAME_ID = 21287                                  # Rivals of Aether II on GameBanana
GAME = "Rivals of Aether II"
API = "https://gamebanana.com/apiv11/"
SITE = "https://gamebanana.com/mods/"
AGENT = "rivals-2-mod-manager"                   # a plain client name: no contact address
SHORTCUT = "GameBanana page.url"                 # put in each downloaded mod's folder: opens the mod's page, and records where it came from
USABLE = L.ARCHIVES + (".pak",)
EXAMPLE = SITE + "752912"
CANCELLED = "The download was cancelled."

class Cancelled(RuntimeError):
    """the user stopped a download"""
    def __init__(self): super().__init__(CANCELLED)

def _ours(url):
    """True for an https address on gamebanana.com or one of its sub-domains (files.gamebanana.com)"""
    p = urllib.parse.urlparse(url); h = (p.hostname or "").lower()
    return p.scheme == "https" and (h == "gamebanana.com" or h.endswith(".gamebanana.com"))

class _Stay(urllib.request.HTTPRedirectHandler):
    """follows GameBanana's redirects (gamebanana.com/dl/... -> files.gamebanana.com/...) but never to another site"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ours(newurl): raise urllib.error.URLError("GameBanana sent the download to another site (%s)" % (urllib.parse.urlparse(newurl).hostname or newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _open(url, timeout=30):
    if not _ours(url): raise urllib.error.URLError("not a gamebanana.com address")
    return urllib.request.build_opener(_Stay).open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=timeout)

# ---------------------------------------------------------------- the link
def mod_id(text):
    """the mod number in a pasted link -> int, or None when the text holds none.
       Takes https://gamebanana.com/mods/123456 (with or without https://, www., a #part or ?part), .../mods/download/123456,
       a bare number, and GameBanana's 1-click form "<scheme>:<archive url>,Mod,123456". A file link (gamebanana.com/dl/...) raises ValueError."""
    t = (text or "").strip()
    m = re.search(r",\s*mods?\s*,\s*(\d+)\s*$", t, re.I) or re.search(r"gamebanana\.com/mods/(?:download/|embeddables/)?(\d+)(?!\d)", t, re.I) or re.fullmatch(r"#?(\d{2,9})", t)
    if m: return int(m.group(1))
    if re.search(r"gamebanana\.com/(dl|mmdl)/", t, re.I):
        raise ValueError("That is the link of a download, not of a mod. Paste the address of the mod's page instead (it looks like %s)." % EXAMPLE)
    return None

# ---------------------------------------------------------------- looking a mod up
def _get_json(url):
    try:
        with _open(url, 20) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        try: body = json.load(e)
        except Exception: body = {}
        if e.code == 404 or body.get("_sErrorCode") == "NO_SUCH_RECORD": raise RuntimeError("GameBanana has no mod with that number. Check the link.")
        raise RuntimeError("GameBanana answered with error %d. Try again later." % e.code)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError("Could not reach GameBanana (%s). Check your internet connection." % (getattr(e, "reason", None) or e))

def _file(f):
    """one downloadable file of a mod, with usable = whether it can be added and why = the reason when not"""
    name = os.path.basename(str(f.get("_sFile") or "")); low = name.lower(); why = None
    av, an = str(f.get("_sAvState") or ""), str(f.get("_sAvResult") or "")
    if not low.endswith(USABLE):
        why = "palette code for the game's palette editor, not a mod file" if low.endswith(".json") else "not a mod file or a compressed file"
    elif av != "done": why = "GameBanana has not finished checking this file for viruses yet. Try again later"
    elif an != "clean": why = "GameBanana's virus check did not pass this file (%s)" % (an or "no result")
    elif not _ours(str(f.get("_sDownloadUrl") or "")) or not f.get("_sMd5Checksum"): why = "GameBanana gives no download for this file"
    return dict(id=int(f.get("_idRow") or 0), name=name, size=int(f.get("_nFilesize") or 0), date=int(f.get("_tsDateAdded") or 0), md5=str(f.get("_sMd5Checksum") or "").lower(),
                url=str(f.get("_sDownloadUrl") or ""), description=str(f.get("_sDescription") or "").strip(), version=str(f.get("_sVersion") or "").strip(), usable=why is None, why=why)

def look_up(text, lib=None):
    """reads a mod's page from GameBanana. -> dict(id, name, url, author, category, version, files, have); files newest first, have = library folders
       that already hold this mod. RuntimeError with a message for the user when the link is wrong or the mod cannot be added"""
    try: mid = mod_id(text)
    except ValueError as e: raise RuntimeError(str(e))
    if mid is None: raise RuntimeError("That is not a GameBanana mod link. Copy the address of the mod's page (it looks like %s) and paste it here." % EXAMPLE)
    j = _get_json(API + "Mod/%d?_csvProperties=_idRow,_sName,_aGame,_aSubmitter,_aRootCategory,_sVersion,_bIsTrashed,_bIsWithheld,_aFiles,_sProfileUrl" % mid)
    name = str(j.get("_sName") or "Mod %d" % mid).strip(); game = j.get("_aGame") or {}
    if j.get("_bIsTrashed") or j.get("_bIsWithheld"): raise RuntimeError('"%s" has been taken down on GameBanana, so it cannot be downloaded.' % name)
    if game.get("_idRow") != GAME_ID: raise RuntimeError('"%s" is a mod for %s, not for %s.' % (name, game.get("_sName") or "another game", GAME))
    files = sorted((_file(f) for f in j.get("_aFiles") or [] if isinstance(f, dict)), key=lambda f: -f["date"])
    if not files: raise RuntimeError('"%s" has no files to download on GameBanana.' % name)
    if not any(f["usable"] for f in files):
        raise RuntimeError('"%s" has nothing the manager can add:\n\n%s' % (name, "\n".join("%s: %s" % (f["name"], f["why"]) for f in files[:10])))
    return dict(id=mid, name=name, url=SITE + str(mid), author=str((j.get("_aSubmitter") or {}).get("_sName") or "").strip(),
                category=str((j.get("_aRootCategory") or {}).get("_sName") or "").strip(), version=str(j.get("_sVersion") or "").strip(), files=files,
                have=in_library(lib, mid) if lib else [])

def in_library(lib, mid):
    """[(folder inside the library, version)] of the folders that hold mod `mid` downloaded from GameBanana (found by their shortcut file)"""
    out = []
    for r, dirs, fs in os.walk(lib):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        if SHORTCUT in fs:
            s = read_shortcut(os.path.join(r, SHORTCUT))
            if s.get("mod") == str(mid): out.append((os.path.relpath(r, lib).replace("\\", "/"), s.get("version", "")))
            dirs[:] = []
    return out

def read_shortcut(path):
    """the [GameBanana] values of a shortcut file (keys in lower case)"""
    out = {}; part = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["): part = line.lower()
                elif part == "[gamebanana]" and "=" in line: k, v = line.split("=", 1); out[k.strip().lower()] = v.strip()
    except OSError: pass
    return out

def write_shortcut(folder, info, files):
    """a Windows Internet shortcut to the mod's page; its [GameBanana] part records what was downloaded"""
    with open(os.path.join(folder, SHORTCUT), "w", encoding="utf-8", newline="\r\n") as f:
        f.write("[InternetShortcut]\nURL=%s\n\n[GameBanana]\nMod=%d\nName=%s\nVersion=%s\nFiles=%s\n" % (
            info["url"], info["id"], info["name"].replace("\n", " "), info.get("version", ""), ",".join(str(x["id"]) for x in files)))

# ---------------------------------------------------------------- downloading and adding
def download(f, dest, progress=lambda frac: None, stop=lambda: False):
    """downloads one file of a mod to dest and checks its size and MD5 against what GameBanana lists. A bad download is deleted and raises RuntimeError.
       stop() is asked between pieces: True ends the download with Cancelled"""
    h = hashlib.md5(); n = 0
    try:
        with _open(f["url"]) as r, open(dest, "wb") as out:
            total = f.get("size") or int(r.headers.get("Content-Length") or 0)
            while True:
                if stop(): raise Cancelled()
                b = r.read(1 << 16)
                if not b: break
                out.write(b); h.update(b); n += len(b); progress(min(1.0, n / total) if total else 0.0)
        if f.get("size") and n != f["size"]: raise RuntimeError("the download is incomplete (%d of %d bytes)" % (n, f["size"]))
        if f.get("md5") and h.hexdigest() != f["md5"]: raise RuntimeError("the downloaded file does not match the checksum GameBanana lists for it")
    except Exception as e:
        try: os.remove(dest)
        except OSError: pass
        if isinstance(e, RuntimeError): raise
        if isinstance(e, urllib.error.HTTPError): raise RuntimeError("GameBanana answered with error %d" % e.code)
        raise RuntimeError("it could not be downloaded (%s)" % (getattr(e, "reason", None) or getattr(e, "strerror", None) or e))

def _has_mod(folder):
    """does an unpacked download hold a mod file (.pak, or a sound bank: new sounds for one of the game's banks)?"""
    return any(f.lower().endswith((".pak", ".bank")) for _, _, fs in os.walk(folder) for f in fs)

def add_mod(lib, info, files, name, progress=None, stop=None):
    """downloads the chosen files of a mod looked up with look_up and puts them in <library>/<name>: one file is unpacked straight into that folder,
       several each into a sub-folder named after the file. A file with no .pak or .bank in it is left out.  -> ([name] or [], [error texts]) like modlib.add_to_library.
       progress(text, fraction) reports each step; stop() returning True cancels: nothing is added and the result is ([], [CANCELLED])"""
    name = L.clean_name(name or ""); prog = progress or (lambda t, f: None); stop = stop or (lambda: False)
    if not name: return [], ["Give the mod a name: it becomes its folder in the library."]
    dest = os.path.join(lib, name)
    if os.path.exists(dest): return [], ['The library already has a folder named "%s". Choose another name.' % name]
    if not files: return [], ["No file was chosen."]
    os.makedirs(os.path.join(lib, L.META), exist_ok=True); tmp = tempfile.mkdtemp(prefix="download-", dir=os.path.join(lib, L.META))
    done = []; errors = []
    try:
        for i, f in enumerate(files):
            share = 1.0 / len(files); start = i * share; shown = f["name"] or "file %d" % f["id"]
            which = "File %d of %d: " % (i + 1, len(files)) if len(files) > 1 else ""
            if stop(): return [], [CANCELLED]
            if not f.get("usable"): errors.append("%s: %s" % (shown, f.get("why") or "cannot be added")); continue
            got = os.path.join(tmp, "%d-%s" % (i, L.clean_name(shown) or "download")); out = os.path.join(tmp, "%d" % i); os.makedirs(out)
            try:
                prog("%sConnecting to GameBanana for %s" % (which, shown), start)
                download(f, got, lambda frac: prog("%sDownloading %s (%s of %s)" % (which, shown, _mb(int(frac * f["size"])), _mb(f["size"])) if f["size"]
                                                   else "%sDownloading %s" % (which, shown), start + share * 0.9 * frac), stop)
                prog("%sUnpacking %s" % (which, shown), start + share * 0.92)
                if shown.lower().endswith(".pak"): os.replace(got, os.path.join(out, shown))
                else: L._unpack(got, out)
            except Cancelled: return [], [CANCELLED]
            except (RuntimeError, OSError, ValueError, zipfile.BadZipFile) as e:
                errors.append("%s: %s" % (shown, e)); continue
            out = L.only_folder(out)
            if not _has_mod(out): errors.append("%s: holds no .pak or .bank file, so it is not a mod the manager can install" % shown); continue
            done.append((f, out))
        if not done: return [], errors
        if stop(): return [], [CANCELLED]
        prog("Putting the mod in the library", 0.97)
        try:
            if len(done) == 1: shutil.move(done[0][1], dest)
            else:
                os.makedirs(dest); used = set()
                for f, out in done:
                    sub = L.clean_name(os.path.splitext(f["name"])[0]) or "file %d" % f["id"]
                    while sub.lower() in used: sub += " (2)"
                    used.add(sub.lower()); shutil.move(out, os.path.join(dest, sub))
            write_shortcut(dest, info, [f for f, _ in done])
        except OSError as e:
            shutil.rmtree(dest, ignore_errors=True); return [], errors + ["%s: %s" % (name, e.strerror or e)]
        prog("Done", 1.0)
        return [name], errors
    finally: shutil.rmtree(tmp, ignore_errors=True)

def _mb(n): return "%.1f MB" % (n / 1048576) if n >= 104858 else "%d KB" % max(1, n // 1024)
