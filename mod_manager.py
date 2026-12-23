"""Rivals 2 Mod Manager: keeps a library folder of mods, shows which of them are in the game, warns about mods that
   change the same game files, and installs / removes them. Start with:  python mod_manager.py"""
import os, sys, time, queue, threading
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, font as tkfont
import modlib as L, updater as U, gamebanana as GB

VERSION = "1.1.0"                         # raise this before every release; the release's tag on GitHub must be the same number (v1.0.0)
TITLE = "Rivals 2 Mod Manager Powered by Watherum"
NO_PRESET = "(no preset)"
HELP = """Getting started

1. Rivals 2 folder: press Detect (Steam), or Browse to the folder that contains "Rivals2".

2. Mod library folder: a folder named "Mod_Library" next to this program is made for you (Browse picks another,
   typing a new path creates it). Everything you put in it is offered here: .pak mods, whole mod packs
   (folders with a Rivals2\\Content\\... layout) and music mods built with the Rivals 2 Stage Music Tool.
   Add mods... copies them in: pak files, a folder of mods, or a music build (the folder its
   "Build to folder..." made, or a compressed file of it), which you give a name. It also downloads
   mods from GameBanana: paste the link of the mod's page.
   Rename folder... renames the folder picked in the list. Delete mods... starts delete mode:
   tick the mods to delete from the library, then press Delete selected.

3. Tick the mods you want in the game and press Apply changes. Unticked mods are removed from the game;
   they always stay in the library.

Mods that are already in your game but not in the library are listed on the "In the game" tab,
where you can copy them into the library."""

def human(n):
    for u in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or u == "GB": return ("%d %s" if u == "bytes" else "%.1f %s") % (n, u)
        n /= 1024

# colours of the two looks (the widgets themselves are the same in both)
THEMES = {
    "light": dict(bg="#eeedf5", panel="#f6f5fa", field="#ffffff", fg="#1c1b29", dim="#5f5c75", red="#c62828", green="#1b7a2f", orange="#b25c00", grey="#8c8aa0",
                  accent="#5a4bc4", box="#7a7791", tick="#ffffff", button="#dddbea", hover="#cdc9ea", border="#b3b0c8", sel="#5a4bc4", selfg="#ffffff", thumb="#dddbea", thumbhi="#cdc9ea", heading="#dddbea"),
    # the neutral greys and the blue of the Rivals 2 Graphic Generator
    "dark": dict(bg="#1c1c1c", panel="#2b2b2b", field="#3b3b3b", fg="#ffffff", dim="#a6a6a6", red="#ff8a82", green="#6fd68a", orange="#f0a653", grey="#999999",
                 accent="#2d8cff", box="#7a7a7a", tick="#ffffff", button="#3b3b3b", hover="#474747", border="#4a4a4a", sel="#0078d4", selfg="#ffffff", thumb="#4a4a4a", thumbhi="#5a5a5a", heading="#2b2b2b"),
}

