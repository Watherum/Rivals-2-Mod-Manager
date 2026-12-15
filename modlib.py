"""Core of the Rivals 2 Mod Manager: everything except the window.

   A MOD is one .pak of the library folder (with its .utoc / .ucas / .sig, if any). Sound bank files (.bank) that lie in the same
   package as a pak holding sound assets belong to that pak: that is how a music mod made by the Rivals 2 Stage Music Tool
   (one pak + two bank files) is one entry.
   A PACKAGE is a folder of the library that contains a "Rivals2/Content/..." tree, or else the folder a file lies in.

   Nothing is recorded about what was installed: the game folder is compared with the library by content each time,
   so files copied or removed by hand, or by another program, show up correctly."""
import os, re, sys, json, time, shutil, hashlib, zipfile, tempfile, subprocess
from pakreader import list_pak, read_file, game_path, PakError

APP = "Rivals 2 Mod Manager"
PAK_DIR = "Rivals2/Content/Paks"; MODS_DIR = PAK_DIR + "/Mods"; BANK_DIR = "Rivals2/Content/FMOD/Desktop"
PAK_PARTS = (".pak", ".utoc", ".ucas", ".sig")
META = ".modmanager"                    # inside the library: presets
KEPT = "Kept from game"                 # inside the library: game files the manager replaced or removed that the library had no copy of
FROM_GAME = "From game"                 # inside the library: files copied from the game on request
GAME_EXE = "Rivals2-Win64-Shipping.exe"
# Stage mods made the "add content without replacing anything" way ship their sound banks for a Steam Workshop item's FMODBuild folder
# (<steamapps>/workshop/content/2217000/<item>/FMODBuild): the game loads them from there when its Workshop menu is opened.
# In the library they lie under "[2217000/]<item>/FMODBuild/"; their install target starts with WORKSHOP (a path from the folder above steamapps).
WORKSHOP = "steamapps/workshop/content/2217000/"
_WS = re.compile(r"(^|/)((?:steamapps/workshop/content/)?(?:2217000/)?(\d{6,})/FMODBuild/[^/]+\.bank)$", re.I)
INSTALLED, NOT, PARTLY, DIFFERENT = "installed", "not installed", "partly installed", "other version in game"

# ---------------------------------------------------------------- folders
def data_dir():
    """where settings are kept: beside the script, or %APPDATA% for the exe"""
    if os.environ.get("RMM_DATA"): d = os.environ["RMM_DATA"]          # tests
    elif getattr(sys, "frozen", False):
        d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), APP)
    else: d = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(d, exist_ok=True); return d

def _home():
    """the program's own folder: next to the exe (next to the script when run from source)"""
    return os.environ.get("RMM_DATA") or os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))

def default_library():
    """the library folder a fresh start uses: "Mod_Library" next to the exe (next to the script when run from source)"""
    return os.path.join(_home(), "Mod_Library")

ORIGINALS = "original_files"
def originals_dir():
    """where the game's own files are saved before a mod replaces them (same paths as in the game), to be put back when the mod is unticked"""
    return os.path.join(_home(), ORIGINALS)

def original_copy(target):
    return os.path.join(originals_dir(), *target.split("/"))

def find_install():
    """the Rivals 2 folder, from the Steam libraries (None if not found)"""
    roots = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k: roots.append(winreg.QueryValueEx(k, "SteamPath")[0])
    except Exception: pass
    roots += [os.path.expanduser(p) for p in ("~/.steam/steam", "~/.local/share/Steam", "~/.var/app/com.valvesoftware.Steam/.local/share/Steam")]
    for steam in list(roots):
        try: roots += re.findall(r'"path"\s+"([^"]+)"', open(steam + "/steamapps/libraryfolders.vdf", encoding="utf8", errors="replace").read())
        except Exception: pass
    for r in roots:
        p = r.replace("\\\\", "/").replace("\\", "/").rstrip("/") + "/steamapps/common/Rivals 2"
        if os.path.isdir(p + "/Rivals2/Content"): return os.path.normpath(p)
    return None

def fix_install(path):
    """the folder that contains Rivals2/Content, when the user picked that folder or one inside it (else None)"""
    p = os.path.abspath(path) if path else ""
    for _ in range(6):
        if p and os.path.isdir(os.path.join(p, "Rivals2", "Content")): return p
        up = os.path.dirname(p)
        if up == p: break
        p = up
    return None

def load_settings():
    try: s = json.load(open(os.path.join(data_dir(), "settings.json"), encoding="utf8"))
    except Exception: s = {}
    return {"install_dir": "", "library_dir": "", "preset": "", **(s if isinstance(s, dict) else {})}

def save_settings(s):
    p = os.path.join(data_dir(), "settings.json")
    with open(p + ".tmp", "w", encoding="utf8") as f: json.dump(s, f, indent=1)
    os.replace(p + ".tmp", p)

