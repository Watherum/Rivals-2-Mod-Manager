# Rivals 2 Mod Manager

Keeps your Rivals 2 mods in one **library folder** and lets you choose which of them are in the game.

- finds the game in your Steam libraries (or you browse to it)
- lists every mod in the library, grouped by folder; tick the ones you want, press **Apply changes**
- stops you from applying a selection in which ticked mods **conflict** (they change the same game files, or install a file under the same name)
- the **In the game** tab shows every mod file the game holds now, which library mod it is, and lets you copy unknown ones into the library or remove them
- **presets**: named sets of mods you can switch between
- downloads mods from [GameBanana](https://gamebanana.com/games/21287): paste the link of a mod's page and it lands in the library
- handles music mods built with the [Rivals 2 Stage Music Tool](https://github.com/Watherum/Rivals-2-Stage-Music-Tool) (one pak + two sound bank files) as one mod

## Using it

1. Download `Rivals 2 Mod Manager.exe` from the [Releases page](https://github.com/Watherum/Rivals-2-Mod-Manager/releases/latest) and start it
   (or `Mod Manager.bat` when running from source; needs Python 3.10+).
2. **Rivals 2 folder**: press Detect, or Browse to the folder that contains `Rivals2`.
3. **Mod library folder**: on the first start a folder named `Mod_Library` is created next to the program and used.
   *Browse...* picks another folder (anywhere outside the game); typing a path that does not exist offers to create it. Put mods in it with *Add mods...*, which asks what you are adding and copies it into the library
   (the originals stay where they are): pak files, a folder of mods (or a `.zip` / `.7z` / `.rar` file, which is unpacked into a folder), or a music build made by the Rivals 2 Stage Music Tool
   (its folder, or a `.zip` / `.7z` / `.rar` file of it), which you give a name (its folder in the library; a compressed file's own name is filled in), or a mod from GameBanana (see below).
   Copying files there yourself and pressing Refresh works too.
4. Tick mods, press **Apply changes**. Close the game first.

Unticked mods are removed from the game only; they stay in the library.

### Mods from GameBanana

In *Add mods...* choose **From GameBanana** and paste the address of a Rivals of Aether II mod's page, for example `https://gamebanana.com/mods/752912`
(a GameBanana link you have just copied is pasted for you). The mod is looked up: its name, maker and files are shown. When it has several files
(versions or variants) the newest is ticked; tick the ones you want. Press *Add to library*: the files are downloaded, checked against the size and
checksum GameBanana lists for them, and unpacked into a library folder named after the mod (one sub-folder per file when you take several).
Then tick the mods and press Apply changes as usual.

- Only mods for Rivals of Aether II are accepted, and only files GameBanana's virus check passed. Downloads come from gamebanana.com and nowhere else.
- Palette codes (`.json` files for the game's palette editor) are listed but cannot be added: they are not mods.
- Each downloaded mod's folder gets a `GameBanana page.url` shortcut that opens the mod's page; the manager uses it to tell you when a mod is already in your library.
- A link to a single download (`gamebanana.com/dl/...`) is not enough: paste the mod page's address.

### Renaming and deleting

- **Rename folder...** (above the list, or F2) renames the library folder picked in the list, or the folder of the picked mod. Ticks and presets follow the new name.
- **Delete mods...** starts delete mode: every box is cleared and now marks a mod to delete. Tick mods (or a whole folder), press **Delete selected** and confirm; **Cancel** leaves
  the mode with nothing changed, and your ticks for the game come back. Deleted mods go to the Recycle Bin; a folder left without any mod goes with them.
  If a deleted mod is in the game, you are asked whether to remove it from the game as well.

### What counts as a mod

| In the library | Shown as |
| --- | --- |
| a `.bank` file named like one of the game's own sound banks (e.g. `LoxodontVO.assets.bank`) | replaces that bank where the game keeps it (see *Mods that replace game sounds*); in a folder with one pak, one mod together with that pak |
| a `.pak` file (with its `.utoc` / `.ucas` / `.sig`, if any) | one mod, installed to `Rivals2/Content/Paks/Mods` |
| a folder with a `Rivals2/Content/...` layout (a mod pack) | one mod per pak, each installed to the place the layout says |
| a pak with sound assets + `.bank` files in the same package | one mod (pak to `Paks/Mods`, banks to `Rivals2/Content/FMOD/Desktop`) |
| a pak + `.bank` files in a `2217000/<item>/FMODBuild` folder (stage mods that add a stage without replacing one) | one mod (pak to `Paks/Mods`, banks to that Steam Workshop item's folder, `steamapps/workshop/content/2217000/<item>/FMODBuild`) |

The folder a mod lies in is its group in the list.

### Mods that replace game sounds

Some sound mods are a new copy of one of the game's own sound banks, for example `LoxodontVO.assets.bank` for new Loxodont voice lines. The manager puts it where the
game keeps that bank (`FMOD/Desktop/Character/Loxodont/...`). Before it replaces the game's copy, it saves it in the folder `original_files` next to the program
(the same sub-folders as in the game), and puts it back when you untick the mod, remove it on the In the game tab, or delete it from the library.

- A game update or Steam's *Verify integrity of game files* brings back the game's copy: the mod then shows as not in the game, and Apply puts it in again
  (saving the new original first).
- If no saved copy exists when a bank must be put back, nothing is removed and the manager tells you to use *Verify integrity of game files* in Steam.
- A bank named like no bank the game has (often a mod made for an older version of the game) is installed to `FMOD/Desktop`, and its details warn that it may do nothing.

### Stage mods with Workshop sound banks

Some stage mods add a new stage instead of replacing one. Their music is in sound bank files that the game loads from a Steam Workshop item's folder
(usually item 3849811665, "Stage Music or Sound Workshop Dummy") when you open its Workshop menu. The manager installs the pak to `Paks/Mods` and the banks to
that item's `FMODBuild` folder, and shows them there on the In the game tab. It never makes the item's folder itself: subscribe to the item in Steam first
(the mod's details say so when you are not). These mods may also need launch options in Steam (see the mod's own instructions); the manager does not set those.
Only the banks a library mod installs are looked at in Workshop folders; the files of your other Workshop items are never listed or touched.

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

- The game's own files are never touched, except the sound banks that a ticked mod replaces: their originals are saved in `original_files` first and put back
  when the mod is unticked. Any other library file that would replace a game file (a pak) is marked *Not supported*.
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
| `gamebanana.py` | Add from GameBanana: reads a mod's page through GameBanana's public API, downloads and checks its files, unpacks them into the library |
| `updater.py` | self-update: reads the newest GitHub release, downloads and checks its exe, swaps it in |
| `build_exe.py` | builds `dist/Rivals 2 Mod Manager.exe` (PyInstaller) |
| `make_logo.py` | makes `logo.png` (top of the window) and `icon.ico` from a logo picture (needs Pillow) |

The **Dark mode** box at the bottom left (before the version) switches the look; the first start follows the Windows light / dark setting.
The program's message windows (the list of changes before **Apply changes**, conflicts, what was added or deleted) list every mod: a long list scrolls, and the window can be dragged larger.

Settings (`settings.json`, `cache.json`) are kept beside the script when run from source and in `%APPDATA%/Rivals 2 Mod Manager` by the exe.

## Not covered

Steam Workshop items (characters, stages, etc. subscribed to in Steam) are managed by Steam and are not listed.