def system_theme():
    """dark when Windows is set to dark apps, else light"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except Exception: return "light"

def dark_title_bar(root, on):
    try:
        import ctypes
        root.update_idletasks(); h = ctypes.windll.user32.GetParent(root.winfo_id()); v = ctypes.c_int(1 if on else 0)
        for attr in (20, 19):                               # 20 = dark title bar (19 on older Windows 10)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(h, attr, ctypes.byref(v), 4) == 0: break
        ctypes.windll.user32.SetWindowPos(h, 0, 0, 0, 0, 0, 0x0027)        # frame changed: redraw the title bar now
    except Exception: pass

def box_image(kind, c):
    im = tk.PhotoImage(width=16, height=16)
    edge, fill = (c["accent"], c["accent"]) if kind == "on" else (c["box"], c["field"]) if kind == "off" else (c["accent"], c["field"])
    im.put(edge, to=(1, 1, 15, 15)); im.put(fill, to=(2, 2, 14, 14))
    if kind == "on":
        for x, y in ((4, 7), (5, 8), (6, 9), (7, 8), (8, 7), (9, 6), (10, 5), (11, 4)): im.put(c["tick"], to=(x, y, x + 1, y + 3))
    if kind == "some": im.put(c["accent"], to=(4, 7, 12, 9))
    return im

class Alerts:
    """the program's own message windows, used in place of Windows' fixed-size ones: they follow the theme, can be resized, and a long text scrolls,
       so a list of changes is always shown whole. Same calls as tkinter.messagebox: showinfo / showwarning / showerror / askyesno(title, text)"""
    app = None; LINES = 24                    # the App that owns the windows; the tallest a window opens (more text scrolls, and the window can be made larger)
    def showinfo(self, title, text, parent=None, **k): self.show("info", title, text, parent)
    def showwarning(self, title, text, parent=None, **k): self.show("warning", title, text, parent)
    def showerror(self, title, text, parent=None, **k): self.show("error", title, text, parent)
    def askyesno(self, title, text, parent=None, icon="question", **k): return self.show(icon, title, text, parent, True)

    def show(self, kind, title, text, parent=None, ask=False):
        """opens the window and waits for the answer -> True for Yes / OK"""
        app = self.app; c = THEMES[app.theme]; parent = parent or app.root; held = parent.grab_current(); answer = [False]
        w = tk.Toplevel(parent); w.withdraw(); w.title(title); w.transient(parent); w.configure(bg=c["bg"]); w.minsize(340, 130)
        f = ttk.Frame(w, padding=(16, 14, 16, 12)); f.pack(fill="both", expand=True); f.columnconfigure(1, weight=1); f.rowconfigure(0, weight=1)
        tk.Label(f, bitmap=kind, bg=c["bg"], fg={"warning": c["orange"], "error": c["red"]}.get(kind, c["accent"])).grid(row=0, column=0, sticky="n", padx=(0, 14), pady=(2, 0))
        fn = tkfont.Font(family="Segoe UI", size=9); cols = min(78, max(44, max(len(l) for l in text.split("\n")) + 2)); wide = cols * fn.measure("0") - 4
        n = sum(max(1, -(-(fn.measure(l) * 11 // 10) // wide)) for l in text.split("\n"))         # lines on screen, wrapped ones counted (a little generously)
        t = tk.Text(f, width=cols, height=max(2, min(n, self.LINES)), wrap="word", font=fn, relief="flat", borderwidth=0, highlightthickness=0,
                    background=c["bg"], foreground=c["fg"], selectbackground=c["sel"], selectforeground=c["selfg"], cursor="arrow")
        t.grid(row=0, column=1, sticky="nsew"); t.insert("1.0", text); t.configure(state="disabled"); sb = ttk.Scrollbar(f, command=t.yview)
        def scrolled(a, b):                   # the scroll bar appears once the text does not fit, and then stays
            sb.set(a, b)
            if (float(a) > 0 or float(b) < 1) and not sb.winfo_manager(): sb.grid(row=0, column=2, sticky="ns", padx=(8, 0))
        def close(v):
            answer[0] = v
            try: w.grab_release()
            except tk.TclError: pass
            w.destroy()
        b = ttk.Frame(f); b.grid(row=1, column=0, columnspan=3, sticky="e", pady=(14, 0))
        if ask:
            first = ttk.Button(b, text="Yes", command=lambda: close(True)); ttk.Button(b, text="No", command=lambda: close(False)).pack(side="right"); first.pack(side="right", padx=6)
            w.bind("<y>", lambda _: close(True)); w.bind("<n>", lambda _: close(False))
        else: first = ttk.Button(b, text="OK", command=lambda: close(True)); first.pack(side="right")
        w.bind("<Return>", lambda _: w.focus_get().invoke() if isinstance(w.focus_get(), ttk.Button) else close(True)); w.bind("<Escape>", lambda _: close(not ask)); w.protocol("WM_DELETE_WINDOW", lambda: close(not ask))
        if n > self.LINES: sb.grid(row=0, column=2, sticky="ns", padx=(8, 0))
        dark_title_bar(w, app.theme == "dark"); w.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - w.winfo_reqwidth()) // 2; y = parent.winfo_rooty() + (parent.winfo_height() - w.winfo_reqheight()) // 3
        w.geometry("+%d+%d" % (max(0, x), max(0, y))); w.deiconify(); w.update(); t.configure(yscrollcommand=scrolled); scrolled(*t.yview())       # only now does the text know its size
        try: w.grab_set()
        except tk.TclError: pass
        first.focus_set(); self.win = w; parent.wait_window(w); self.win = None
        try:
            if held and held.winfo_exists(): held.grab_set()            # e.g. the Add mods window, when the message came from it
        except tk.TclError: pass
        return answer[0]

box = Alerts()

class App:
    def __init__(self, root, sync=False):
        self.root = root; self.sync = sync; Alerts.app = self; self.S = L.load_settings(); self.hashes = L.Hashes(os.path.join(L.data_dir(), "cache.json"))
        if not self.S["library_dir"]:                       # first start: a library folder next to the program, made right away
            try: os.makedirs(L.default_library(), exist_ok=True); self.S["library_dir"] = L.default_library(); L.save_settings(self.S)
            except OSError: pass                            # e.g. the exe lies in a protected folder: the user picks one
        self.mods = []; self.state = None; self.wanted = set(); self.busy = False; self.q = queue.Queue(); self.add_dialog = None; self.del_mode = False; self.marked = set(); self.update_dialog = None; self.progress = None
        self.opened = set(); self.filtered = False          # folders of the library list the user opened (all start closed); filtered = the list was last filled for a search
        root.title(TITLE); root.geometry("1180x720"); root.minsize(900, 520)
        self.theme = self.S.get("theme") if self.S.get("theme") in THEMES else system_theme()
        self.style = ttk.Style(); self.img = {}; self.rows = {}
        try: self.logo = tk.PhotoImage(file=os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "logo.png"))
        except Exception: self.logo = None
        self._build(); self.apply_theme(); root.protocol("WM_DELETE_WINDOW", self.close)
        if not sync: root.after(60, self._poll)
        self.refresh()
        if U.FROZEN and not sync:              # the exe: tidy up after an update, and look for a newer version (silent unless there is one)
            threading.Thread(target=U.clean_update_files, daemon=True).start(); root.after(1500, lambda: self.check_updates(False))

    # ------------------------------------------------------------ look
    def apply_theme(self):
        """colours every widget for self.theme: both looks draw the same widgets ('clam'), only the colours differ"""
        c = THEMES[self.theme]; s = self.style; dark = self.theme == "dark"
        s.theme_use("clam")
        s.configure(".", background=c["bg"], foreground=c["fg"], fieldbackground=c["field"], bordercolor=c["border"], darkcolor=c["bg"], lightcolor=c["bg"],
                    troughcolor=c["panel"], selectbackground=c["sel"], selectforeground=c["selfg"], insertcolor=c["fg"], focuscolor=c["accent"], arrowcolor=c["fg"])
        s.configure("TButton", background=c["button"], darkcolor=c["button"], lightcolor=c["button"], padding=(10, 3))
        s.map("TButton", background=[("disabled", c["bg"]), ("pressed", c["sel"]), ("active", c["hover"])], darkcolor=[("disabled", c["bg"]), ("pressed", c["sel"]), ("active", c["hover"])],
              lightcolor=[("disabled", c["bg"]), ("pressed", c["sel"]), ("active", c["hover"])], foreground=[("disabled", c["grey"]), ("pressed", c["selfg"])])
        s.configure("TEntry", fieldbackground=c["field"], darkcolor=c["field"], lightcolor=c["field"]); s.map("TEntry", bordercolor=[("focus", c["accent"])], lightcolor=[("focus", c["field"])])
        s.configure("TCombobox", fieldbackground=c["field"], background=c["button"], darkcolor=c["field"], lightcolor=c["field"])
        s.map("TCombobox", fieldbackground=[("readonly", c["field"])], foreground=[("readonly", c["fg"])], selectbackground=[("readonly", c["field"])], selectforeground=[("readonly", c["fg"])], background=[("active", c["hover"])])
        s.configure("TCheckbutton", indicatorbackground=c["field"], indicatorforeground=c["accent"], upperbordercolor=c["box"], lowerbordercolor=c["box"])
        s.map("TCheckbutton", background=[("active", c["bg"])], indicatorbackground=[("pressed", c["hover"]), ("active", c["field"])])
        s.configure("TRadiobutton", indicatorbackground=c["field"], indicatorforeground=c["accent"], upperbordercolor=c["box"], lowerbordercolor=c["box"])
        s.map("TRadiobutton", background=[("active", c["bg"])], indicatorbackground=[("pressed", c["hover"]), ("active", c["field"])])
        s.configure("Treeview", background=c["field"], fieldbackground=c["field"], foreground=c["fg"], darkcolor=c["field"], lightcolor=c["field"])
        s.map("Treeview", background=[("selected", c["sel"])], foreground=[("selected", c["selfg"])])
        s.configure("Treeview.Heading", background=c["heading"], foreground=c["fg"], darkcolor=c["heading"], lightcolor=c["heading"], relief="flat", padding=(4, 3)); s.map("Treeview.Heading", background=[("active", c["hover"])])
        s.configure("TNotebook", background=c["bg"], darkcolor=c["bg"], lightcolor=c["bg"], tabmargins=(2, 4, 2, 0))
        s.configure("TNotebook.Tab", background=c["bg"], foreground=c["dim"], darkcolor=c["bg"], lightcolor=c["bg"], padding=(8, 4))
        s.map("TNotebook.Tab", background=[("selected", c["panel"]), ("active", c["button"])], foreground=[("selected", c["fg"])], lightcolor=[("selected", c["panel"])], darkcolor=[("selected", c["panel"])])
        s.configure("TScrollbar", background=c["thumb"], troughcolor=c["panel"], darkcolor=c["thumb"], lightcolor=c["thumb"], bordercolor=c["panel"]); s.map("TScrollbar", background=[("disabled", c["panel"]), ("active", c["thumbhi"])])
        s.configure("Horizontal.TProgressbar", background=c["accent"], darkcolor=c["accent"], lightcolor=c["accent"], troughcolor=c["panel"], bordercolor=c["border"])
        s.configure("Sash", sashthickness=6)
        s.configure("Treeview", rowheight=22); s.configure("Dim.TLabel", foreground=c["dim"]); s.configure("Warn.TLabel", foreground=c["red"], font=("Segoe UI", 9, "bold")); s.configure("Bad.TLabel", foreground=c["red"])
        self.root.configure(bg=c["bg"])
        for t in (self.tree, self.gtree):
            t.tag_configure("clash", foreground=c["red"]); t.tag_configure("add", foreground=c["green"]); t.tag_configure("del", foreground=c["orange"]); t.tag_configure("bad", foreground=c["grey"]); t.tag_configure("unknown", foreground=c["orange"])
        self.info.configure(background=c["panel"], foreground=c["fg"], insertbackground=c["fg"], selectbackground=c["sel"], selectforeground=c["selfg"])
        self.info.tag_configure("red", foreground=c["red"]); self.info.tag_configure("dim", foreground=c["dim"])
        try: self.root.tk.eval("[ttk::combobox::PopdownWindow %s].f.l configure -background %s -foreground %s -selectbackground %s -selectforeground %s"
                               % (self.c_preset, c["field"], c["fg"], c["sel"], c["selfg"]))       # the preset drop-down list
        except tk.TclError: pass
        for k in ("on", "off", "some"): self.img[k] = box_image(k, c)
        self.update_rows(); dark_title_bar(self.root, dark)
        for d in (self.add_dialog, self.update_dialog):
            if d and d.win.winfo_exists(): d.colour()

    def toggle_theme(self):
        self.theme = "dark" if self.v_dark.get() else "light"; self.S["theme"] = self.theme; L.save_settings(self.S); self.apply_theme()

    # ------------------------------------------------------------ window
    def _build(self):
        r = self.root; top = ttk.Frame(r, padding=(10, 8, 10, 4)); top.pack(fill="x")
        if self.logo: ttk.Label(top, image=self.logo).pack(side="left", padx=(0, 14))
        top = ttk.Frame(top); top.pack(side="left", fill="x", expand=True); top.columnconfigure(1, weight=1)
        self.v_install = tk.StringVar(value=self.S["install_dir"]); self.v_lib = tk.StringVar(value=self.S["library_dir"])
        ttk.Label(top, text="Rivals 2 folder").grid(row=0, column=0, sticky="w", padx=(0, 8))
        e = ttk.Entry(top, textvariable=self.v_install); e.grid(row=0, column=1, sticky="ew"); e.bind("<Return>", lambda _: self.set_install(self.v_install.get())); e.bind("<FocusOut>", lambda _: self.set_install(self.v_install.get()))
        ttk.Button(top, text="Detect", command=self.detect).grid(row=0, column=2, padx=(6, 0)); ttk.Button(top, text="Browse...", command=self.browse_install).grid(row=0, column=3, padx=(6, 0))
        ttk.Label(top, text="Mod library folder").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        e = ttk.Entry(top, textvariable=self.v_lib); e.grid(row=1, column=1, sticky="ew", pady=(6, 0)); e.bind("<Return>", lambda _: self.set_library(self.v_lib.get())); e.bind("<FocusOut>", lambda _: self.set_library(self.v_lib.get()))
        ttk.Button(top, text="Open", command=lambda: self.open_folder(self.S["library_dir"])).grid(row=1, column=2, padx=(6, 0), pady=(6, 0)); ttk.Button(top, text="Browse...", command=self.browse_library).grid(row=1, column=3, padx=(6, 0), pady=(6, 0))
        ttk.Button(top, text="Open the game's mods folder", command=lambda: self.open_folder(os.path.join(self.S["install_dir"], *L.MODS_DIR.split("/")) if self.S["install_dir"] else "")).grid(row=0, column=4, padx=(14, 0), sticky="ew")
        ttk.Button(top, text="Refresh", command=self.refresh).grid(row=1, column=4, padx=(14, 0), pady=(6, 0), sticky="ew")

        bottom = ttk.Frame(r, padding=(10, 4, 10, 8)); bottom.pack(fill="x", side="bottom")
        self.v_dark = tk.BooleanVar(value=self.theme == "dark"); ttk.Checkbutton(bottom, text="Dark mode", variable=self.v_dark, command=self.toggle_theme).pack(side="left", padx=(0, 12))
        ttk.Label(bottom, text="Version " + VERSION, style="Dim.TLabel").pack(side="left", padx=(0, 6))
        self.b_update = ttk.Button(bottom, text="Check for updates", command=self.check_updates); self.b_update.pack(side="left", padx=(0, 12))
        self.v_sum = tk.StringVar(); ttk.Label(bottom, textvariable=self.v_sum).pack(side="left")
        self.b_apply = ttk.Button(bottom, text="Apply changes", command=self.apply); self.b_apply.pack(side="right")
        self.bar = ttk.Progressbar(bottom, length=220, maximum=1.0); self.bar.pack(side="right", padx=10)
        self.v_step = tk.StringVar(); ttk.Label(bottom, textvariable=self.v_step, style="Dim.TLabel").pack(side="right")

        self.nb = ttk.Notebook(r); self.nb.pack(fill="both", expand=True, padx=10, pady=4)
        lib = ttk.Frame(self.nb, padding=6); self.nb.add(lib, text="  Library  "); gam = ttk.Frame(self.nb, padding=6); self.nb.add(gam, text="  In the game  ")

        bar = self.bar_top = ttk.Frame(lib); bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Preset").pack(side="left"); self.v_preset = tk.StringVar(value=NO_PRESET)
        self.c_preset = ttk.Combobox(bar, textvariable=self.v_preset, state="readonly", width=28); self.c_preset.pack(side="left", padx=6); self.c_preset.bind("<<ComboboxSelected>>", lambda _: self.pick_preset())
        self.normal_only = [ttk.Button(bar, text="Save preset", command=self.save_preset), ttk.Button(bar, text="Save as new...", command=self.save_preset_as), ttk.Button(bar, text="Delete preset", command=self.delete_preset),
                            ttk.Button(bar, text="Add mods...", command=self.open_add), ttk.Button(bar, text="Delete mods...", command=self.enter_delete)]       # off while in delete mode
        self.normal_only[0].pack(side="left"); self.normal_only[1].pack(side="left", padx=4); self.normal_only[2].pack(side="left"); self.normal_only[3].pack(side="right"); self.normal_only[4].pack(side="right", padx=(0, 4))
        self.v_find = tk.StringVar(); self.v_find.trace_add("write", lambda *_: self.fill_tree())
        ttk.Entry(bar, textvariable=self.v_find, width=22).pack(side="right", padx=(4, 12)); ttk.Label(bar, text="Search").pack(side="right")

        self.dbar = ttk.Frame(lib)             # shown above the list while in delete mode, when the bottom row is hidden (see enter_delete)
        ttk.Label(self.dbar, text="Delete mode", style="Warn.TLabel").pack(side="left"); ttk.Label(self.dbar, text="Tick the mods to delete from the library, then press Delete selected. Nothing is deleted before that.").pack(side="left", padx=10)
        ttk.Button(self.dbar, text="Cancel", command=self.leave_delete).pack(side="right"); self.b_delete = ttk.Button(self.dbar, text="Delete selected", command=self.delete_selected); self.b_delete.pack(side="right", padx=6)
        sel = self.sel_row = ttk.Frame(lib); sel.pack(fill="x", side="bottom", pady=(6, 0))
        ttk.Button(sel, text="Select none", command=lambda: self.set_wanted(set())).pack(side="left"); ttk.Button(sel, text="Select what is in the game", command=lambda: self.set_wanted(self.state.installed_ids() if self.state else set())).pack(side="left", padx=4)
        ttk.Label(sel, text="Ticked = wanted in the game. Nothing changes until you press Apply changes.", style="Dim.TLabel").pack(side="left", padx=10)

        pw = self.pw = ttk.PanedWindow(lib, orient="horizontal"); pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw); pw.add(left, weight=3); right = ttk.Frame(pw); pw.add(right, weight=2)
        fold = ttk.Frame(left); fold.pack(fill="x", side="top", pady=(0, 4))
        ttk.Button(fold, text="Collapse all", command=lambda: self.open_all(False)).pack(side="left"); ttk.Button(fold, text="Expand all", command=lambda: self.open_all(True)).pack(side="left", padx=4)
        ttk.Button(fold, text="Rename folder...", command=self.rename_folder).pack(side="left", padx=(8, 0))
        self.tree = ttk.Treeview(left, columns=("status", "clash", "size"), selectmode="browse")
        for c, t, w, a in (("#0", "Mod", 330, "w"), ("status", "Status", 190, "w"), ("clash", "Conflicts with", 190, "w"), ("size", "Size", 70, "e")):
            self.tree.heading(c, text=t, anchor=a); self.tree.column(c, width=w, anchor=a, stretch=c in ("#0", "clash"))
        sb = ttk.Scrollbar(left, command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("group", font=("Segoe UI", 9, "bold"))
        self.tree.bind("<Button-1>", self.click); self.tree.bind("<Double-1>", self.double); self.tree.bind("<space>", lambda _: self.toggle(self.tree.focus())); self.tree.bind("<<TreeviewSelect>>", lambda _: self.show_details()); self.tree.bind("<F2>", lambda _: self.rename_folder())
        self.info = tk.Text(right, wrap="word", width=40, relief="flat", highlightthickness=0, padx=10, pady=8, font=("Segoe UI", 9)); self.info.pack(fill="both", expand=True, padx=(6, 0))
        self.info.tag_configure("h", font=("Segoe UI", 11, "bold")); self.info.tag_configure("b", font=("Segoe UI", 9, "bold"))

        gbar = ttk.Frame(gam); gbar.pack(fill="x", side="bottom", pady=(6, 0))
        ttk.Button(gbar, text="Copy to library", command=self.game_to_library).pack(side="left"); ttk.Button(gbar, text="Remove from game", command=self.game_remove).pack(side="left", padx=4)
        self.v_game = tk.StringVar(); ttk.Label(gbar, textvariable=self.v_game, style="Dim.TLabel").pack(side="left", padx=10)
        self.gtree = ttk.Treeview(gam, columns=("file", "where", "size", "date", "mod", "clash"), show="headings", selectmode="extended")
        for c, t, w, a in (("file", "File", 280, "w"), ("where", "Folder in the game", 130, "w"), ("size", "Size", 80, "e"), ("date", "Changed", 120, "w"), ("mod", "Library mod", 330, "w"), ("clash", "Conflicts with", 150, "w")):
            self.gtree.heading(c, text=t, anchor=a); self.gtree.column(c, width=w, anchor=a, stretch=c in ("mod", "clash"))
        gsb = ttk.Scrollbar(gam, command=self.gtree.yview); self.gtree.configure(yscrollcommand=gsb.set); gsb.pack(side="right", fill="y"); self.gtree.pack(fill="both", expand=True)

    # ------------------------------------------------------------ background work
    def run(self, work, done):
        """work(progress) runs off the window's thread; done(result) runs on it"""
        if self.busy: return False
        self.busy = True; self.b_apply.state(["disabled"])
        prog = lambda text, frac: self.q.put(("p", text, frac))
        def job():
            try: res = work(prog)
            except Exception as e: res = e
            self.q.put(("d", done, res))
        if self.sync: job(); self._drain()
        else: threading.Thread(target=job, daemon=True).start()
        return True

    def _drain(self):
        while True:
            try: m = self.q.get_nowait()
            except queue.Empty: return
            if m[0] == "p":
                self.v_step.set(m[1]); self.bar["value"] = m[2]
                if self.progress: self.progress.set(m[1], m[2])
            elif m[0] == "c": m[1](m[2])
            else:
                self.busy = False; self.v_step.set(""); self.bar["value"] = 0
                if self.progress: self.progress.close()
                if isinstance(m[2], Exception): box.showerror(L.APP, "Something went wrong:\n\n%s" % m[2]); self.summary()
                else: m[1](m[2])

    def background(self, work, done):
        """like run, for work that touches no mods (the update check): the window stays usable meanwhile. done gets the result, or the exception"""
        def job():
            try: res = work()
            except Exception as e: res = e
            self.q.put(("c", done, res))
        if self.sync: job(); self._drain()
        else: threading.Thread(target=job, daemon=True).start()

    def _poll(self):
        self._drain(); self.root.after(60, self._poll)

    # ------------------------------------------------------------ loading
    def refresh(self, keep=None, then=None):
        """reads the library and the game again. keep = ids to keep ticked (default: what the game holds)"""
        inst = self.S["install_dir"]; lib = self.S["library_dir"]
        inst = inst if inst and os.path.isdir(os.path.join(inst, "Rivals2", "Content")) else ""; lib = lib if lib and os.path.isdir(lib) else ""
        def work(prog):
            stock = L.stock_files(inst or None)
            mods = L.scan_library(lib, stock, prog) if lib else []
            prog("Comparing with the game", 1.0)
            game = L.scan_game(inst, stock, [t for m in mods for _, t in m.files]) if inst else []
            st = L.State(mods, game, self.hashes); self.hashes.save()
            return mods, st
        def done(res):
            self.mods, self.state = res; ids = {m.id for m in self.mods}
            self.wanted = (set(keep) & ids) if keep is not None else self.state.installed_ids(); self.marked &= ids
            self.c_preset["values"] = [NO_PRESET] + (L.list_presets(lib) if lib else [])
            if keep is None: self.v_preset.set(self.matching_preset() or NO_PRESET)
            elif self.v_preset.get() not in self.c_preset["values"]: self.v_preset.set(NO_PRESET)
            self.fill_tree(); self.fill_game(); self.summary()
            if then: then()
        return self.run(work, done)

    def matching_preset(self):
        lib = self.S["library_dir"]; ids = {m.id for m in self.mods}; names = L.list_presets(lib) if lib and os.path.isdir(lib) else []
        for n in ([self.S.get("preset")] if self.S.get("preset") in names else []) + names:
            try:
                if set(L.load_preset(lib, n)) & ids == self.wanted and self.wanted: return n
            except Exception: pass
        return None

    # ------------------------------------------------------------ library list
    def shown(self):
        f = self.v_find.get().strip().lower()
        return [m for m in self.mods if not f or f in m.name.lower() or f in m.group.lower()]

    def note_open(self):
        """remembers which folders of the library list are open (not while a search shows them all open)"""
        if not self.filtered:
            for i in self.tree.get_children(): (self.opened.add if self.tree.item(i, "open") else self.opened.discard)(i)

    def fill_tree(self):
        """folders start closed and stay as the user left them; a search shows its hits with every folder open"""
        t = self.tree; self.note_open(); focus = t.focus(); find = self.filtered = bool(self.v_find.get().strip())
        t.delete(*t.get_children()); self.rows = {}
        for m in self.shown():
            g = "g:" + m.group
            if not t.exists(g): t.insert("", "end", iid=g, text=" " + (m.group or "Library folder"), open=find or g in self.opened, tags=("group",)); self.rows[g] = []
            t.insert(g, "end", iid=m.id, text=" " + m.name); self.rows[g].append(m)
        self.update_rows()
        if not find: self.opened &= set(t.get_children())
        if focus and t.exists(focus) and (not t.parent(focus) or t.item(t.parent(focus), "open")): t.selection_set(focus); t.focus(focus)
        elif focus and t.exists(focus): t.selection_set(t.parent(focus)); t.focus(t.parent(focus))       # the picked mod is hidden again: pick its folder
        else: self.show_details()

    def open_all(self, opened):
        """opens or closes every folder of the library list"""
        t = self.tree
        for g in t.get_children(): t.item(g, open=opened)
        if not opened and t.focus() and t.parent(t.focus()): g = t.parent(t.focus()); t.selection_set(g); t.focus(g)       # the picked mod is hidden now: pick its folder

    def row_status(self, m):
        w = m.id in self.wanted; s = self.state.status[m.id]; ok = bool(self.S["install_dir"]) and self.state.game is not None and self.have_game()
        if m.blocked: return "Not supported", "bad"
        if not ok: return ("Selected" if w else ""), ""
        if w: return {L.INSTALLED: ("Installed", ""), L.NOT: ("Will be installed", "add"), L.PARTLY: ("Partly installed: will be completed", "add"), L.DIFFERENT: ("Other version in game: will be replaced", "add")}[s]
        return ("", "") if s == L.NOT else ("Other version in the game", "") if s == L.DIFFERENT else ("Will be removed", "del")

    def have_game(self):
        i = self.S["install_dir"]; return bool(i) and os.path.isdir(os.path.join(i, "Rivals2", "Content"))

    def update_rows(self):
        if not self.state: return
        t = self.tree; con = self.state.conflicts(self.wanted)
        if self.del_mode:                  # the boxes show what is marked for deleting, not what is wanted in the game
            for g, mods in self.rows.items():
                n = sum(m.id in self.marked for m in mods)
                t.item(g, image=self.img["on" if n == len(mods) else "some" if n else "off"], values=("%d of %d to delete" % (n, len(mods)), "", human(sum(m.size for m in mods))))
                for m in mods:
                    on = m.id in self.marked; here = self.have_game() and self.state.status[m.id] in (L.INSTALLED, L.PARTLY)
                    t.item(m.id, image=self.img["on" if on else "off"], values=(("Will be deleted" + (" (is in the game)" if here else "")) if on else "In the game" if here else "", "", human(m.size)), tags=("clash",) if on else ())
            self.summary(); self.show_details(); return
        for g, mods in self.rows.items():
            n = sum(m.id in self.wanted for m in mods)
            t.item(g, image=self.img["on" if n == len(mods) else "some" if n else "off"], values=("%d of %d selected" % (n, len(mods)), "", human(sum(m.size for m in mods))))
            for m in mods:
                text, tag = self.row_status(m); c = con.get(m.id, {})
                t.item(m.id, image=self.img["on" if m.id in self.wanted else "off"], values=(text, ", ".join(sorted(self.state.label(k).split(" (in the game")[0] for k in c)), human(m.size)),
                       tags=("clash",) if c else (tag,) if tag else ())
        self.summary(); self.show_details()

    def summary(self):
        if self.busy: return
        if not self.S["library_dir"] or not os.path.isdir(self.S["library_dir"]): self.v_sum.set("Choose a mod library folder to begin."); self.b_apply.state(["disabled"]); return
        if not self.state: return
        if self.del_mode:
            n = len(self.marked); self.v_sum.set("Delete mode   |   %d of %d mods selected to delete" % (n, len(self.mods))); self.b_apply.state(["disabled"]); self.b_delete.state(["!disabled"] if n else ["disabled"]); return
        ops = self.state.plan(self.wanted) if self.have_game() else []
        add = len({o["mod"].id for o in ops if o["op"] == "copy"}); rem = len({o["mod"].id for o in ops if o["op"] in ("remove", "restore")})
        con = self.state.conflicts(self.wanted); pairs = len({frozenset((a, b)) for a in con for b in con[a]})
        text = "%d of %d mods selected" % (len(self.wanted), len(self.mods))
        if not self.have_game(): text += "   |   Set the Rivals 2 folder to install"
        else: text += "   |   %d to install, %d to remove" % (add, rem)
        if pairs: text += "   |   %d conflict%s: resolve %s to apply" % (pairs, "" if pairs == 1 else "s", "it" if pairs == 1 else "them")
        self.v_sum.set(text); self.b_apply.state(["!disabled"] if ops else ["disabled"])

    def click(self, e):
        row = self.tree.identify_row(e.y)
        if row and "image" in self.tree.identify_element(e.x, e.y): self.tree.selection_set(row); self.tree.focus(row); self.toggle(row); return "break"

    def double(self, e):
        row = self.tree.identify_row(e.y)
        if row and not row.startswith("g:") and "image" not in self.tree.identify_element(e.x, e.y): self.toggle(row); return "break"

    def toggle(self, row):
        if not row or not self.state or self.busy: return
        if self.del_mode:
            ids = {m.id for m in self.rows[row]} if row.startswith("g:") else {row}
            self.marked = self.marked - ids if ids <= self.marked else self.marked | ids; self.update_rows(); return
        if row.startswith("g:"):
            ids = {m.id for m in self.rows[row] if not m.blocked}
            self.wanted = self.wanted - ids if ids and ids <= self.wanted else self.wanted | ids
        else:
            m = self.state.by_id[row]
            if m.blocked: box.showinfo(L.APP, "%s cannot be installed by the manager:\n\n%s." % (m.name, m.error)); return
            self.wanted ^= {row}
        self.update_rows()

    def set_wanted(self, ids):
        if self.busy or self.del_mode: return
        self.wanted = {i for i in ids if self.state and i in self.state.by_id and not self.state.by_id[i].blocked}; self.update_rows()

    def show_details(self):
        x = self.info; x.configure(state="normal"); x.delete("1.0", "end"); row = self.tree.focus() if self.tree.selection() else ""
        def put(text, tag=None): x.insert("end", text, tag or ())
        if not self.state or not self.mods: put(HELP)
        elif not row: put("Select a mod to see what it installs and what it conflicts with.", "dim")
        elif row.startswith("g:"):
            mods = self.rows.get(row, []); put((row[2:] or "Library folder") + "\n", "h"); put("%d mods, %s\n\n" % (len(mods), human(sum(m.size for m in mods))), "dim")
            put("Click the box in front of the folder to select or clear all of them.")
        else:
            m = self.state.by_id[row]; st = self.state.status[m.id]
            put(m.name + "\n", "h"); put((m.group or "Library folder") + "\n\n", "dim")
            put("In the game: ", "b"); put({L.INSTALLED: "yes", L.NOT: "no", L.PARTLY: "partly (some of its files are missing)", L.DIFFERENT: "no, but another version of its file%s is (tick this mod to replace it, or remove it on the In the game tab)" % ("" if len(m.files) == 1 else "s")}[st] + "\n")
            if m.music: put("Music / sound mod", "b"); put(" (one music mod at a time: they share the same file names)\n" if any(t.lower().startswith(L.BANK_DIR.lower()) for _, t in m.files) else "\n")
            items = sorted({L.workshop_item(t) for _, t in m.files} - {None}); inst = self.S["install_dir"]
            for item in items:
                put("\nIts sound banks go to the folder of Steam Workshop item %s (FMODBuild). The game loads them when you open its Workshop menu.\n" % item, "dim")
                f = L.item_folder(inst, item) if inst else None
                if f is None: put("Rivals 2 is not in a Steam library folder, so these sound banks cannot be installed.\n", "red")
                elif not os.path.isdir(f): put("You are not subscribed to that Workshop item: subscribe to it in Steam (https://steamcommunity.com/sharedfiles/filedetails/?id=%s), then press Apply changes.\n" % item, "red")
            if m.replaces:
                put("\nReplaces %s of the game's own sound banks (%s). " % ("one" if len(m.replaces) == 1 else len(m.replaces), ", ".join(os.path.basename(t) for t in m.replaces[:4])), "b")
                put("Apply saves the game's copy in the folder \"%s\" next to this program first, and puts it back when you untick the mod. A game update can undo the mod: Apply puts it in again.\n" % L.ORIGINALS, "dim")
            if m.unused:
                put("\nThe game has no sound bank named %s. It was probably made for an older version of the game, so it may do nothing.\n" % ", ".join(os.path.basename(t) for t in m.unused[:3]), "red")
            if m.error: put("\n" + ("Cannot be installed: " if m.blocked else "Its contents could not be read, so conflicts are unknown: ") + m.error + "\n", "red")
            clashes = self.state.conflicts(self.wanted).get(m.id, {}) if m.id in self.wanted else self.state.would_conflict(m.id, self.wanted)
            if clashes:
                put("\n" + ("Conflicts" if m.id in self.wanted else "Would conflict with your selection") + "\n", "b")
                for k in sorted(clashes, key=self.state.label):
                    put(self.state.label(k), "red"); put(": " + L.describe(clashes[k]) + "\n")
                if any(c["assets"] for c in clashes.values()): put("When two mods change the same asset the game uses only one of them, so one mod will look wrong or not show.\n", "dim")
            put("\nFiles it installs\n", "b")
            for src, t in m.files: put("%s/%s\n" % (L.shown_place(t), os.path.basename(t))); put("    %s   %s\n" % (human(os.path.getsize(src)) if os.path.exists(src) else "missing", self.state.files[m.id][t].replace("same", "in the game").replace("diff", "the game has another version").replace("missing", "not in the game")), "dim")
            if m.assets:
                areas = {}
                for a, (shown, _) in m.assets.items():
                    p = shown.split("/Content/", 1)[-1].split("/"); k = "/".join(p[:min(3, len(p) - 1)]) or "(top)"; areas[k] = areas.get(k, 0) + 1
                put("\nGame files it changes or adds (%d)\n" % len(m.assets), "b")
                for k in sorted(areas, key=lambda k: -areas[k])[:12]: put("%s   " % k); put("%d\n" % areas[k], "dim")
        x.configure(state="disabled")

    # ------------------------------------------------------------ the game tab
    def fill_game(self):
        t = self.gtree; t.delete(*t.get_children())
        if not self.state: return
        con = self.state.conflicts(self.state.installed_ids()); self.grow = {}
        for i, g in enumerate(self.state.game):
            if g.owners: mod = ", ".join(m.name for m in g.owners); keys = [m.id for m in g.owners]
            else: mod = "Not in the library" + (" (other version of %s)" % g.other[0].name if g.other else ""); keys = ["game:" + g.rel] + [m.id for m in g.other]
            c = sorted({self.state.label(o).split(" (in the game")[0] for k in keys for o in con.get(k, {})})
            iid = "f%d" % i; self.grow[iid] = g
            t.insert("", "end", iid=iid, values=(g.name, L.shown_place(g.rel), human(g.size), time.strftime("%Y-%m-%d %H:%M", time.localtime(g.mtime)), mod, ", ".join(c)),
                     tags=("clash",) if c else ("unknown",) if not g.owners else ())
        n = len(self.state.game); u = len(self.state.unknown)
        self.v_game.set("Set the Rivals 2 folder to see what is installed." if not self.have_game() else "No mod files in the game." if not n else "%d mod file%s in the game%s" % (n, "" if n == 1 else "s", ", %d not in the library" % u if u else ""))
        self.nb.tab(1, text="  In the game (%d)  " % n if self.have_game() else "  In the game  ")

    def picked_game(self):
        l = [self.grow[i] for i in self.gtree.selection()]
        if not l: box.showinfo(L.APP, "Select one or more files in the list first.")
        return l

    def need_library(self):
        if self.S["library_dir"] and os.path.isdir(self.S["library_dir"]): return True
        box.showinfo(L.APP, "Choose a mod library folder first."); return False

    def game_to_library(self):
        l = self.picked_game()
        if not l or not self.need_library(): return
        new = [g for g in l if not g.owners]
        if not new: box.showinfo(L.APP, "The library already has an identical copy of the selected file%s." % ("" if len(l) == 1 else "s")); return
        def done(res):
            dest, errors = res
            self.refresh(then=lambda: box.showinfo(L.APP, "Copied %d file%s to the library folder \"%s\"." % (len(new) - len(errors), "" if len(new) - len(errors) == 1 else "s", os.path.basename(dest)) + ("\n\nNot copied:\n" + "\n".join(errors) if errors else "")))
        self.run(lambda prog: L.copy_game_to_library(new, self.S["library_dir"]), done)

    def game_remove(self):
        l = self.picked_game()
        if not l: return
        new = [g for g in l if not g.owners]
        if new and not self.need_library(): return
        if L.game_running(): box.showwarning(L.APP, "Rivals 2 is running. Close the game first."); return
        text = "Remove %d file%s from the game?" % (len(l), "" if len(l) == 1 else "s")
        if new: text += "\n\n%d of them %s not in the library and will be saved there first, in \"%s\"." % (len(new), "is" if len(new) == 1 else "are", L.KEPT)
        if not box.askyesno(L.APP, text): return
        def done(res):
            errors, kept = res
            self.refresh(then=(lambda: box.showwarning(L.APP, "Not removed:\n\n" + "\n".join(errors))) if errors else None)
        self.run(lambda prog: L.remove_game_files(l, self.S["library_dir"]), done)

    # ------------------------------------------------------------ apply
    def apply(self):
        if self.busy or not self.state or self.del_mode: return
        if not self.have_game(): box.showinfo(L.APP, "Set the Rivals 2 folder first (the folder that contains Rivals2)."); return
        st = self.state; blocked = st.blocked(self.wanted)
        if blocked:
            box.showerror(L.APP, "These selected mods cannot be in the game together, because they install a different file under the same name:\n\n"
                + "\n".join("%s  and  %s" % (st.label(a), st.label(b)) for a, b in blocked) + "\n\nUntick one of each pair."); return
        con = st.conflicts(self.wanted); pairs = sorted({tuple(sorted((a, b), key=lambda k: k.startswith("game:"))) for a in con for b in con[a]}, key=lambda p: (st.label(p[0]).lower(), st.label(p[1]).lower()))
        pairs = [p for p in pairs if not p[0].startswith("game:")]            # two files that are only in the game are not this selection's doing
        if pairs:                          # a conflict stops Apply (user's decision 2026-12-06): the selection must be free of them first
            game = any(b.startswith("game:") for _, b in pairs); mods = any(not b.startswith("game:") for _, b in pairs)
            text = "Changes cannot be applied while the selection has %s:\n\n" % ("a conflict" if len(pairs) == 1 else "%d conflicts" % len(pairs))
            text += "\n".join("    %s  /  %s" % (st.label(a), st.label(b)) for a, b in pairs)
            text += "\n\nEach pair changes the same game files, so the game would use only one of the two."
            if mods: text += "\nUntick one mod of each pair."
            if game: text += "\nA file that is in the game but not in the library: untick the mod, or remove that file on the \"In the game\" tab."
            box.showerror(L.APP, text); return
        ops = st.plan(self.wanted)
        if not ops: return
        if L.game_running(): box.showwarning(L.APP, "Rivals 2 is running. Close the game first."); return
        names = lambda *op: sorted({o["mod"].name for o in ops if o["op"] in op})
        add = names("copy"); rem = names("remove", "restore"); kept = [o for o in ops if o["keep"] is not None]; orig = [o for o in ops if o.get("original")]
        def lines(l): return "\n".join("    " + n for n in l)            # every mod is listed: the window scrolls and can be made larger
        text = ""
        if add: text += "Install %d mod%s:\n%s\n\n" % (len(add), "" if len(add) == 1 else "s", lines(add))
        if rem: text += "Remove %d mod%s from the game (they stay in the library):\n%s\n\n" % (len(rem), "" if len(rem) == 1 else "s", lines(rem))
        if orig: text += "%d of the game's own sound bank%s will be replaced. %s saved first in the folder \"%s\" next to this program and put back when you untick the mod.\n\n" % (
            len(orig), "" if len(orig) == 1 else "s", "It is" if len(orig) == 1 else "They are", L.ORIGINALS)
        if kept: text += "%d game file%s that the library has no copy of will be saved to the library folder \"%s\" before being replaced or removed.\n\n" % (len(kept), "" if len(kept) == 1 else "s", L.KEPT)
        if not box.askyesno(L.APP, text + "Continue?", icon="question"): return
        def done(res):
            n, errors, keptdir = res; msg = "Done: %d file%s changed in the game." % (n, "" if n == 1 else "s")
            if keptdir: msg += "\n\nReplaced game files were saved in the library: %s" % os.path.relpath(keptdir, self.S["library_dir"])
            if errors: msg += "\n\nThese could not be changed:\n" + "\n".join(errors)
            keep = set(self.wanted) if errors else None
            self.refresh(keep=keep, then=lambda: (box.showwarning if errors else box.showinfo)(L.APP, msg))
        self.run(lambda prog: L.apply(ops, self.S["install_dir"], self.S["library_dir"], prog), done)

    # ------------------------------------------------------------ renaming a folder, delete mode
    def rename_folder(self):
        """renames the library folder picked in the list (or the folder of the picked mod)"""
        if self.busy or not self.state or not self.need_library(): return
        row = self.tree.focus() if self.tree.selection() else ""
        if not row: box.showinfo(L.APP, "Select a folder in the list first (or one of its mods)."); return
        group = row[2:] if row.startswith("g:") else self.state.by_id[row].group
        if not group: box.showinfo(L.APP, "These mods lie directly in the library folder, which is not renamed here.\n\nOnly the folders inside the library can be renamed."); return
        old = group.split("/")[-1]
        new = simpledialog.askstring(L.APP, "New name of the folder \"%s\":" % old, initialvalue=old, parent=self.root)
        if new is None or L.clean_name(new) == old: return
        ng, err = L.rename_folder(self.S["library_dir"], group, new, self.hashes)
        if err: box.showerror(L.APP, err); return
        move = lambda ids: {L.moved_id(i, group, ng) for i in ids}
        self.marked = move(self.marked); t = self.tree
        self.note_open(); opened = {"g:" + L.moved_id(i[2:], group, ng) for i in self.opened}; pick = "g:" + ng if row.startswith("g:") else L.moved_id(row, group, ng)
        def then():
            for g in opened:
                if t.exists(g): t.item(g, open=True)
            if t.exists(pick): t.selection_set(pick); t.focus(pick); t.see(pick)
        self.refresh(keep=move(self.wanted), then=then)

    def enter_delete(self):
        """delete mode: every box is cleared and now marks a mod to delete from the library; the ticks for the game come back when the mode is left"""
        if self.busy or self.del_mode or not self.state or not self.need_library(): return
        if not self.mods: box.showinfo(L.APP, "The library has no mods to delete."); return
        self.del_mode = True; self.marked = set()
        for b in self.normal_only: b.state(["disabled"])
        self.c_preset.state(["disabled"]); self.sel_row.pack_forget(); self.dbar.pack(fill="x", pady=(0, 6), before=self.pw); self.update_rows()

    def leave_delete(self):
        if not self.del_mode: return
        self.del_mode = False; self.marked = set()
        for b in self.normal_only: b.state(["!disabled"])
        self.c_preset.state(["!disabled"]); self.dbar.pack_forget(); self.sel_row.pack(fill="x", side="bottom", pady=(6, 0), before=self.pw); self.update_rows()

    def delete_selected(self):
        if self.busy or not self.del_mode or not self.state: return
        mods = [m for m in self.mods if m.id in self.marked]
        if not mods: box.showinfo(L.APP, "Tick the mods to delete first."); return
        n = len(mods); names = sorted((self.state.label(m.id) for m in mods), key=str.lower)
        text = "Delete %s from the library?\n\n" % ("this mod" if n == 1 else "these %d mods" % n) + "\n".join("    " + x for x in names)
        text += "\n\nTheir files are moved to the Recycle Bin. A folder that is left without any mod goes with them."
        if self.have_game() and any(g.stock and g.owners and all(o.id in self.marked for o in g.owners) for g in self.state.game):
            text += "\n\nThe game's own sound banks that they replace in the game now are put back."
        if not box.askyesno(L.APP, text, icon="warning"): return
        # their files in the game: only those no other library mod (one that stays) also provides
        game = [g for g in self.state.game if g.owners and all(o.id in self.marked for o in g.owners)] if self.have_game() else []
        own = [g for g in game if g.stock]; game = [g for g in game if not g.stock]       # the game's own files always get their original back
        if own and L.game_running(): box.showwarning(L.APP, "Rivals 2 is running. Close the game first.\n\nNothing was deleted."); return
        if game:
            k = len({o.id for g in game for o in g.owners})
            if not box.askyesno(L.APP, "%s in the game now.\n\nRemove %s from the game as well?\n\nNo = delete from the library only: the files stay in the game and are listed on the \"In the game\" tab as not in the library."
                                       % ("This mod is" if n == 1 else "%d of these mods are" % k, "it" if k == 1 else "them")): game = []
            elif L.game_running(): box.showwarning(L.APP, "Rivals 2 is running. Close the game first.\n\nNothing was deleted."); return
        lib = self.S["library_dir"]; ids = set(self.marked)
        def work(prog):
            errors = L.remove_game_files(own + game, lib)[0] if own or game else []
            gone, e2 = L.delete_mods(lib, mods, recycle=not os.environ.get("RMM_DATA"), progress=prog)       # the tests delete for real: no Recycle Bin
            return gone, errors + e2
        def done(res):
            gone, errors = res; msg = "Deleted %d mod%s from the library." % (gone, "" if gone == 1 else "s") + ("\n\nThese could not be deleted:\n" + "\n".join(errors) if errors else "")
            keep = self.wanted - ids; self.leave_delete()
            self.refresh(keep=keep, then=lambda: (box.showwarning if errors else box.showinfo)(L.APP, msg))
        self.run(work, done)

    # ------------------------------------------------------------ presets
    def pick_preset(self):
        n = self.v_preset.get(); lib = self.S["library_dir"]
        if n == NO_PRESET or not self.state or self.del_mode: return
        try: ids = L.load_preset(lib, n)
        except Exception as e: box.showerror(L.APP, "The preset \"%s\" could not be read:\n\n%s" % (n, e)); self.v_preset.set(NO_PRESET); return
        gone = [i for i in ids if i not in self.state.by_id]
        self.S["preset"] = n; L.save_settings(self.S); self.set_wanted(set(ids) - set(gone))
        if gone: box.showwarning(L.APP, "%d mod%s of the preset \"%s\" %s no longer in the library:\n\n%s\n\nThe rest of the preset is selected. Save the preset to drop the missing ones from it."
                                        % (len(gone), "" if len(gone) == 1 else "s", n, "is" if len(gone) == 1 else "are", "\n".join(gone)))

    def save_preset(self):
        n = self.v_preset.get()
        if n == NO_PRESET: return self.save_preset_as()
        if not self.need_library(): return
        L.save_preset(self.S["library_dir"], n, self.wanted); self.v_step.set("Preset \"%s\" saved (%d mods)" % (n, len(self.wanted)))

    def save_preset_as(self):
        if not self.need_library(): return
        n = simpledialog.askstring(L.APP, "Name of the new preset (it will hold the %d mods ticked now):" % len(self.wanted), parent=self.root)
        n = L.clean_name(n or "")
        if not n: return
        lib = self.S["library_dir"]
        if n.lower() in [p.lower() for p in L.list_presets(lib)] and not box.askyesno(L.APP, "A preset named \"%s\" exists. Replace it?" % n): return
        L.save_preset(lib, n, self.wanted); self.c_preset["values"] = [NO_PRESET] + L.list_presets(lib); self.v_preset.set(n); self.S["preset"] = n; L.save_settings(self.S)
        self.v_step.set("Preset \"%s\" saved (%d mods)" % (n, len(self.wanted)))

    def delete_preset(self):
        n = self.v_preset.get()
        if n == NO_PRESET or not box.askyesno(L.APP, "Delete the preset \"%s\"?\n\nThe mods themselves stay in the library and in the game." % n): return
        L.delete_preset(self.S["library_dir"], n); self.c_preset["values"] = [NO_PRESET] + L.list_presets(self.S["library_dir"]); self.v_preset.set(NO_PRESET)

    # ------------------------------------------------------------ folders
    def detect(self):
        p = L.find_install()
        if p: self.set_install(p)
        else: box.showinfo(L.APP, "Rivals 2 was not found in your Steam libraries. Use Browse.\n\nSteam shows the folder under: right-click Rivals 2 > Manage > Browse local files.")

    def browse_install(self):
        p = filedialog.askdirectory(title="Rivals 2 folder (the one that contains Rivals2)", initialdir=self.S["install_dir"] or None)
        if p: self.set_install(p)

    def set_install(self, p):
        p = p.strip().strip('"')
        if os.path.normcase(os.path.normpath(p or ".")) == os.path.normcase(os.path.normpath(self.S["install_dir"] or ".")): self.v_install.set(self.S["install_dir"]); return
        fixed = L.fix_install(p) if p else ""
        if p and not fixed: box.showerror(L.APP, "That is not a Rivals 2 folder: it has no Rivals2\\Content inside.\n\n" + p); self.v_install.set(self.S["install_dir"]); return
        self.S["install_dir"] = fixed or ""; self.v_install.set(self.S["install_dir"]); L.save_settings(self.S); self.refresh()

    def browse_library(self):
        p = filedialog.askdirectory(title="Mod library folder", initialdir=self.S["library_dir"] or None)
        if p: self.set_library(p)

    def set_library(self, p):
        p = os.path.normpath(p.strip().strip('"')) if p.strip() else ""
        if os.path.normcase(p) == os.path.normcase(os.path.normpath(self.S["library_dir"]) if self.S["library_dir"] else ""): return
        if p and not os.path.isdir(p):
            if not box.askyesno(L.APP, "This folder does not exist yet. Create it?\n\n" + p): self.v_lib.set(self.S["library_dir"]); return
            try: os.makedirs(p)
            except OSError as e: box.showerror(L.APP, "The folder could not be created:\n\n%s" % e); self.v_lib.set(self.S["library_dir"]); return
        inst = self.S["install_dir"]
        if p and inst and (os.path.normcase(p) + os.sep).startswith(os.path.normcase(os.path.normpath(inst)) + os.sep + os.path.normcase(os.path.join("Rivals2", "Content")) + os.sep):
            box.showerror(L.APP, "The library cannot be inside the game's Content folder: the game would load everything in it."); self.v_lib.set(self.S["library_dir"]); return
        self.S["library_dir"] = p; self.v_lib.set(p); L.save_settings(self.S); self.refresh()

    def open_folder(self, p):
        if not p or not os.path.isdir(p): box.showinfo(L.APP, "That folder is not set or does not exist yet."); return
        try: os.startfile(p)
        except AttributeError:
            import subprocess; subprocess.Popen(["xdg-open", p])

    def open_add(self):
        """the one way to add mods: a window that asks what is being added (see AddDialog)"""
        if self.busy or self.del_mode or not self.need_library(): return None
        if self.add_dialog and self.add_dialog.win.winfo_exists(): self.add_dialog.win.lift(); return self.add_dialog
        self.add_dialog = AddDialog(self); return self.add_dialog

    def add(self, paths, music_name=None):
        """copies into the library: files / folders / archives, or (music_name given) one Stage Music Tool build as the folder <music_name>"""
        lib = self.S["library_dir"]
        self.run((lambda prog: L.add_music_build(lib, paths[0], music_name, prog)) if music_name is not None else (lambda prog: L.add_to_library(lib, paths, prog)), self.added)

    def add_gamebanana(self, info, files, name):
        """downloads the chosen files of a GameBanana mod (looked up by AddDialog) into the library folder <name>"""
        if self.busy: return
        lib = self.S["library_dir"]; stop = threading.Event()
        def done(res):
            if stop.is_set() and not res[0]: self.summary(); self.v_step.set("The download was cancelled: nothing was added to the library."); return
            self.added(res, "Downloaded into the library:")
        self.progress = ProgressDialog(self, "Downloading from GameBanana", info["name"], "Connecting to GameBanana...", stop.set)      # closed by _drain when the work ends
        self.run(lambda prog: GB.add_mod(lib, info, files, name, prog, stop.is_set), done)

    def added(self, res, head="Copied into the library:"):
        added, errors = res; msg = (head + "\n" + "\n".join("    " + a for a in added) + "\n\nTick its mods and press Apply changes to put them in the game." if added else "Nothing was added.") + ("\n\nSkipped:\n" + "\n".join(errors) if errors else "")
        self.refresh(keep=set(self.wanted), then=lambda: (box.showwarning if errors else box.showinfo)(L.APP, msg))

    # ------------------------------------------------------------ updates (see updater.py)
    def check_updates(self, manual=True):
        """asks GitHub for the newest release; the check at program start (manual=False) says nothing unless there is something newer"""
        self.b_update.state(["disabled"])
        def done(rel):
            self.b_update.state(["!disabled"])
            if isinstance(rel, Exception):
                if manual: box.showerror(L.APP, str(rel))
                return
            if U.ver_tuple(rel["version"]) <= U.ver_tuple(VERSION):
                if manual: box.showinfo(L.APP, "You have the newest version (%s)." % VERSION)
                return
            if not manual and (self.S.get("skip_update") == rel["version"] or self.add_dialog): return        # the button still offers a skipped version
            if self.update_dialog and self.update_dialog.win.winfo_exists(): self.update_dialog.win.lift(); return
            self.update_dialog = UpdateDialog(self, rel)
        self.background(U.latest_release, done)

    def update_answer(self, rel, answer):
        if answer == "skip":
            self.S["skip_update"] = rel["version"]; L.save_settings(self.S); self.v_step.set("Version %s will not be offered at start again. Check for updates still shows it." % rel["version"])
        elif answer == "now": self.run_update(rel)

    def run_update(self, rel):
        """downloads the new exe next to this one, swaps them and starts the new one"""
        if self.busy: box.showinfo(L.APP, "Wait until the current work has finished, then update."); return
        new = sys.executable + ".new"; self.b_update.state(["disabled"])
        def work(prog):
            try: U.download_update(rel, new, lambda f: prog("Downloading version %s" % rel["version"], f)); return None
            except RuntimeError as e: return str(e)
        def done(err):
            if not err:
                try: L.save_settings(self.S); self.hashes.save(); U.swap_exe(new); self.root.destroy(); return
                except OSError as e:
                    err = "The program could not replace its own file (%s).\n\nIf it sits in a protected folder, move it somewhere like the Desktop or Documents and try again." % (e.strerror or e)
            try: os.remove(new)
            except OSError: pass
            self.b_update.state(["!disabled"]); self.summary(); self.v_step.set("The update was not installed: you still have version %s." % VERSION); box.showerror(L.APP, err)
        self.run(work, done)

    def close(self):
        L.save_settings(self.S); self.hashes.save(); self.root.destroy()