# ---------------------------------------------------------------- file content
class Hashes:
    """MD5 of files, remembered by path + size + date so big paks are read once"""
    def __init__(self, path=None):
        self.path = path; self.d = {}; self.dirty = False
        try: self.d = json.load(open(path, encoding="utf8")) if path else {}
        except Exception: self.d = {}
    def md5(self, p):
        st = os.stat(p); k = os.path.normcase(os.path.abspath(p)); hit = self.d.get(k)
        if hit and hit[0] == st.st_size and hit[1] == st.st_mtime_ns: return hit[2]
        h = hashlib.md5()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
        self.d[k] = [st.st_size, st.st_mtime_ns, h.hexdigest()]; self.dirty = True
        return self.d[k][2]
    def same(self, a, b):
        """True when two files hold the same bytes (sizes first: no reading when they differ)"""
        return os.path.getsize(a) == os.path.getsize(b) and self.md5(a) == self.md5(b)
    def moved(self, old, new):
        """a folder was renamed: its files keep what was remembered about them"""
        o = os.path.normcase(os.path.abspath(old)) + os.sep; n = os.path.normcase(os.path.abspath(new)) + os.sep
        for k in [k for k in self.d if k.startswith(o)]: self.d[n + k[len(o):]] = self.d.pop(k); self.dirty = True
    def save(self):
        if not (self.path and self.dirty): return
        live = {k: v for k, v in self.d.items() if os.path.exists(k)}
        try:
            with open(self.path + ".tmp", "w", encoding="utf8") as f: json.dump(live, f)
            os.replace(self.path + ".tmp", self.path); self.dirty = False
        except OSError: pass

_PAKS = {}; _WHERE = {}; _RECOOK = {}
def pak_read(path, asset):
    """the content of one game file (path in lower case, as in pak_assets) of a pak, or None"""
    path = os.path.normcase(os.path.abspath(path)); pak_assets(path)
    hit = _WHERE.get(path, {}).get(asset)
    return read_file(path, hit[0], hit[1]) if hit else None

def recook_only(a, b, name):
    """True when two versions of a cooked Unreal file differ only in what Unreal stamps anew on every cook: the 20-byte hash in the header of a
       .uasset / .umap, and whole 16-byte ids (GUIDs) in a .uexp. Any other difference (another length, a changed number, a changed name) is a real one."""
    if a is None or b is None or len(a) != len(b): return False
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    if not diff: return True
    ext = os.path.splitext(name)[1].lower()
    if ext in (".uasset", ".umap"): return diff[0] >= 24 and diff[-1] < 44
    if ext != ".uexp": return False
    runs = [[diff[0], diff[0], 1]]
    for i in diff[1:]:
        if i - runs[-1][0] < 16: runs[-1][1] = i; runs[-1][2] += 1
        else: runs.append([i, i, 1])
    return len(runs) <= 16 and all(n >= 13 for _, _, n in runs)          # an id differs in (nearly) all of its 16 bytes; a changed value does not

def same_asset(pa, fa, pb, fb, asset):
    """are two paks' versions of one game file the same for the game? fa / fb = their fingerprints"""
    if fa is None or fb is None: return False
    if fa == fb: return True
    if fa[16:32] != fb[16:32]: return False                 # another unpacked size
    k = (asset, min(fa, fb), max(fa, fb))
    if k not in _RECOOK: _RECOOK[k] = recook_only(pak_read(pa, asset), pak_read(pb, asset), asset)
    return _RECOOK[k]

def pak_assets(path):
    """({game file path in lower case: (path as written, fingerprint)}, error text or None) for one pak"""
    st = os.stat(path); k = (os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)
    if k not in _PAKS:
        try:
            d = list_pak(path); out = {}; w = _WHERE[k[0]] = {}
            for n, fp in d["files"].items():
                g = game_path(d["mount"], n); out[g.lower()] = (g, fp)
                if n in d["where"]: w[g.lower()] = (d["where"][n], d["version"])
            _PAKS[k] = (out, None)
        except PakError as e: _PAKS[k] = ({}, str(e))
        except (OSError, ValueError, MemoryError) as e: _PAKS[k] = ({}, "cannot be read (%s)" % e)
    return _PAKS[k]

# ---------------------------------------------------------------- the library
class Mod:
    """one entry of the library.  files = [(file in the library, where it goes under the game folder)]"""
    def __init__(self, mid, name, group):
        self.id = mid; self.name = name; self.group = group; self.files = []; self.assets = {}; self.error = None; self.loose = False; self.blocked = False
        self.replaces = []; self.unused = []      # targets that are game sound banks it replaces; bare banks no game bank is named like (made for an older game?)
    @property
    def size(self): return sum(os.path.getsize(s) for s, _ in self.files if os.path.exists(s))
    @property
    def music(self): return any(t.lower().endswith(".bank") for _, t in self.files) or any("/fmod/" in a for a in self.assets)
    def __repr__(self): return "<Mod %s>" % self.id

def _workshop(rel):
    """the Steam Workshop install target of a library file laid out for an item's FMODBuild folder, else None"""
    m = _WS.search(rel)
    return WORKSHOP + m.group(3) + "/FMODBuild/" + os.path.basename(rel) if m and m.group(3) != "2217000" else None

def _split(rel):
    """(package folder, path from Rivals2/ or None) of a library file given by its path inside the library"""
    m = re.search(r"(^|/)(Rivals2/Content/.+)$", rel, re.I)
    if m: return rel[:m.start()].strip("/"), m.group(2)
    m = _WS.search(rel)
    if m and m.group(3) != "2217000": return rel[:m.start(2)].strip("/"), None      # the workshop folders belong to the package they lie in
    return os.path.dirname(rel).replace("\\", "/"), None

