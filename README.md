# Omnia
All in one productivity software.

A Linux desktop app that keeps everything as plain notes in an Obsidian vault. The task, calendar, journal and Bible pages work; the other pages in the sidebar are not built yet.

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

## Calendar

Events are lines in `Calendar.md`, in the same folder, and can be written there by hand:

```
- 2026-12-29 09:00-10:00 Dentist
- 2026-12-31 Year end party
- 2027-01-04 to 2027-01-08 Cape Town
- 2026-12-28 10:30-11:20 Lecture 🔁 every week on Monday, Wednesday until 2027-06-04 except 2027-01-04
```

- **Month** is the usual grid, with the chosen day and the tasks that have no day under it. **Days** is one row per day and goes on for as long as you scroll.
- Tasks with a day show up on that day, and can be ticked, edited and moved there.
- Type at the top: `Dentist tue 9:00-10:00`, `Gym 17h00`, `Cape Town 4 jan to 8 jan`, `Lecture 10:30-11:20 every mon and wed`. Without a day it lands on the chosen one. The list under it also offers a task instead.
- Or double click a day (or press `Enter` on it) for a form. Drag anything to another day.
- `Del` on a repeating event skips that one day.

### Google Calendar

Press **Link Google Calendar** and sign in once in the system's Online Accounts window. Google's events then show between your own, and can be added, changed and deleted from Omnia. Events stay where they were made: in Obsidian or in Google. **Google** at the top chooses which calendars show and where new events go. Events with guests, and the days and times of Google's repeating events, can only be changed in Google Calendar.

Omnia uses the calendar service of the desktop for this and never sees the password. It comes with Linux Mint; if not: `sudo apt install gir1.2-ecal-2.0 evolution-data-server gnome-online-accounts-gtk`.

## Journal

One note per day, `Journal/2026-12-28.md` in the same folder, with exactly what you wrote and nothing else.

- **LOG** opens today's entry, ready to write. It saves by itself while you type, and when you close the window.
- Earlier entries are listed next to it. `‹` `›`, or the arrow keys after `Esc`, go a day at a time. Any past day can still be written.
- Type at the top to add a line to today, to open a day (`yesterday`, `24 dec`), or to find a word in all entries.
- An entry can be open in Obsidian too. If both change at the same moment, both changes are kept.
- A checkbox line in an entry (`- [ ] Call Sam`) is a task like any other.

## Bible

**WORD** reads any Bible you have as an EPUB without copy protection. Press `+` and choose the file. A public-domain King James is in `data/`; the NIV and NKJV have to come from a copy you own. Every chapter becomes a note:

```
Bible/KJV/New Testament/6 Gospels and Acts/43 John/John 3 KJV.md   the text
Bible/Notes/43 John/John 3 notes.md                                your highlights and notes
Bible/Reading.md, Bible/Memorise.md                                reading plan, verses to learn
```

- Type at the top to open a place (`jn 3:16`) or find words (`"god so loved"` for words that stand together).
- Click a verse, `Shift`+click a run of them, or drag over some words. Then colour it (`1`-`5`, `0` for none), write a note (`N`), learn it, or copy it.
- **Compare** puts two versions side by side. A colour on whole verses shows in every version, a colour on some words only in the one it was made in.
- **Links** has related verses and the notes in your vault that name the chapter. **Saved** lists all highlights and notes. **Plan** spreads your reading up to a day. **Learn** brings verses back less and less often.
- To remove a version, delete its folder. Your notes are kept apart from it.

Related verses are from [openbible.info](https://www.openbible.info/labs/cross-references/) (CC BY).

## Code

| File | What it does |
|---|---|
| `omnia/tasks.py` | Reads and changes task lines in the notes |
| `omnia/events.py` | Events in `Calendar.md`, repeats, and typed days and times |
| `omnia/journal.py` | The journal notes, and merging changes made in two places |
| `omnia/bible.py` | Bible text, highlights, notes, search, reading plan |
| `omnia/epub.py`, `omnia/canon.py` | Finding the verses in an EPUB; book names and verse counts |
| `omnia/google.py` | Google Calendar, through the desktop's calendar service |
| `omnia/app.py` | The window, and what the page may ask for |
| `omnia/ui/` | The pages. Each adds itself to `PAGES`, described at the top of `app.js` |

Tests, which only use throwaway folders:

```
python3 tests/test_tasks.py       # reading and changing tasks
python3 tests/test_events.py      # events, repeats, typed days and times
python3 tests/test_journal.py     # journal notes and merging
python3 tests/test_bible.py       # Bible text, highlights, notes, plan
python3 tests/test_epub.py        # EPUBs laid out in different ways
python3 tests/check_word.py       # the Bible page, in a hidden window
python3 tests/check_ui.py         # the task page, in a hidden window
python3 tests/check_calendar.py   # the calendar page, in a hidden window
python3 tests/check_journal.py    # the journal page, in a hidden window
python3 tests/check_typing.py     # long random typing, with edits from outside
python3 tests/check_google.py     # the Google part, against a private pretend account
```