class UpdateDialog:
    """'Update available' window: what is new, and Update now / Not now / Skip this version. The answer goes to App.update_answer"""
    def __init__(self, app, rel):
        self.app = app; self.rel = rel; w = self.win = tk.Toplevel(app.root); w.title("Update available"); w.transient(app.root); w.resizable(False, False)
        can = self.can = U.FROZEN and bool(rel["url"]); f = ttk.Frame(w, padding=16); f.pack(fill="both", expand=True)
        text = "Version %s of the Rivals 2 Mod Manager is available. You have version %s.\n\n" % (rel["version"], VERSION)
        if can: text += "Update now downloads it%s, replaces this program and starts the new version. Your settings, your mod library and your presets are kept, and nothing in the game changes." % (" (%.0f MB)" % (rel["size"] / 1e6) if rel["size"] else "")
        elif U.FROZEN: text += "Its program file has not been uploaded yet, so it cannot be installed from here. Try again later."
        else: text += "You are running the program from its source code: get the new version with git pull."
        ttk.Label(f, text=text, wraplength=560, justify="left").pack(anchor="w")
        self.notes = None
        if rel["notes"]:
            ttk.Label(f, text="What is new", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(12, 4)); box = ttk.Frame(f); box.pack(fill="both")
            t = self.notes = tk.Text(box, width=72, height=10, wrap="word", font=("Segoe UI", 9), relief="flat", borderwidth=0, highlightthickness=1, padx=8, pady=6)
            sb = ttk.Scrollbar(box, command=t.yview); t.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); t.pack(side="left", fill="both")
            t.insert("1.0", rel["notes"][:6000]); t.configure(state="disabled")
        b = ttk.Frame(f); b.pack(fill="x", pady=(14, 0))
        if can: ttk.Button(b, text="Update now", command=lambda: self.pick("now")).pack(side="right")
        ttk.Button(b, text="Not now" if can else "Close", command=lambda: self.pick(None)).pack(side="right", padx=6)
        ttk.Button(b, text="Skip this version", command=lambda: self.pick("skip")).pack(side="left")
        w.bind("<Escape>", lambda _: self.pick(None)); w.protocol("WM_DELETE_WINDOW", lambda: self.pick(None))
        self.colour(); w.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - w.winfo_reqwidth()) // 2; y = app.root.winfo_rooty() + (app.root.winfo_height() - w.winfo_reqheight()) // 3
        w.geometry("+%d+%d" % (max(0, x), max(0, y)))
        try: w.grab_set()
        except tk.TclError: pass
        w.focus_set()

    def colour(self):
        c = THEMES[self.app.theme]; self.win.configure(bg=c["bg"]); dark_title_bar(self.win, self.app.theme == "dark")
        if self.notes: self.notes.configure(background=c["field"], foreground=c["fg"], selectbackground=c["sel"], selectforeground=c["selfg"], highlightbackground=c["border"], highlightcolor=c["border"])

    def pick(self, answer):
        try: self.win.grab_release()
        except tk.TclError: pass
        self.win.destroy(); self.app.update_dialog = None; self.app.update_answer(self.rel, answer)