def _target(rel):
    """where a library file is installed, as a path under the game folder (or, for a Workshop item's bank, WORKSHOP + ...)"""
    ws = _workshop(rel)
    if ws: return ws
    _, inner = _split(rel); name = os.path.basename(rel); bank = name.lower().endswith(".bank")
    want = (BANK_DIR if bank else PAK_DIR).lower() + "/"
    if inner and inner.lower().startswith(want) and ".." not in inner.split("/"): return inner
    return (BANK_DIR if bank else MODS_DIR) + "/" + name

def scan_library(lib, stock=None, progress=None):
    """all mods of the library folder, sorted by package and name. A sound bank named like one of the game's own replaces that one
       (where the game keeps it): Apply saves the game's copy in original_files first and puts it back when the mod is unticked"""
    lib = os.path.abspath(lib); paks = []; banks = {}; parts = {}; stock = Stock() if stock is None else stock
    def tgt(p):
        t = _target(p); name = os.path.basename(t)
        if name.lower().endswith(".bank") and t not in stock and t.lower() == (BANK_DIR + "/" + name).lower() and name.lower() in stock.banks:
            return stock.banks[name.lower()]
        return t
    for r, dirs, fs in os.walk(lib):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(fs):
            rel = os.path.relpath(os.path.join(r, f), lib).replace("\\", "/"); low = f.lower()
            if low.endswith(".pak"): paks.append(rel)
            elif low.endswith(".bank"): banks.setdefault(_split(rel)[0], []).append(rel)
            elif low.endswith(PAK_PARTS): parts.setdefault(os.path.splitext(rel)[0].lower(), []).append(rel)
    mods = []; by_pkg = {}
    for i, rel in enumerate(paks):
        if progress: progress("Reading " + os.path.basename(rel), i / max(1, len(paks)))
        stem = os.path.splitext(os.path.basename(rel))[0]
        m = Mod(rel, re.sub(r"_P$", "", stem, flags=re.I), _split(rel)[0])
        for p in [rel] + parts.get(os.path.splitext(rel)[0].lower(), []): m.files.append((os.path.join(lib, p), _target(p)))
        m.assets, m.error = pak_assets(os.path.join(lib, rel))
        mods.append(m); by_pkg.setdefault(m.group, []).append(m)
    for pkg, rels in banks.items():
        owners = [m for m in by_pkg.get(pkg, []) if any("/fmod/" in a for a in m.assets)]
        if not owners and all(tgt(p) in stock for p in rels):          # new sounds for a game bank + the pak of the same mod (a voice for a skin)
            owners = [m for m in by_pkg.get(pkg, []) if not m.error]
        if len(owners) == 1: m = owners[0]
        else:
            m = Mod(rels[0], (os.path.basename(pkg) or "Library") + " (sound bank files)", pkg); m.loose = True; mods.append(m)
        for p in rels: m.files.append((os.path.join(lib, p), tgt(p)))
    for m in mods:
        hit = [t for _, t in m.files if t in stock and not t.lower().endswith(".bank")]
        if hit: m.blocked = True; m.error = "would replace a file of the game itself (%s): not supported" % os.path.basename(hit[0])
        m.replaces = [t for _, t in m.files if t in stock and t.lower().endswith(".bank")]
        m.unused = [t for _, t in m.files if m.loose and stock.banks and t.lower() == (BANK_DIR + "/" + os.path.basename(t)).lower() and t not in stock]
    mods.sort(key=lambda m: (m.group.lower(), m.name.lower(), m.id.lower()))
    return mods

# ---------------------------------------------------------------- the game folder
OWN_BANKS = ("ambience", "animation", "announcer", "master", "match sounds", "music", "scenery props", "ui")
class Stock:
    """the game's own files. Steam installs manifests beside the exe that list them; without those (another store, a copied game)
       a cautious rule is used instead: paks directly in Content/Paks, the known sound banks and every bank in a subfolder are the game's."""
    def __init__(self, install=None):
        self.listed = {}; self.banks = {}         # listed: path in lower case -> as written;  banks: the game's sound banks, file name in lower case -> path
        try:
            for f in os.listdir(install) if install else []:
                if re.match(r"Manifest_.*\.txt$", f, re.I):
                    for line in open(os.path.join(install, f), encoding="utf8", errors="replace"):
                        p = line.split("	")[0].strip().replace("\\", "/")
                        if p: self.listed[p.lower()] = p
        except OSError: pass
        for low, p in self.listed.items():
            if low.endswith(".bank") and low.startswith(BANK_DIR.lower() + "/"): self.banks[os.path.basename(low)] = p
        if install and not self.listed:
            for r, dirs, fs in os.walk(os.path.join(install, *BANK_DIR.split("/"))):
                for f in fs:
                    rel = os.path.relpath(os.path.join(r, f), install).replace("\\", "/")
                    if f.lower().endswith(".bank") and rel in self: self.banks[f.lower()] = rel
    def __len__(self): return len(self.listed)
    def __contains__(self, rel):
        rel = rel.lower()
        if rel.startswith(WORKSHOP): return False                  # a Workshop item's folder holds nothing of the game itself
        if rel in self.listed: return True
        folder, name = os.path.split(rel)
        if name.endswith(".bank") and folder == BANK_DIR.lower() and name.split(".")[0] in OWN_BANKS: return True
        if self.listed: return False
        return folder == PAK_DIR.lower() or (name.endswith(".bank") and folder != BANK_DIR.lower())

def stock_files(install): return Stock(install)

