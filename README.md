# Omnia
All in one productivity software.

A Linux desktop app that keeps everything as plain notes in an Obsidian vault. The task page works; the other pages in the sidebar are not built yet.

## Start

```
./install.sh    # adds Omnia to the app menu
./omnia.sh      # or start it from here
```

It uses Python, GTK 3 and WebKitGTK, which Linux Mint and Ubuntu already have. If not: `sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1`.

## Tasks

Omnia shows every checkbox line in every note under `~/Documents/Obsidian Vault/Omnia`. New tasks go to `Tasks.md` there. Lines use the format of the Obsidian Tasks plugin, so both apps can edit them:

```
- [ ] Call the dentist ⏫ 📅 2026-12-30
- [x] Send rent 📅 2026-12-28 ✅ 2026-12-28
```

- **Tasks** lists every open task, newest first. **Today** and **Next 7 days** pick out the ones with a day coming up, and **Done** holds finished ones.
- Type a task and end it with a day: `Call Sam fri`, `Pay rent 1 jan`, `Pack in 3 days`. End with ` !` to mark it important.
- `/` add, arrows move, `Space` tick, `Enter` edit, `Del` delete, `Ctrl+Z` undo.
- Changes made in Obsidian show up within two seconds.
- Repeating tasks (🔁) are shown, but have to be ticked in Obsidian.

The folder is set in `~/.config/omnia/config.json`.

## Code

| File | What it does |
|---|---|
| `omnia/tasks.py` | Reads and changes task lines in the notes |
| `omnia/app.py` | The window, and what the page may ask for |
| `omnia/ui/` | The page |

Tests, which only use throwaway folders:

```
python3 tests/test_tasks.py   # reading and changing notes
python3 tests/check_ui.py     # the page itself, in a hidden window
```