class ProgressDialog:
    """small window over the main one while a download runs: what is being done, a bar, the percentage and Cancel. App._drain feeds it (set) and closes it"""
    def __init__(self, app, title, head, text, cancel):
        self.app = app; self.cancel = cancel; self.stopping = False; self.moving = True
        w = self.win = tk.Toplevel(app.root); w.title(title); w.transient(app.root); w.resizable(False, False)
        f = ttk.Frame(w, padding=16); f.pack(fill="both", expand=True)
        ttk.Label(f, text=head, font=("Segoe UI", 10, "bold"), wraplength=460, justify="left").pack(anchor="w")
        self.v_text = tk.StringVar(value=text); ttk.Label(f, textvariable=self.v_text, wraplength=460, justify="left").pack(anchor="w", pady=(8, 6))
        self.bar = ttk.Progressbar(f, length=460, maximum=1.0, mode="indeterminate"); self.bar.pack(fill="x"); self.bar.start(15)        # moves by itself until the first bytes arrive
        b = ttk.Frame(f); b.pack(fill="x", pady=(10, 0))
        self.v_pct = tk.StringVar(); ttk.Label(b, textvariable=self.v_pct, style="Dim.TLabel").pack(side="left")
        self.b_cancel = ttk.Button(b, text="Cancel", command=self.stop); self.b_cancel.pack(side="right")
        w.bind("<Escape>", lambda _: self.stop()); w.protocol("WM_DELETE_WINDOW", self.stop)
        w.configure(bg=THEMES[app.theme]["bg"]); dark_title_bar(w, app.theme == "dark"); w.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - w.winfo_reqwidth()) // 2; y = app.root.winfo_rooty() + (app.root.winfo_height() - w.winfo_reqheight()) // 3
        w.geometry("+%d+%d" % (max(0, x), max(0, y)))
        try: w.grab_set()                    # modal: the main window waits
        except tk.TclError: pass
        w.focus_set()

    def set(self, text, frac):
        if self.stopping: return
        self.v_text.set(text)
        if frac > 0 and self.moving: self.moving = False; self.bar.stop(); self.bar.configure(mode="determinate")
        if not self.moving: self.bar["value"] = frac; self.v_pct.set("%d%%" % round(frac * 100))

    def stop(self):
        """Cancel, Esc or the window's X: asks the work to stop. The window stays until the work has ended (see close)"""
        if self.stopping: return
        self.stopping = True; self.b_cancel.state(["disabled"]); self.v_text.set("Cancelling..."); self.v_pct.set(""); self.cancel()

    def close(self):
        self.app.progress = None
        try: self.bar.stop(); self.win.grab_release()
        except tk.TclError: pass
        self.win.destroy()