def steamapps(install):
    """the steamapps folder the game is installed in (<steamapps>/common/Rivals 2), or None"""
    up = os.path.dirname(os.path.abspath(install)); top = os.path.dirname(up)
    return top if os.path.basename(up).lower() == "common" and os.path.basename(top).lower() == "steamapps" else None

def workshop_item(target):
    """the Workshop item id of an install target in a Workshop item's folder, else None"""
    return target.split("/")[4] if target.lower().startswith(WORKSHOP) else None

def real_path(install, target):
    """where an install target is on this computer; None for a Workshop target when the game is not in a Steam library"""
    if workshop_item(target):
        sa = steamapps(install)
        return os.path.join(sa, *target.split("/")[1:]) if sa else None
    return os.path.join(install, *target.split("/"))

def item_folder(install, item):
    """the folder of Workshop item `item` (it exists only when the user is subscribed to the item), or None"""
    sa = steamapps(install)
    return os.path.join(sa, "workshop", "content", "2217000", item) if sa else None

def shown_place(target):
    """a target's folder in words, for the window"""
    item = workshop_item(target)
    if item: return "Steam Workshop item %s/FMODBuild" % item
    return os.path.dirname(target).replace("Rivals2/Content/", "")

class GameFile:
    """a mod file in the game; stock = one of the game's own files that a library mod replaces (it holds the game's copy or a mod's)"""
    def __init__(self, install, rel, stock=False):
        self.rel = rel; self.path = real_path(install, rel); st = os.stat(self.path); self.size = st.st_size; self.mtime = st.st_mtime
        self.owners = []; self.other = []; self.assets = {}; self.error = None; self.stock = stock
    @property
    def name(self): return os.path.basename(self.rel)
    @property
    def known(self): return bool(self.owners)

def scan_game(install, stock=None, targets=()):
    """mod files now in the game: the paks and sound banks that are not the game's own. targets = the library's install targets: those in
       Steam Workshop folders are looked for there (only those: the other files in Workshop folders belong to Steam's own Workshop items)"""
    stock = Stock(install) if stock is None else stock; out = []
    for t in sorted({t for t in targets if workshop_item(t)}, key=str.lower):
        p = real_path(install, t)
        if p and os.path.isfile(p): out.append(GameFile(install, t))
    for t in sorted({t for t in targets if t.lower().endswith(".bank") and t in stock}, key=str.lower):        # the game's banks that library mods replace
        if os.path.isfile(real_path(install, t)): out.append(GameFile(install, t, stock=True))
    for top, exts in ((PAK_DIR, PAK_PARTS), (BANK_DIR, (".bank",))):
        for r, dirs, fs in os.walk(os.path.join(install, *top.split("/"))):
            dirs.sort()
            for f in sorted(fs):
                rel = os.path.relpath(os.path.join(r, f), install).replace("\\", "/")
                if f.lower().endswith(exts) and rel not in stock: out.append(GameFile(install, rel))
    return out

def game_running():
    if os.name != "nt": return False
    try:
        o = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + GAME_EXE, "/FO", "CSV", "/NH"], capture_output=True, text=True, creationflags=0x08000000, timeout=10).stdout
        return GAME_EXE.lower() in o.lower()
    except Exception: return False

