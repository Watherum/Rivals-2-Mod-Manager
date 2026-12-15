"""Packs the Mod Manager into one exe for other users:  dist/Rivals 2 Mod Manager.exe      (python build_exe.py)
Inside the exe: the program, its icon and its logo picture (both made by make_logo.py). NOT inside: settings, so a fresh install has no game folder and no library set.
The exe keeps its settings in %APPDATA%/Rivals 2 Mod Manager; presets live inside the user's library folder."""
import os, sys, re, shutil, subprocess
H = os.path.dirname(os.path.abspath(__file__)); NAME = "Rivals 2 Mod Manager"; PUBLISHER = "Watherum"
# the version is set in ONE place: VERSION in mod_manager.py
VTXT = re.search(r'^VERSION = "(\d+(?:\.\d+){0,3})"', open(os.path.join(H, "mod_manager.py"), encoding="utf8").read(), re.M).group(1)
VERSION = tuple((list(map(int, VTXT.split("."))) + [0, 0, 0])[:4])
WORK = os.path.join(H, "build_exe_work"); DIST = os.path.join(H, os.environ.get("RMM_DIST", "dist"))      # RMM_DIST = another output folder (when the exe in dist/ is open)
os.chdir(H)
try: import PyInstaller
except ImportError: subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK)
vs = ".".join(map(str, VERSION)); strings = {"CompanyName": PUBLISHER, "FileDescription": NAME, "FileVersion": vs, "InternalName": NAME,
    "LegalCopyright": "(c) " + PUBLISHER, "OriginalFilename": NAME + ".exe", "ProductName": NAME, "ProductVersion": vs}
open(os.path.join(WORK, "version.txt"), "w", encoding="utf-8").write(
    "VSVersionInfo(ffi=FixedFileInfo(filevers=%r, prodvers=%r, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
    "  kids=[StringFileInfo([StringTable('040904B0', [%s])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n"
    % (VERSION, VERSION, ", ".join("StringStruct(%r, %r)" % kv for kv in strings.items())))
subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx", "--name", NAME,
    "--distpath", DIST, "--workpath", os.path.join(WORK, "work"), "--specpath", WORK, "--icon", os.path.join(H, "icon.ico"), "--version-file", os.path.join(WORK, "version.txt"),
    "--hidden-import", "modlib", "--hidden-import", "pakreader", "--hidden-import", "updater", "--hidden-import", "gamebanana", "--exclude-module", "PIL", "--exclude-module", "numpy", "--paths", H,
    "--add-data", os.path.join(H, "icon.ico") + os.pathsep + ".", "--add-data", os.path.join(H, "logo.png") + os.pathsep + ".", os.path.join(H, "mod_manager.py")])
exe = os.path.join(DIST, NAME + ".exe")
print("\nDONE  %s  version %s  (%.0f MB)" % (exe, VTXT, os.path.getsize(exe) / 1e6))