class AddDialog:
    """'Add mods' window: choose what is being added (pak files / a folder of mods / a music build / a mod on GameBanana), pick it, and it is copied into the library"""
    KINDS = (("paks", "Pak files", "One or more .pak mods."),
             ("folder", "A folder of mods", "A folder or a whole mod pack, copied as it is with its sub-folders. A compressed file (.zip, .7z, .rar) is unpacked into a folder."),
             ("music", "A music build", "A folder built with the Rivals 2 Stage Music Tool (\"Build to folder...\"), or a compressed file (.zip, .7z, .rar) of one."),
             ("gamebanana", "From GameBanana", "Paste the link of a Rivals of Aether II mod's page on gamebanana.com. Its files are downloaded and unpacked into the library."))
    NOTES = {"gamebanana": "Downloads come only from gamebanana.com and are checked against the checksum GameBanana lists for them.",
             None: "Everything is copied into your mod library folder. The originals stay where they are."}
    HINTS = {"music": "The music build is stored in the library in a folder with this name. A compressed file's own name is filled in for you.",
             "gamebanana": "The mod is stored in the library in a folder with this name. Its name on GameBanana is filled in for you."}

    def __init__(self, app):
        self.app = app; self.paths = []; self.auto_name = ""; w = self.win = tk.Toplevel(app.root); w.title("Add mods to the library"); w.transient(app.root); w.resizable(False, False)
        self.info = None; self.looking = None; self.add_after = False; self.v_files = {}; self.timer = None; self.closed = False; self.canvas = None
        f = self.f = ttk.Frame(w, padding=16); f.pack(fill="both", expand=True); f.columnconfigure(1, weight=1)
        ttk.Label(f, text="What are you adding?", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        self.v_kind = tk.StringVar(value="paks"); r = 1
        for key, title, hint in self.KINDS:
            ttk.Radiobutton(f, text=title, value=key, variable=self.v_kind, command=self.kind_changed).grid(row=r, column=0, columnspan=4, sticky="w", pady=(4, 0))
            ttk.Label(f, text=hint, style="Dim.TLabel").grid(row=r + 1, column=0, columnspan=4, sticky="w", padx=(22, 0)); r += 2
        self.l_src = ttk.Label(f); self.l_src.grid(row=r, column=0, sticky="w", pady=(16, 0))
        self.v_src = tk.StringVar(); self.e_src = ttk.Entry(f, textvariable=self.v_src, state="readonly", width=52); self.e_src.grid(row=r, column=1, sticky="ew", padx=8, pady=(16, 0))
        self.b_browse = ttk.Button(f, text="Browse...", command=self.browse); self.b_browse.grid(row=r, column=2, pady=(16, 0))
        self.b_zip = ttk.Button(f, text="Compressed file...", command=self.browse_archive); self.b_zip.grid(row=r, column=3, padx=(6, 0), pady=(16, 0))
        # GameBanana: the link, and what was found for it
        self.v_link = tk.StringVar(); self.e_link = ttk.Entry(f, textvariable=self.v_link, width=52); self.e_link.grid(row=r, column=1, sticky="ew", padx=8, pady=(16, 0))
        self.b_look = ttk.Button(f, text="Look up", command=self.look_up); self.b_look.grid(row=r, column=2, pady=(16, 0))
        self.v_link.trace_add("write", lambda *_: self.link_changed())
        self.gb = ttk.Frame(f); self.gb.grid(row=r + 1, column=0, columnspan=4, sticky="ew", pady=(10, 0)); self.gb.columnconfigure(0, weight=1)
        self.l_name = ttk.Label(f, text="Name in the library"); self.l_name.grid(row=r + 2, column=0, sticky="w", pady=(8, 0))
        self.v_name = tk.StringVar(); self.e_name = ttk.Entry(f, textvariable=self.v_name); self.e_name.grid(row=r + 2, column=1, sticky="ew", padx=8, pady=(8, 0))
        self.l_hint = ttk.Label(f, style="Dim.TLabel"); self.l_hint.grid(row=r + 3, column=1, columnspan=3, sticky="w", padx=8)
        self.l_note = ttk.Label(f, style="Dim.TLabel"); self.l_note.grid(row=r + 4, column=0, columnspan=4, sticky="w", pady=(16, 0))
        b = ttk.Frame(f); b.grid(row=r + 5, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(b, text="Cancel", command=self.close).pack(side="right"); self.b_ok = ttk.Button(b, text="Add to library", command=self.ok); self.b_ok.pack(side="right", padx=6)
        w.bind("<Escape>", lambda _: self.close()); w.bind("<Return>", lambda _: self.ok()); w.protocol("WM_DELETE_WINDOW", self.close)
        self.kind_changed(); self.colour(); w.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - w.winfo_reqwidth()) // 2; y = app.root.winfo_rooty() + (app.root.winfo_height() - w.winfo_reqheight()) // 3
        w.geometry("+%d+%d" % (max(0, x), max(0, y)))
        try: w.grab_set()                    # modal: the main window waits
        except tk.TclError: pass
        w.focus_set()

    def colour(self):
        self.win.configure(bg=THEMES[self.app.theme]["bg"]); dark_title_bar(self.win, self.app.theme == "dark")
        if self.canvas: self.canvas.configure(background=THEMES[self.app.theme]["bg"])

    def kind_changed(self):
        k = self.v_kind.get(); gb = k == "gamebanana"; self.paths = []; self.v_src.set(""); self.l_src.configure(text="Files" if k == "paks" else "Link" if gb else "From")
        self.b_browse.configure(text="Browse..." if k == "paks" else "Folder...")
        for wd in (self.e_src, self.b_browse): wd.grid_remove() if gb else wd.grid()
        self.b_zip.grid() if k in ("folder", "music") else self.b_zip.grid_remove()
        for wd in (self.e_link, self.b_look, self.gb): wd.grid() if gb else wd.grid_remove()
        for wd in (self.l_name, self.e_name, self.l_hint): wd.grid() if k in self.HINTS else wd.grid_remove()
        self.l_hint.configure(text=self.HINTS.get(k, "")); self.l_note.configure(text=self.NOTES.get(k, self.NOTES[None]))
        if self.v_name.get().strip() == self.auto_name: self.auto_name = ""; self.v_name.set("")         # a name filled in for the other kind
        if gb:
            if not self.v_link.get().strip():       # a GameBanana link the user just copied is pasted for them
                try: clip = self.win.clipboard_get()
                except tk.TclError: clip = ""
                try: ok = GB.mod_id(clip) is not None and "gamebanana" in clip.lower()
                except ValueError: ok = False
                if ok: self.v_link.set(clip.strip()); self.look_up(auto=True)
            if self.info: self.set_name(self.info["name"])
            self.e_link.focus_set()

    def set_name(self, name):
        if self.v_name.get().strip() in ("", self.auto_name): self.auto_name = L.clean_name(name); self.v_name.set(self.auto_name)

    def set_source(self, paths):
        self.paths = [os.path.normpath(p) for p in paths]
        if not self.paths: self.v_src.set("")
        elif len(self.paths) == 1: self.v_src.set(self.paths[0])
        else: self.v_src.set("%d files: %s" % (len(self.paths), ", ".join(os.path.basename(p) for p in self.paths)))
        if self.v_kind.get() == "music" and self.paths:          # the folder's or the compressed file's name, unless the user typed one
            base = os.path.basename(self.paths[0].rstrip("/\\")); self.set_name(os.path.splitext(base)[0] if os.path.isfile(self.paths[0]) else base)

    def browse(self):
        k = self.v_kind.get()
        if k == "paks": l = filedialog.askopenfilenames(parent=self.win, title="Choose the pak files", filetypes=[("Pak files", "*.pak *.utoc *.ucas"), ("All files", "*.*")])
        else:
            p = filedialog.askdirectory(parent=self.win, title="Choose the music build's folder" if k == "music" else "Choose the folder of mods"); l = [p] if p else []
        if l: self.set_source(list(l))

    def browse_archive(self):
        p = filedialog.askopenfilename(parent=self.win, title="Choose the compressed file", filetypes=[("Compressed files", "*.zip *.7z *.rar"), ("All files", "*.*")])
        if p: self.set_source([p])

    # ------------------------------------------------------------ GameBanana
    def link_mod(self):
        """the mod number in the link field, None when there is none; ValueError for a download link"""
        return GB.mod_id(self.v_link.get())

    def link_changed(self):
        """a pasted or typed link is looked up by itself after a moment"""
        if self.timer: self.win.after_cancel(self.timer)
        self.timer = self.win.after(600, lambda: self.look_up(auto=True))

    def look_up(self, auto=False):
        if self.timer:
            try: self.win.after_cancel(self.timer)
            except tk.TclError: pass
            self.timer = None
        try: mid = self.link_mod()
        except ValueError as e:
            self.show(error=str(e))
            if not auto: box.showinfo(L.APP, str(e), parent=self.win)
            return
        if mid is None:
            self.show(error="Paste the link of the mod's page, for example %s" % GB.EXAMPLE if self.v_link.get().strip() else None)
            if not auto: box.showinfo(L.APP, "Paste the link of the mod's page on GameBanana first (it looks like %s)." % GB.EXAMPLE, parent=self.win); self.e_link.focus_set()
            return
        if self.info and self.info["id"] == mid:
            if self.add_after: self.add_after = False; self.ok()
            return
        if self.looking == mid: return
        self.looking = mid; self.info = None; self.show(busy=True); text = self.v_link.get(); lib = self.app.S["library_dir"]
        self.app.background(lambda: GB.look_up(text, lib), lambda res: self.looked(mid, res))

    def looked(self, mid, res):
        if self.closed: return
        self.looking = None
        try: now = self.link_mod()
        except ValueError: now = None
        if now != mid: return                                    # the link was changed meanwhile: that one is looked up on its own
        go = self.add_after; self.add_after = False
        if isinstance(res, Exception):
            self.show(error=str(res))
            if go: box.showerror(L.APP, str(res), parent=self.win)
            return
        self.info = res; self.show(); self.set_name(res["name"])
        if go and sum(f["usable"] for f in res["files"]) == 1: self.ok()     # several files: the user picks first

    def show(self, busy=False, error=None):
        """fills the area under the link: what GameBanana says about the mod, with a tick box per file"""
        for c in self.gb.winfo_children(): c.destroy()
        self.v_files = {}; self.canvas = None; g = self.gb; wrap = 600; self.win.unbind("<MouseWheel>")
        if busy:
            ttk.Label(g, text="Looking the mod up on GameBanana...", style="Dim.TLabel").grid(sticky="w")
            pb = ttk.Progressbar(g, length=wrap, mode="indeterminate"); pb.grid(sticky="ew", pady=(6, 0)); pb.start(15); return
        if error: ttk.Label(g, text=error, style="Bad.TLabel", wraplength=wrap, justify="left").grid(sticky="w"); return
        i = self.info
        if not i: return
        ttk.Label(g, text=i["name"], font=("Segoe UI", 10, "bold")).grid(sticky="w")
        ttk.Label(g, text="  ·  ".join(x for x in ("by " + i["author"] if i["author"] else "", i["category"], "version " + i["version"] if i["version"] else "") if x), style="Dim.TLabel").grid(sticky="w")
        if i["have"]:
            ttk.Label(g, text="Already in your library: " + ", ".join('"%s"%s' % (d, " (version %s)" % v if v else "") for d, v in i["have"][:3]) + ". Adding it again makes another folder.",
                      style="Bad.TLabel", wraplength=wrap, justify="left").grid(sticky="w", pady=(4, 0))
        usable = [x for x in i["files"] if x["usable"]]
        ttk.Label(g, text="Files to download" + (" (this mod has %d: tick the ones you want)" % len(usable) if len(usable) > 1 else ""), font=("Segoe UI", 9, "bold")).grid(sticky="w", pady=(8, 2))
        box = ttk.Frame(g); box.grid(sticky="ew"); box.columnconfigure(0, weight=1)          # the files scroll when there are many
        cv = self.canvas = tk.Canvas(box, highlightthickness=0, borderwidth=0, background=THEMES[self.app.theme]["bg"]); cv.grid(row=0, column=0, sticky="ew")
        rows = ttk.Frame(cv); cv.create_window(0, 0, window=rows, anchor="nw")
        for x in i["files"][:40]:
            v = self.v_files[x["id"]] = tk.BooleanVar(value=x["usable"] and x is usable[0])          # the newest file is ticked
            when = time.strftime("%Y-%m-%d", time.localtime(x["date"])) if x["date"] else ""
            cb = ttk.Checkbutton(rows, text="%s   (%s%s)" % (x["name"], human(x["size"]), ", " + when if when else ""), variable=v); cb.grid(sticky="w", pady=(2, 0))
            if not x["usable"]: cb.state(["disabled"])
            about = x["why"] if not x["usable"] else " · ".join(s for s in ("version " + x["version"] if x["version"] else "", x["description"]) if s)
            if about: ttk.Label(rows, text=about[:300], style="Dim.TLabel", wraplength=wrap - 40, justify="left").grid(sticky="w", padx=(24, 0))
        if len(i["files"]) > 40: ttk.Label(rows, text="... and %d more: see the mod's page" % (len(i["files"]) - 40), style="Dim.TLabel").grid(sticky="w")
        rows.update_idletasks(); high = rows.winfo_reqheight(); cv.configure(width=max(wrap, rows.winfo_reqwidth()), height=min(high, 210), scrollregion=(0, 0, rows.winfo_reqwidth(), high))
        if high > 210:
            sb = ttk.Scrollbar(box, command=cv.yview); cv.configure(yscrollcommand=sb.set); sb.grid(row=0, column=1, sticky="ns")
            self.win.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    # ------------------------------------------------------------
    def ok(self):
        k = self.v_kind.get(); lib = self.app.S["library_dir"]
        if k == "gamebanana": self.ok_gamebanana(); return
        if not self.paths:
            box.showinfo(L.APP, {"paks": "Press Browse and choose the pak files first.", "folder": "Choose a folder or a compressed file first.", "music": "Choose the music build's folder or compressed file first."}[k], parent=self.win); return
        if k != "paks" and os.path.isfile(self.paths[0]) and not self.paths[0].lower().endswith(L.ARCHIVES):
            box.showinfo(L.APP, "That is not a .zip, .7z or .rar file." + (" Single pak files are added with \"Pak files\"." if k == "folder" else ""), parent=self.win); return
        name = None
        if k == "music":
            name = self.checked_name()
            if not name: return
        paths = self.paths; self.close(); self.app.add(paths, name)

    def checked_name(self):
        """the name typed for the library folder, or None (after telling the user) when it is empty or taken"""
        name = L.clean_name(self.v_name.get()); what = "music build" if self.v_kind.get() == "music" else "mod"
        if not name: box.showinfo(L.APP, "Give the %s a name: it becomes its folder in the library." % what, parent=self.win); self.e_name.focus_set(); return None
        if os.path.exists(os.path.join(self.app.S["library_dir"], name)):
            box.showinfo(L.APP, 'The library already has a folder named "%s". Choose another name.' % name, parent=self.win); self.e_name.focus_set(); return None
        return name

    def ok_gamebanana(self):
        try: mid = self.link_mod()
        except ValueError as e: box.showinfo(L.APP, str(e), parent=self.win); return
        if mid is None or not self.info or self.info["id"] != mid:      # not looked up yet: look up, then carry on (unless there is a choice to make)
            if mid is not None: self.add_after = True
            self.look_up(); return
        files = [x for x in self.info["files"] if x["usable"] and self.v_files.get(x["id"]) and self.v_files[x["id"]].get()]
        if not files: box.showinfo(L.APP, "Tick the files to download first.", parent=self.win); return
        name = self.checked_name()
        if not name: return
        info = self.info; self.close(); self.app.add_gamebanana(info, files, name)

    def close(self):
        self.closed = True
        if self.timer:
            try: self.win.after_cancel(self.timer)
            except tk.TclError: pass
        try: self.win.grab_release()
        except tk.TclError: pass
        self.win.destroy(); self.app.add_dialog = None

def main():
    root = tk.Tk()
    try: root.iconbitmap(default=os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "icon.ico"))
    except Exception: pass
    root.app = App(root)
    if "--shot" in sys.argv:                 # picture of the window for the README / tests:  --shot out.png [--tab 1] [--theme dark] [--add paks|folder|music|gamebanana [--link <mod link>]] [--delete] [--update] [--alert <lines>]
        from PIL import ImageGrab
        def shot():
            if "--theme" in sys.argv: root.app.theme = sys.argv[sys.argv.index("--theme") + 1]; root.app.v_dark.set(root.app.theme == "dark"); root.app.apply_theme()      # not saved
            if "--tab" in sys.argv: root.app.nb.select(int(sys.argv[sys.argv.index("--tab") + 1]))
            if "--pick" in sys.argv:
                want = sys.argv[sys.argv.index("--pick") + 1]; hit = [m.id for m in root.app.mods if m.name == want]
                if hit: root.app.tree.selection_set(hit[0]); root.app.tree.focus(hit[0]); root.app.tree.see(hit[0])
            if "--update" in sys.argv:
                root.app.update_dialog = UpdateDialog(root.app, dict(version="9.9.9", notes="- First change\n- Second change", url=None, size=None, sha256=None)); root.app.update_dialog.win.attributes("-topmost", True)
            if "--delete" in sys.argv:
                root.app.enter_delete(); [root.app.toggle(m.id) for m in root.app.mods[1:3]]
            root.attributes("-topmost", True); root.update()
            if "--add" in sys.argv:
                d = root.app.open_add(); d.win.update(); d.v_kind.set(sys.argv[sys.argv.index("--add") + 1]); d.kind_changed(); d.win.attributes("-topmost", True); d.win.update()
                if "--link" in sys.argv: d.v_link.set(sys.argv[sys.argv.index("--link") + 1]); d.look_up(); root.after(1800, lambda: (d.win.update(), d.win.attributes("-topmost", True)))
            root.after(4000 if "--link" in sys.argv else 400, grab)
            if "--alert" in sys.argv:
                n = int(sys.argv[sys.argv.index("--alert") + 1]); root.after(100, lambda: box.win.attributes("-topmost", True))
                box.askyesno(L.APP, "Install %d mods:\n%s\n\nContinue?" % (n, "\n".join("    Example mod %d" % i for i in range(1, n + 1))))
        def grab():
            x, y = root.winfo_rootx(), root.winfo_rooty(); ImageGrab.grab((x, y, x + root.winfo_width(), y + root.winfo_height())).save(sys.argv[sys.argv.index("--shot") + 1]); root.destroy()
        root.after(2500, shot)
    root.mainloop()

if __name__ == "__main__": main()