# ---------------------------------------------------------------- comparing library and game
class State:
    """library + game at one moment.
       status[mod.id] = INSTALLED / NOT / PARTLY / DIFFERENT;  files[mod.id] = {target: "same" / "diff" / "missing"}
       clashes[frozenset of two keys] = {"targets": [...], "assets": [...]}   (key = mod id, or "game:" + path for a game file the library does not hold)"""
    def __init__(self, mods, game, hashes):
        self.mods = mods; self.by_id = {m.id: m for m in mods}
        self.gmap = {g.rel.lower(): g for g in game}; self.status = {}; self.files = {}
        for m in mods:
            st = {}
            for src, t in m.files:
                g = self.gmap.get(t.lower())
                same = g and g.size == os.path.getsize(src) and hashes.md5(g.path) == hashes.md5(src)
                st[t] = "same" if same else "missing" if not g or g.stock else "diff"         # a game file of its own that holds something else: not in the game
            self.files[m.id] = st
        full = [m for m in mods if m.files and all(v == "same" for v in self.files[m.id].values())]
        taken = {t.lower() for m in full for _, t in m.files}
        for m in mods:
            v = list(self.files[m.id].values()); diff = [t for t, s in self.files[m.id].items() if s == "diff"]
            if not v or all(s == "missing" for s in v): s = NOT
            elif all(s == "same" for s in v): s = INSTALLED
            elif diff and "same" not in v and all(t.lower() in taken for t in diff): s = NOT       # another library mod sits in its place
            elif diff: s = DIFFERENT
            else: s = PARTLY
            self.status[m.id] = s
        for g in game: g.owners = []; g.other = []
        for m in mods:
            for t, s in self.files[m.id].items():
                g = self.gmap.get(t.lower())
                if g: (g.owners if s == "same" else g.other).append(m)
        self.game = [g for g in game if g.owners or not g.stock]             # the game's own files are shown only while a library mod is in their place
        self.unknown = [g for g in game if not g.owners and not g.stock]
        for g in self.unknown:
            if g.rel.lower().endswith(".pak"): g.assets, g.error = pak_assets(g.path)
        self.clashes = self._clashes(hashes)

    def _clashes(self, hashes):
        out = {}
        def note(a, b, kind, what):
            out.setdefault(frozenset((a, b)), {"targets": [], "assets": []})[kind].append(what)
        tmap = {}; amap = {}; pak = {"game:" + g.rel: g.path for g in self.unknown}
        for m in self.mods:
            pak[m.id] = next((s for s, _ in m.files if s.lower().endswith(".pak")), "")
            for src, t in m.files: tmap.setdefault(t.lower(), []).append((m.id, src, t))
            for a, (shown, fp) in m.assets.items(): amap.setdefault(a, []).append((m.id, shown, fp))
        for g in self.unknown:
            tmap.setdefault(g.rel.lower(), []).append(("game:" + g.rel, g.path, g.rel))
            for a, (shown, fp) in g.assets.items(): amap.setdefault(a, []).append(("game:" + g.rel, shown, fp))
        for t, l in tmap.items():
            for i in range(len(l)):
                for j in range(i + 1, len(l)):
                    if l[i][0] == l[j][0] or l[i][0].startswith("game:") or l[j][0].startswith("game:"): continue   # a game file in a mod's own place is that mod's "other version"
                    if not hashes.same(l[i][1], l[j][1]): note(l[i][0], l[j][0], "targets", l[i][2])
        for a, l in amap.items():
            if len(l) < 2: continue
            for i in range(len(l)):
                for j in range(i + 1, len(l)):
                    if l[i][0] != l[j][0] and not same_asset(pak[l[i][0]], l[i][2], pak[l[j][0]], l[j][2], a): note(l[i][0], l[j][0], "assets", l[i][1])
        # a game file standing in a mod's own place is not a second mod
        for k in list(out):
            a, b = tuple(k)
            for x, y in ((a, b), (b, a)):
                if x.startswith("game:") and y in self.by_id and x[5:].lower() in {t.lower() for _, t in self.by_id[y].files}: out.pop(k, None)
        return out

    def label(self, key):
        if key.startswith("game:"): return os.path.basename(key[5:]) + " (in the game, not in the library)"
        m = self.by_id[key]
        if not hasattr(self, "_names"):
            self._names = {}
            for x in self.mods: self._names[x.name.lower()] = self._names.get(x.name.lower(), 0) + 1
        return m.name if self._names[m.name.lower()] < 2 else "%s (%s)" % (m.name, os.path.basename(m.group) or "library folder")

    def installed_ids(self):
        """the mods the game holds now (complete or in part). A mod whose place is taken by a file the library does not know is not counted:
           that file is only replaced when the mod is ticked, and only removed from the "In the game" tab."""
        return {i for i, s in self.status.items() if s in (INSTALLED, PARTLY)}

    def conflicts(self, wanted):
        """clashes that matter if exactly the mods in `wanted` (ids) are in the game, with the unknown game files that would stay.
           -> {key: {other key: {"targets", "assets"}}}"""
        gone = self._overwritten(wanted); res = {}
        for k, info in self.clashes.items():
            a, b = tuple(k)
            if all((x in wanted) or (x.startswith("game:") and x[5:].lower() not in gone) for x in (a, b)):
                res.setdefault(a, {})[b] = info; res.setdefault(b, {})[a] = info
        return res

    def would_conflict(self, mid, wanted):
        """the mods of `wanted` (and unknown game files) that mod `mid` clashes with"""
        return self.conflicts(set(wanted) | {mid}).get(mid, {})

    def _overwritten(self, wanted):
        return {t.lower() for i in wanted if i in self.by_id for _, t in self.by_id[i].files}

    def blocked(self, wanted):
        """pairs of wanted mods that cannot both be installed (they install a different file under the same name)"""
        return sorted({tuple(sorted(k)) for k, info in self.clashes.items() if info["targets"] and all(x in wanted for x in k)})

    def plan(self, wanted):
        """what Apply does to make the game hold exactly the wanted library mods (game files unknown to the library are left alone
           unless a wanted mod takes their place).  -> [{"op": "copy"/"remove", "mod", "src", "target", "keep": game file to save first or None}]"""
        ops = []; wt = self._overwritten(wanted); seen = set()
        def keep(t):
            g = self.gmap.get(t.lower()); return g if g and not g.owners and not g.stock else None
        def original(t):                                # the game's own copy is in its place now: save it before it is replaced
            g = self.gmap.get(t.lower()); return bool(g and g.stock and not g.owners)
        for m in self.mods:
            if m.id in wanted or self.status[m.id] == NOT: continue
            for _, t in m.files:
                if self.files[m.id][t] == "same" and t.lower() not in wt and t.lower() not in seen:
                    g = self.gmap.get(t.lower())
                    seen.add(t.lower()); ops.append({"op": "restore" if g and g.stock else "remove", "mod": m, "src": None, "target": t, "keep": keep(t), "original": False})
        for m in self.mods:
            if m.id not in wanted or m.blocked: continue
            for src, t in m.files:
                if self.files[m.id][t] != "same" and ("c", t.lower()) not in seen:
                    seen.add(("c", t.lower())); ops.append({"op": "copy", "mod": m, "src": src, "target": t, "keep": keep(t), "original": original(t)})
        return ops

