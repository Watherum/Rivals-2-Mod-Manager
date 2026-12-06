# Rivals 2 Mod Manager

Keeps your Rivals 2 mods in one **library folder** and lets you choose which of them are in the game.

- finds the game in your Steam libraries (or you browse to it)
- lists every mod in the library, grouped by folder; tick the ones you want, press **Apply changes**
- stops you from applying a selection in which ticked mods **conflict** (they change the same game files, or install a file under the same name)
- the **In the game** tab shows every mod file the game holds now, which library mod it is, and lets you copy unknown ones into the library or remove them
- **presets**: named sets of mods you can switch between
- handles music mods built with the [Rivals 2 Stage Music Tool](https://github.com/Watherum/Rivals-2-Stage-Music-Tool) (one pak + two sound bank files) as one mod

## Using it

1. Download `Rivals 2 Mod Manager.exe` from the [Releases page](https://github.com/Watherum/Rivals-2-Mod-Manager/releases/latest) and start it
   (or `Mod Manager.bat` when running from source; needs Python 3.10+).
2. **Rivals 2 folder**: press Detect, or Browse to the folder that contains `Rivals2`.
3. **Mod library folder**: on the first start a folder named `Mod_Library` is created next to the program and used.
   *Browse...* picks another folder (anywhere outside the game); typing a path that does not exist offers to create it. Put mods in it with *Add mods...*, which asks what you are adding and copies it into the library
   (the originals stay where they are): pak files, a folder of mods (or a `.zip` / `.7z` / `.rar` file, which is unpacked into a folder), or a music build made by the Rivals 2 Stage Music Tool
   (its folder, or a `.zip` / `.7z` / `.rar` file of it), which you give a name (its folder in the library; a compressed file's own name is filled in). Copying files there yourself and pressing Refresh works too.
4. Tick mods, press **Apply changes**. Close the game first.

Unticked mods are removed from the game only; they stay in the library.

### Renaming and deleting

- **Rename folder...** (above the list, or F2) renames the library folder picked in the list, or the folder of the picked mod. Ticks and presets follow the new name.
- **Delete mods...** starts delete mode: every box is cleared and now marks a mod to delete. Tick mods (or a whole folder), press **Delete selected** and confirm; **Cancel** leaves
  the mode with nothing changed, and your ticks for the game come back. Deleted mods go to the Recycle Bin; a folder left without any mod goes with them.
  If a deleted mod is in the game, you are asked whether to remove it from the game as well.

### What counts as a mod

| In the library | Shown as |
| --- | --- |
| a `.pak` file (with its `.utoc` / `.ucas` / `.sig`, if any) | one mod, installed to `Rivals2/Content/Paks/Mods` |
| a folder with a `Rivals2/Content/...` layout (a mod pack) | one mod per pak, each installed to the place the layout says |
| a pak with sound assets + `.bank` files in the same package | one mod (pak to `Paks/Mods`, banks to `Rivals2/Content/FMOD/Desktop`) |

The folder a mod lies in is its group in the list.

### Music mods from the Stage Music Tool

In the Stage Music Tool use **Build to folder...** and choose a new folder inside your library, for example `Library/Music/Tournament set`.
Each build becomes one mod. All builds use the same file names, so only one can be in the game at a time: the manager refuses to
install two together and swaps them cleanly when you tick another one (or switch preset).

A music build that is already in your game can be brought into the library from the **In the game** tab (*Copy to library*).

### Conflicts

Two mods conflict when their paks contain the same game file with different content: the game then uses only one of them.
Files that are byte-identical in both mods are not reported, and neither are files that differ only in the stamps Unreal
writes anew on every cook (the same asset cooked twice), since the game shows the same thing whichever of the two it loads. The details panel names the shared assets.
Changes cannot be applied while the selection holds a conflict: untick one mod of each pair first. The same goes for mods that install *a different file under the same name*.

### Safety

- The game's own files are never touched: a library file that would replace one is marked *Not supported*.
- Nothing is recorded about what was installed. The game folder is compared with the library by content each time, so changes made
  by hand or by other programs show up correctly.
- When Apply replaces or removes a game file that the library has no identical copy of, that file is first saved to
  `Kept from game/<date>` inside the library.

### Presets

*Save as new...* stores the ticked set under a name; picking a preset ticks its mods (press Apply changes to make the game match).
Presets are small files in `<library>/.modmanager/presets`, so they travel with the library folder.

### Updates

The exe looks for a newer version on this repository's Releases page each time it starts, and when you press **Check for updates** (bottom left, beside the version).
If there is one, a window shows what is new: **Update now** downloads the new exe, checks it, puts it in the place of the running one and restarts;
**Not now** asks again at the next start; **Skip this version** stops the question at start for that version (the button still offers it).
Your settings, library and presets are kept, and nothing in the game changes. Running from source, a newer version is only reported (`git pull`).

## Publishing an update

1. Raise `VERSION` at the top of `mod_manager.py` (for example `"1.1.0"`). It is the only place the version is set.
2. `python build_exe.py`.
3. On GitHub create a release whose tag is that number (`v1.1.0`), attach `dist\Rivals 2 Mod Manager.exe`, and
   write what changed in the description: the program shows that text in its update window.

Every exe with a lower version then offers the update. Only a published release counts (not a draft or a
pre-release), the release needs an `.exe` attached, and the repository has to be public.

## Files

| | |
| --- | --- |
| `mod_manager.py` | the window |
| `modlib.py` | everything else: finding the game, reading the library and the game folder, conflicts, install plan, presets, adding / renaming / deleting in the library |
| `pakreader.py` | reads the file list of an Unreal `.pak` (versions 3 to 12, index only) |
| `updater.py` | self-update: reads the newest GitHub release, downloads and checks its exe, swaps it in |
| `build_exe.py` | builds `dist/Rivals 2 Mod Manager.exe` (PyInstaller) |
| `make_logo.py` | makes `logo.png` (top of the window) and `icon.ico` from a logo picture (needs Pillow) |

The **Dark mode** box at the top right switches the look; the first start follows the Windows light / dark setting.

Settings (`settings.json`, `cache.json`) are kept beside the script when run from source and in `%APPDATA%/Rivals 2 Mod Manager` by the exe.

## Not covered

Steam Workshop items (characters, stages, etc. subscribed to in Steam) are managed by Steam and are not listed.
