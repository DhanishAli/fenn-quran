<p align="center">
  <img src="docs/banner.png" alt="Quran for Fenn: Read. Listen. Right on your notch.">
</p>

<p align="center">
  <a href="https://fenn.click/plugins/quran"><b>Get it in Fenn</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/Dhaanisali/fenn-quran/releases/latest"><b>Download</b></a>
  &nbsp;·&nbsp;
  <a href="CHANGELOG.md">What's new</a>
</p>

## Why you'll like it

- **Beautiful Arabic.** All 114 surahs in the Uthmani script, drawn in a proper Arabic font.
- **Listen verse by verse.** 44 reciters, with the recited ayah highlighted and followed.
- **Understand as you read.** Translations right under each ayah.
- **Pick up where you left off.** Bookmarks, notes, favourites and Continue reading.
- **Tiny and light.** About 165 KB, no dependencies, audio streamed and never stored.

## A quick look

<table>
  <tr>
    <td width="33%"><img src="docs/screenshots/page-reader.png" alt="Reader while reciting Yaseen, with ayah 36:12 highlighted"></td>
    <td width="33%"><img src="docs/screenshots/page-listening.png" alt="Listening mode: a progress ring, time bar and playback buttons"></td>
    <td width="33%" align="center"><img src="docs/screenshots/taskbar-popup-playing.png" alt="Taskbar popup while playing: the current ayah and playback buttons"></td>
  </tr>
  <tr>
    <td align="center">Read along</td>
    <td align="center">Listen</td>
    <td align="center">On the taskbar</td>
  </tr>
</table>

## Install