def describe(info, limit=4):
    """a clash between two mods in words"""
    out = []
    if info["targets"]: out.append("both install a file named " + ", ".join(sorted({os.path.basename(t) for t in info["targets"]})) + " (only one can be in the game)")
    if info["assets"]:
        names = sorted({os.path.splitext(a)[0] for a in info["assets"]}); show = [n.split("/Content/", 1)[-1] for n in names[:limit]]
        out.append("both change %d game asset%s: %s%s" % (len(names), "" if len(names) == 1 else "s", ", ".join(show), " ..." if len(names) > limit else ""))
    return "; ".join(out)

# ---------------------------------------------------------------- changing the game folder
def _unique(path):
    if not os.path.exists(path): return path
    base, ext = os.path.splitext(path); i = 2
    while os.path.exists("%s (%d)%s" % (base, i, ext)): i += 1
    return "%s (%d)%s" % (base, i, ext)

def _copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True); tmp = dst + ".rmm-tmp"
    try: shutil.copyfile(src, tmp); shutil.copystat(src, tmp); os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass

def apply(ops, install, lib, progress=None):
    """carries out a plan. -> (number of steps done, [error texts], folder in the library that received kept game files or None)"""
    done = 0; errors = []; kept = None; unsubscribed = []
    for i, o in enumerate(ops):
        dst = real_path(install, o["target"]); item = workshop_item(o["target"])
        if progress: progress({"copy": "Installing ", "restore": "Putting back the game's "}.get(o["op"], "Removing ") + os.path.basename(o["target"]), i / max(1, len(ops)))
        if dst is None:
            errors.append("%s: Rivals 2 is not in a Steam library folder, so its Steam Workshop folder is unknown" % os.path.basename(o["target"])); continue
        if item and o["op"] == "copy" and not os.path.isdir(item_folder(install, item)):     # never make a Workshop item's folder: Steam owns it
            if item not in unsubscribed: unsubscribed.append(item)
            continue
        try:
            if o["keep"] is not None and os.path.exists(dst):
                if kept is None: kept = _unique(os.path.join(lib, KEPT, time.strftime("%Y-%m-%d %H%M")))
                _copy(dst, os.path.join(kept, *o["target"].split("/")))
            if o["op"] == "copy":
                if o.get("original") and os.path.exists(dst):
                    try: _copy(dst, original_copy(o["target"]))
                    except OSError as e:
                        errors.append("%s: not replaced, because the game's own copy could not be saved in %s (%s)" % (os.path.basename(o["target"]), ORIGINALS, e.strerror or e)); continue
                _copy(o["src"], dst)
            elif o["op"] == "restore":
                if not os.path.isfile(original_copy(o["target"])): errors.append(_no_original(o["target"])); continue
                _copy(original_copy(o["target"]), dst)
            elif os.path.exists(dst): os.remove(dst)
            done += 1
        except PermissionError: errors.append("%s: the file is in use or protected (close Rivals 2 and try again)" % os.path.basename(o["target"]))
        except OSError as e: errors.append("%s: %s" % (os.path.basename(o["target"]), e.strerror or e))
    for item in unsubscribed:
        errors.append("The sound banks for Steam Workshop item %s were not installed: you are not subscribed to it. Subscribe to it in Steam "
                      "(https://steamcommunity.com/sharedfiles/filedetails/?id=%s), wait for the download, then press Apply changes again." % (item, item))
    if progress: progress("Done", 1.0)
    return done, errors, kept

def _no_original(target):
    return ("%s: the game's own copy was not saved in %s, so it cannot be put back here. In Steam, use Properties > Installed Files > "
            "Verify integrity of game files to get it back." % (os.path.basename(target), ORIGINALS))

def remove_game_files(gfiles, lib):
    """removes mod files from the game (a game file of its own gets its saved original back); a file the library has no copy of is first
       saved into the library. -> (errors, kept folder or None)"""
    errors = []; kept = None
    for g in gfiles:
        try:
            if g.stock:
                if os.path.isfile(original_copy(g.rel)): _copy(original_copy(g.rel), g.path)
                else: errors.append(_no_original(g.rel))
                continue
            if not g.owners:
                if kept is None: kept = _unique(os.path.join(lib, KEPT, time.strftime("%Y-%m-%d %H%M")))
                _copy(g.path, os.path.join(kept, *g.rel.split("/")))
            os.remove(g.path)
        except PermissionError: errors.append("%s: the file is in use or protected (close Rivals 2 and try again)" % g.name)
        except OSError as e: errors.append("%s: %s" % (g.name, e.strerror or e))
    return errors, kept

def copy_game_to_library(gfiles, lib):
    """copies game files into the library, keeping the Rivals2/Content/... layout so a music pak stays with its bank files. -> (folder, errors)"""
    dest = os.path.join(lib, FROM_GAME); errors = []
    if any(os.path.exists(os.path.join(dest, *g.rel.split("/"))) for g in gfiles): dest = _unique(dest)
    for g in gfiles:
        try: _copy(g.path, os.path.join(dest, *g.rel.split("/")))
        except OSError as e: errors.append("%s: %s" % (g.name, e.strerror or e))
    return dest, errors

# ---------------------------------------------------------------- adding to the library
ARCHIVES = (".zip", ".7z", ".rar")
def _unzip(src, dest):
    with zipfile.ZipFile(src) as z:
        root = os.path.abspath(dest)
        for i in z.infolist():
            out = os.path.abspath(os.path.join(root, i.filename))
            if out != root and not out.startswith(root + os.sep): raise ValueError("the archive holds a file path that leads outside its folder")
        z.extractall(root)

def _unpack(p, dest):
    """unpacks a .zip / .7z / .rar file into the folder dest (raises ValueError / OSError / BadZipFile)"""
    if p.lower().endswith(".zip"): _unzip(p, dest); return
    win = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")       # Windows' own tar opens 7z and rar
    tar = win if os.name == "nt" and os.path.exists(win) else shutil.which("bsdtar") or shutil.which("tar")
    if not tar: raise ValueError("this computer has no tar program to open it; unpack it yourself and add it as a folder")
    r = subprocess.run([tar, "-xf", p, "-C", dest], capture_output=True, text=True, creationflags=0x08000000 if os.name == "nt" else 0)
    if r.returncode: raise ValueError("could not be unpacked (%s); unpack it yourself and add it as a folder" % (r.stderr.strip().splitlines() or ["unknown error"])[-1])

def only_folder(src):
    """the folder an unpacked archive really starts in: as long as src holds nothing but one sub-folder (other than a Rivals2 layout), that sub-folder"""
    while True:
        inside = os.listdir(src)
        if len(inside) == 1 and os.path.isdir(os.path.join(src, inside[0])) and inside[0].lower() != "rivals2": src = os.path.join(src, inside[0])
        else: return src

def add_to_library(lib, paths, progress=None):
    """copies files, folders and archives into the library. -> (list of what was added, [error texts])"""
    added = []; errors = []
    for n, p in enumerate(paths):
        name = os.path.basename(p.rstrip("/\\")); low = name.lower()
        if progress: progress("Adding " + name, n / max(1, len(paths)))
        try:
            if os.path.abspath(p).lower().startswith(os.path.abspath(lib).lower() + os.sep): errors.append(name + ": is already inside the library"); continue
            if os.path.isdir(p):
                dest = _unique(os.path.join(lib, name)); shutil.copytree(p, dest); added.append(os.path.basename(dest))
            elif low.endswith(ARCHIVES):
                dest = _unique(os.path.join(lib, os.path.splitext(name)[0])); os.makedirs(dest)
                try: _unpack(p, dest)
                except Exception:
                    shutil.rmtree(dest, ignore_errors=True); raise
                added.append(os.path.basename(dest))
            elif low.endswith(PAK_PARTS + (".bank",)):
                dest = os.path.join(lib, name)
                if os.path.exists(dest) and os.path.getsize(dest) == os.path.getsize(p) and Hashes().same(dest, p): errors.append(name + ": the library already has this file"); continue
                dest = _unique(dest); _copy(p, dest); added.append(os.path.basename(dest))
            else: errors.append(name + ": not a mod file (expected .pak, .bank, a folder or an archive)")
        except (OSError, ValueError, zipfile.BadZipFile) as e: errors.append("%s: %s" % (name, e))
    if progress: progress("Done", 1.0)
    return added, errors

def add_music_build(lib, source, name, progress=None):
    """copies the mod files (pak + sound banks) of a Rivals 2 Stage Music Tool build into <library>/<name>, keeping their layout.
       source = the build's folder, or a compressed file (.zip / .7z / .rar) of it.  -> ([name] or [], [error texts]) like add_to_library"""
    name = clean_name(name or ""); src = os.path.abspath(source); shown = os.path.basename(src.rstrip("/\\")) or src; tmp = None
    if not name: return [], ["Give the music build a name: it becomes its folder in the library."]
    dest = os.path.join(lib, name)
    if os.path.exists(dest): return [], ['The library already has a folder named "%s". Choose another name.' % name]
    if os.path.isfile(src):
        if not src.lower().endswith(ARCHIVES): return [], [shown + ": is not a folder or a compressed file (.zip, .7z, .rar)"]
        try:
            os.makedirs(os.path.join(lib, META), exist_ok=True); tmp = tempfile.mkdtemp(prefix="unpack-", dir=os.path.join(lib, META))
            if progress: progress("Unpacking " + shown, 0.0)
            _unpack(src, tmp)
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            if tmp: shutil.rmtree(tmp, ignore_errors=True)
            return [], ["%s: %s" % (shown, e)]
        src = only_folder(tmp)                      # an archive that holds the build inside one folder: that folder is the build
    elif not os.path.isdir(src): return [], [shown + ": is not a folder"]
    elif (src.lower() + os.sep).startswith(os.path.abspath(lib).lower() + os.sep): return [], [shown + ": is already inside the library"]
    try:
        if os.path.isdir(os.path.join(src, "Rivals2", "Binaries")) or os.path.isdir(os.path.join(src, "Engine")):
            return [], [shown + ': is a game folder, not a music build. Music that is already in the game can be copied from the "In the game" tab.']
        files = []
        for r, dirs, fs in os.walk(src):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            files += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith(PAK_PARTS + (".bank",))]
        music = [f for f in files if f.lower().endswith(".pak") and any("/fmod/" in a for a in pak_assets(f)[0])]
        if not music or not any(f.lower().endswith(".bank") for f in files):
            return [], [shown + ': does not look like a music build (a pak with the music events plus its .bank files, as the Rivals 2 Stage Music Tool\'s "Build to folder..." makes them)']
        try:
            for n, f in enumerate(files):
                if progress: progress("Adding " + os.path.basename(f), n / len(files))
                _copy(f, os.path.join(dest, os.path.relpath(f, src)))
        except OSError as e:
            shutil.rmtree(dest, ignore_errors=True); return [], ["%s: %s" % (shown, e.strerror or e)]
        if progress: progress("Done", 1.0)
        return [name], []
    finally:
        if tmp: shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- renaming and deleting in the library