**Easiest:** open [Quran on fenn.click](https://fenn.click/plugins/quran) and click **Install in Fenn**.

**By hand:** download the ZIP from the [latest release](https://github.com/Dhaanisali/fenn-quran/releases/latest) and extract it to `%APPDATA%\fenn\plugins\quran`. Fenn picks it up by itself.

Nothing else to install: it runs on the Python that comes with Fenn.

## Privacy

The plugin sends no account details, key, tracking or analytics. Every request
says `Fenn-Quran/1.0`.

| What | Service | When |
|---|---|---|
| Surah list, Arabic text, translations, search | `api.alquran.cloud` | When you open a surah, turn on a translation or search |
| QuranEnc translation list and text | `quranenc.com` | When translations are on or you open the translation list |
| Reciter list and audio addresses | `api.alquran.cloud`, `api.quran.com`, `everyayah.com` | When you open Reciters or press play |
| The audio itself (streamed) | `cdn.islamic.network`, `verses.quran.com`, `mirrors.quranicaudio.com`, `everyayah.com` | While playing |
| Text fallback | `api.quran.com` | Only if AlQuran Cloud is unreachable |

Requests are spaced at least 0.25 s apart per host and retried once on
busy or server errors.

<details>
<summary><b>More details</b>: every feature, more screenshots, files and tests</summary>

### Cache

Text, translations and lists are cached on disk, up to **10 MB** (the oldest
used files go first). Audio is never written to disk: each ayah streams while
it plays, and the next ayah opens ahead of time so recitation doesn't pause.
Settings → Storage shows the cache size and has **Clear cache** and an on/off
switch. With caching off, everything is fetched fresh each time.

### More screenshots

**In the notch:** the ayah being recited in the pill, and a tile that opens the plugin.

| Pill while reciting | Tile | Tile while reciting |
|:---:|:---:|:---:|
| <img src="docs/screenshots/notch-pill.png" width="148" alt="Notch pill showing a progress ring and 25:3"> | <img src="docs/screenshots/notch-tile-idle.png" width="135" alt="Quran tile: Al-Furqaan, continue reading"> | <img src="docs/screenshots/notch-tile-playing.png" width="135" alt="Quran tile while playing"> |

**The plugin page:** search and surahs, the reader following the recitation, and listening mode.

| Home | Reader | Listening |
|:---:|:---:|:---:|
| <img src="docs/screenshots/page-home.png" width="270" alt="Home: search, Continue reading and Resume listening cards, quick open and the list of all surahs"> | <img src="docs/screenshots/page-reader.png" width="270" alt="Reader while reciting Yaseen: the player bar, the surah header card, page controls, and ayah 36:12 highlighted"> | <img src="docs/screenshots/page-listening.png" width="270" alt="Listening mode: Ayah 13 of 83 with a progress ring, time bar, Previous / Pause / Next, Stop and Read, the current ayah highlighted and the next one below"> |

**Settings:** text size and spacing, follow the recitation, translations, reciter,
speed, cache, and an About card.

<img src="docs/screenshots/page-settings.png" width="270" alt="Settings: storage options, the About card (Quran for Fenn, made by Dhaanis Ali, and a request to leave a review in Fenn's Plugins tab), and shortcuts and sources">

**On Fenn's taskbar:** the recited ayah, a preview on hover, and controls on click.

| Taskbar item and hover preview | Popup | Popup while reciting |
|:---:|:---:|:---:|
| <img src="docs/screenshots/taskbar-item-playing.png" width="99" alt="Taskbar item showing 25:2 Al-Furqaan"><br><br><img src="docs/screenshots/taskbar-preview.png" width="270" alt="Hover preview: surah, ayah, reciter and progress"> | <img src="docs/screenshots/taskbar-popup-idle.png" width="270" alt="Popup: continue reading, resume listening, open Quran"> | <img src="docs/screenshots/taskbar-popup-playing.png" width="270" alt="Popup while playing: progress ring, current ayah, time bar and playback buttons"> |

### Features

- **Clear Arabic:** the Quran text is drawn in a proper Arabic font: Amiri Quran
  if it's installed, otherwise the best one available (Al Qalam, Amiri, Sakkal
  Majalla, Arabic Typesetting…). Choose it under Settings › Reading, with a
  preview. Only fonts already on the computer are used.
- **Reading:** search from Home (surah names, `2:255`, or any word); the surah
  list with Arabic and English names; ayah cards with the
  Uthmani text, translation(s) and reference; the Bismillah shown as a heading;
  sajdah markers. Each surah opens with a header card (Meccan or Medinan icon,
  names, meaning, Play surah, favourite), and each ayah number sits in a ring
  that fills while it is recited. Pages of 10 ayahs end with a progress card and
  even Previous/Next buttons; a "go to ayah" box, four Arabic text sizes and
  three spacing levels. Colours follow Fenn's light or dark theme.
- **Colour and icons:** every header, section and setting has a tinted icon
  badge, sections show counts, and empty screens say what to do next.
- **Listening:** 44 reciters across two providers, with Mujawwad/Murattal where
  the provider states it. You can:
  - play a whole surah or start from any ayah, with play/pause, previous and next;
  - have the next ayah and the next surah follow on their own;
  - hear the Bismillah before each surah (except At-Tawbah);
  - change speed (0.75–1.5×) and volume;
  - repeat each ayah 2, 3, 5 times or forever, or loop a range of ayahs;
  - set a sleep timer (15/30/60 min or at the end of the surah).
- **Sync:** the ayah being recited is highlighted, and the reading page follows
  it. Page ahead, jump or open another surah and it leaves you there; press play
  to come back. Listening mode shows the current ayah large, with the next ones under
  it. Sync is exact because each ayah is its own audio file.
- **Mini-player** at the top of every page: Play/Pause inside a ring that fills as
  the ayah plays, the surah and ayah ("Ayah 4 of 227 · reciter"), the reference on a
  pill and the surah's Arabic name. A **tile** shows what's playing; the square
  tile has the ring, Play/Pause, Previous and Next in a 2×2 grid.
- **Read along:** while a surah plays, Home's card turns into *Read along* and its
  Read button (and the tile's and taskbar's) opens the ayah being recited.
- **Taskbar item** on Fenn's taskbar: the recited ayah with a ring; hover for a
  preview, click for a popup with a surah progress ring, the current ayah, a time
  bar, Previous / Play-Pause / Next, and Stop and Open; right-click for a menu.
  It appears after Fenn is restarted once.
- **Notch pill:** while reciting, the pill can show a ring with the ayah
  reference. Both can be turned off under Settings.
- **Translations:** pick up to 4 from English, Tamil, Urdu, Malayalam, Hindi,
  Indonesian, Bengali, Turkish, French and Malay, using the editions that
  AlQuran Cloud and [QuranEnc.com](https://quranenc.com) currently publish. QuranEnc
  ones show their footnotes and version number, and search does not cover them.
- **Saved:** bookmarks with personal notes, favourite surahs and reciters,
  last-read position, resume listening, recently read and played, and a
  timeline.
- **Search:** surah names (English, meaning or Arabic), references such as
  `36` or `2:255`, Arabic words (searched without diacritics) and words in your
  first chosen translation.
- **Keyboard** (reading and listening modes): Space play/pause, Right/Left
  next/previous ayah, B bookmark, Escape back. **Ctrl+Alt+U** opens the plugin.

#### Word-by-word highlighting

Not included, on purpose. Fenn's renderer draws an Arabic text node as one
right-to-left block and can't colour single words inside it. Splitting an
ayah into one node per word would break the line wrapping and the joined
letter shapes. AlQuran Cloud also provides no word timings. So the plugin
highlights whole verses, which it can do exactly, and does not fake word
timing.

### Notes on Fenn's renderer

These Fenn 0.7.0 behaviours were found while testing on screen, and the
plugin works around each one:

- **Right-to-left text that wraps comes out with its lines in reverse order.**
  The start of a long ayah ended up on the last line. The plugin therefore
  breaks Arabic-script text (the Quran and Urdu translations) into lines
  itself. Each line gets its own non-wrapping node, in reading order. Line
  widths are estimated from the letter count, using pixel sizes measured in
  Fenn's font (Segoe UI) and rounded up. Joining the lines gives back the exact
  text, and a pause mark never starts a line. The tests check both for all
  6236 ayahs at every text size.
- **A scrolling column takes all the height left in its parent**, so anything
  placed after it is pushed out of view. The mini-player therefore sits above
  the scrolling content.
- **A new scroll id resets the scroll position.** The reading page uses one
  per page, so when the recited ayah moves off the page, the page reopens
  with that ayah at the top. Listening mode keeps a single scroll position.
- **Fenn restarts a plugin about 2 s after it exits.** The plugin uses this to
  update itself: when its files change, it stops cleanly and comes back
  running the new code.
- **The notch tile is reported as 104×104 ("wide")** in Fenn 0.7.0, even when
  the tile is set to large. The plugin treats any narrow slot at least 90 px
  tall as square and puts the controls in a 2×2 grid there.
- **Only one badge shows in the notch pill.** When another plugin (such as
  Prayer Companion's next prayer) also sends one, Fenn appears to prefer the
  plugin that comes first in its module order.

### Install in detail

1. Copy the `fenn-quran` folder (without `tests`) to
   `%APPDATA%\fenn\plugins\quran`.
2. Fenn picks up the new folder by itself. To update, copy the new files over the
   old ones: the plugin notices within a few seconds and restarts itself.

Your settings, bookmarks and cache live in `%APPDATA%\fenn\plugin-data\quran\`.

### Files

| File | Role |
|---|---|
| `plugin.toml` | Manifest |
| `main.py` | Entry point, state, navigation, playback logic |
| `views.py` | Every screen, the mini-player and the tile |
| `taskbar.py` | The taskbar item, its preview, popup and menu, and the notch badge |
| `arabic_font.py` | Draws Arabic in a real Arabic font (GDI) as a small PNG |
| `audio.py` | Streaming audio engine (one MCI player, closed when idle) |
| `api.py` | Providers, rate limiting, size-capped cache, search helpers |
| `store.py` | Settings, bookmarks, notes, history: validated and saved safely |
| `fenn.py` | Official Fenn plugin helper |
| `tests/` | Test suite |

### Tests

```powershell
& "$env:LOCALAPPDATA\fenn\runtimes\python\python.exe" -m unittest discover -s tests -v
```

Offline (58 tests):
- the manifest, that every module compiles, and the package size;
- right-to-left line breaking (exact text, reading order, fit);
- every screen against Fenn's renderer rules (Arabic never mixed with Latin in
  one node, rows with spacers, input widths, valid `justify`);
- playback logic: Bismillah, auto-advance, next surah, repeat, range loop,
  sleep timer, stale audio events, retry, keyboard;
- persistence and corrupt-file handling, and the cache size limit;
- a real run of `main.py` over Fenn's stdin/stdout protocol.

Online (`$env:QURAN_ONLINE = "1"`):
- all 114 surahs load with 6236 ayahs in total;
- the Bismillah is separated in all 112 surahs that start with it;
- every ayah breaks into lines correctly at every text size;
- every other ayah matches the provider byte for byte;
- the six main translations line up with the Arabic;
- all 44 reciters have audio for surahs 1 and 114;
- search works.

### Size and speed

- **Plugin size:** about 165 KB. No dependencies, nothing bundled: it runs on the
  Python that ships with Fenn and uses Windows' own audio playback (MCI).
- **Memory (measured):** about 42 MB while reciting and 24–29 MB right after
  use. After a minute idle the plugin gives unused memory back to Windows, so
  Task Manager shows about 2–4 MB. Private memory stays around 15–23 MB.
- **Start-up:** the first view reaches Fenn about 0.3 s after launch.

</details>

## Credits

Made by **Dhaanis Ali**.

Enjoying it? Please leave a review in Fenn's **Plugins** tab. It helps others find
the plugin.

## Licence

MIT. See [`LICENSE`](LICENSE). Quran text, translations, audio and `fenn.py`
have their own terms: see [`NOTICE.md`](NOTICE.md).