def moved_id(mid, old, new):
    """a mod id (path inside the library) after the folder `old` became `new`"""
    return new + mid[len(old):] if mid == old or mid.startswith(old + "/") else mid

def rename_folder(lib, group, new, hashes=None):
    """renames a folder of the library (a group of the list); presets that name its mods follow.  -> (new group, None) or (None, error text)"""
    group = (group or "").strip("/"); new = clean_name(new or "")
    if not group: return None, "The library folder itself is not renamed here: only the folders inside it."
    if not new: return None, "Give the folder a name."
    parent, old = os.path.split(group); ng = (parent + "/" if parent else "") + new
    if new == old: return group, None
    src = os.path.join(lib, *group.split("/")); dst = os.path.join(lib, *ng.split("/"))
    if not os.path.isdir(src): return None, "The folder no longer exists. Press Refresh."
    if os.path.exists(dst) and os.path.normcase(src) != os.path.normcase(dst): return None, 'There already is a folder named "%s" in that place. Choose another name.' % new
    try: os.rename(src, dst)
    except PermissionError: return None, "The folder is in use (a file of it is open in another program). Close that and try again."
    except OSError as e: return None, "The folder could not be renamed: %s" % (e.strerror or e)
    if hashes: hashes.moved(src, dst)
    for n in list_presets(lib):
        try:
            ids = load_preset(lib, n); now = [moved_id(i, group, ng) for i in ids]
            if now != ids: save_preset(lib, n, now)
        except (OSError, ValueError): pass
    return ng, None

def _recycle(path):
    """moves a file or folder to the Windows Recycle Bin"""
    import ctypes
    from ctypes import wintypes
    class OP(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_uint16),
                    ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    buf = ctypes.create_unicode_buffer(os.path.abspath(path) + "\0")          # the list of names ends with two zeros
    op = OP(None, 3, ctypes.addressof(buf), None, 0x0040 | 0x0010 | 0x0004 | 0x0400, False, None, None)        # delete; allow undo, no questions, no window, no error window
    r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if r or op.fAnyOperationsAborted or os.path.exists(path): raise OSError("could not be moved to the Recycle Bin (error %d)" % r)

def _erase(path):
    shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)

def delete_mods(lib, mods, recycle=True, progress=None):
    """removes mods from the library: their own files (pak parts, sound banks), to the Recycle Bin where there is one. A folder of theirs that is left
       without any mod file goes as a whole, with whatever else it held (a readme, pictures).  -> (number of mods removed, [error texts])"""
    lib = os.path.abspath(lib); rm = _recycle if recycle and os.name == "nt" else _erase; errors = []
    files = {os.path.normcase(os.path.abspath(s)): os.path.abspath(s) for m in mods for s, _ in m.files if os.path.exists(s)}
    def under(folder, path): return (os.path.normcase(path) + os.sep).startswith(os.path.normcase(folder) + os.sep)
    whole = []
    for g in sorted({m.group for m in mods if m.group}, key=len):
        d = os.path.join(lib, *g.split("/"))
        if not os.path.isdir(d) or any(under(w, d) for w in whole): continue
        inside = [os.path.join(r, f) for r, _, fs in os.walk(d) for f in fs if f.lower().endswith(PAK_PARTS + (".bank",))]
        if all(os.path.normcase(f) in files for f in inside): whole.append(d)
    todo = whole + [f for f in files.values() if not any(under(w, f) for w in whole)]
    for n, p in enumerate(todo):
        if progress: progress("Deleting " + os.path.basename(p), n / max(1, len(todo)))
        try: rm(p)
        except PermissionError: errors.append("%s: the file is in use or protected" % os.path.basename(p))
        except OSError as e: errors.append("%s: %s" % (os.path.basename(p), e.strerror or e))
        d = os.path.dirname(p)
        while under(lib, d) and os.path.normcase(d) != os.path.normcase(lib):          # folders left empty go too
            try: os.rmdir(d)
            except OSError: break
            d = os.path.dirname(d)
    if progress: progress("Done", 1.0)
    return sum(1 for m in mods if not any(os.path.exists(s) for s, _ in m.files)), errors

# ---------------------------------------------------------------- presets (named sets of library mods, kept inside the library)
def _preset_dir(lib): return os.path.join(lib, META, "presets")
def clean_name(name): return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name).strip(" .")[:80]
def list_presets(lib):
    try: return sorted((f[:-5] for f in os.listdir(_preset_dir(lib)) if f.lower().endswith(".json")), key=str.lower)
    except OSError: return []
def load_preset(lib, name):
    """-> list of mod ids (paths inside the library)"""
    d = json.load(open(os.path.join(_preset_dir(lib), name + ".json"), encoding="utf8"))
    return [str(x) for x in d.get("mods", [])]
def save_preset(lib, name, ids):
    os.makedirs(_preset_dir(lib), exist_ok=True); p = os.path.join(_preset_dir(lib), name + ".json")
    with open(p + ".tmp", "w", encoding="utf8") as f: json.dump({"mods": sorted(ids)}, f, indent=1)
    os.replace(p + ".tmp", p)
def delete_preset(lib, name):
    try: os.remove(os.path.join(_preset_dir(lib), name + ".json"))
    except OSError: pass
