# Changelog

## 1.5.3 (2026-12-12)

### Fixed
- The taskbar hover preview no longer cuts off its last line.

## 1.5.2 (2026-12-11)

### Fixed
- Follow the recitation keeps the recited ayah at the top of the reader, so it never slides off screen.

### Changed
- While a surah is in the mini-player, its header card shrinks to one row so more ayahs fit.

## 1.5.1 (2026-12-11)

### Fixed
- The taskbar popup no longer cuts off its bottom buttons.
- Favourite and Quick open surahs respond to clicks again.
- Home says paused or stopped instead of "playing now" when nothing is playing.
- The selected reciter is marked with a check and "Selected".
- The favourite star circle shows in light mode.

## 1.5.0 (2026-12-09)

### Added
- Reciter **Yasser ad-Dussary**, streamed verse by verse from EveryAyah.com.

## 1.4.0 (2026-12-08)

### Added
- Translations from QuranEnc.com, as a second group on the Translations screen, with footnotes and
  the source, name and version shown where they appear.

## 1.3.4 (2026-12-07)

### Fixed
- Taskbar hover preview: the bottom line (the state and the time, or the hint when nothing is
  playing) was cut off. Fenn draws a row placed straight in the preview taller than it measures it,
  so the preview's rows now sit one column in, and a test checks for it.

## 1.3.3 (2026-12-04)

### Fixed
- Taskbar popup: when nothing was playing, the bottom of the popup (the Open Quran button) was cut
  off. Fenn draws a button row inside a card taller than it measures it, so the start options are
  now plain rows with a divider between them, and Open Quran sits on its own row.

## 1.3.2 (2026-12-04)

### Fixed
- The "Go to ayah" box could show text typed before the plugin last restarted, because Fenn remembers
  a box's text by its id. Each run now starts with fresh ids.

## 1.3.1 (2026-12-04)

### Fixed
- Reading ahead while listening: the page no longer jumps back to the recited ayah once you page, jump
  or open another surah. It follows only while the recited ayah is still on screen; pressing play
  brings you back.
- The "Go to ayah" box empties after a jump instead of keeping the old number.
- A network connection was left open whenever the Quran service answered with an error (for example
  a search with no matches).

### Added
- "Made by Dhaanis Ali" and a request to review the plugin in Fenn's Plugins tab, in Settings → About
  and at the bottom of the surah list. The manifest author is now "Dhaanis Ali".

## 1.3.0 (2026-12-04)

### Changed
- A fresh look with colour and matching icons everywhere: tinted icon badges on every header, section and setting.
- Reader: a header card for each surah (Meccan or Medinan icon, names, meaning, Play surah, favourite), and
  each ayah number in a ring that fills while it is recited.
- Home: side-by-side Continue reading and Resume listening cards, icons on Quick open, and Meccan/Medinan icons
  in the surah list.
- Listening mode, Saved, History, Search, Reciters and Translations: coloured section headers with counts, and
  friendly empty states.
- Player bar: Play-Pause inside a ring that fills as the ayah plays, the ayah reference on a pill and the surah's
  Arabic name.
- Taskbar popup and listening mode: a surah progress ring, a time bar, Previous / Play-Pause / Next as the main
  buttons, and Stop and Open underneath.
- Reader: the end of each page is a card showing how far through the surah you are (with a progress bar), even
  Previous and Next buttons, and Previous/Next surah at the end of a surah.

### Fixed
- While a surah is playing, Home's card becomes *Read along* and its Read button opens the ayah being recited,
  instead of the last-read position. The tile's Read and the taskbar's Read do the same.

## 1.2.0 (2026-12-03)

### Added
- **On Fenn's taskbar.** A Quran item shows the ayah being recited with a ring
  through the surah. Hover for a preview, click for a popup with the current
  ayah and Previous / Play-Pause / Next / Stop, right-click for a menu. When
  nothing is playing it opens the plugin or resumes. Turn it off under
  *Settings* or with *Hide from taskbar* in its menu. Needs Fenn restarted once
  after installing, because Fenn reads the `[taskbar]` table only at start-up.
- **In the notch pill.** While reciting, the plugin sends a ring badge with the
  ayah reference (`2:13`) and asks Fenn to show it. It goes away when playback
  stops, so other badges come back. Switch: *Show on the notch while playing*.
- **Idle memory trim.** After a minute with nothing playing and nothing on
  screen changing, the plugin hands its unused memory back to Windows. Task
  Manager then shows about 2–4 MB instead of 25–38 MB; it comes back as soon as
  you use the plugin.

### Changed
- The square tile now has Play-Pause, Previous and Next in a 2×2 grid with the
  ring, so the controls work without opening the page. When idle it offers
  *Resume* or *Read*.
- A cleaner look everywhere: the taskbar popup and the tile use even, full-width
  buttons; the idle popup and hover preview use small cards with icons.
- Home: a full-width search box and *Quick open* buttons for Al-Faatiha, Al-Kahf,
  Yaseen, Ar-Rahmaan, Al-Waaqia and Al-Mulk.
- Listening mode: the controls are at the top (progress, time, Stop, Previous,
  Play/Pause, Next, Read) instead of below the ayahs, without a second player bar.

### Fixed
- The favourite star in the reader now shows its state: filled yellow for a
  favourite, an outline otherwise.
- The taskbar popup and tooltip no longer show the placeholder "Reciter"
  before the reciter list has loaded.

## 1.1.0 (2026-12-03)

### Added
- **Clear Arabic fonts.** The Quran text is drawn in a real Arabic font instead
  of Fenn's Segoe UI: Amiri Quran when it's installed, otherwise the best one
  found (Al Qalam, Amiri, Sakkal Majalla, Arabic Typesetting, and others). Pick
  one under *Settings › Reading › Arabic font*, with a live preview. Segoe UI
  remains as an option. Fonts already on the computer are used; none are bundled.
- **Search from Home.** Type a surah name, a reference such as `2:255` or a word.
  Results show as you type, and Enter opens a match or searches the Quran text.

### Changed
- A cleaner Home: one search box, a *Continue reading* card with a Read button,
  and no repeated title.
- Three top buttons instead of five: Home, Saved and Settings. Reciters are
  under Settings and in the listening screen.
- Lighter ayah cards: Listen and Bookmark buttons, with the note button only on
  saved ayahs.
- A labelled **Play** button on each surah, and the page controls only on
  surahs longer than 10 ayahs.
- Listening mode shows repeat and speed first. Volume, sleep timer, range and
  auto-play are under *More options*.
- Opening the page now loads only what that screen needs.

## 1.0.0 (2026-12-03)

First release.

- All 114 surahs in the Tanzil Uthmani script, loaded one surah at a time.
- Verse-by-verse streaming from 44 reciters (AlQuran Cloud and Quran.com).
  The ayah being recited is highlighted and followed.
- Translations in English, Tamil, Urdu, Malayalam, Hindi, Indonesian and
  more. Up to 4 can be shown at once.
- Bookmarks with notes, favourite surahs and reciters, last-read position,
  resume listening, history.
- Search by surah name, reference (2:255), Arabic text or translation.
- Repeat an ayah or a range, sleep timer, speed, volume, keyboard shortcuts.
- Arabic-script text is broken into lines by the plugin itself, because Fenn
  reverses the line order of wrapped right-to-left text.
- Updates itself: copying in new files restarts the plugin automatically.
- 10 MB disk cache for text and lists, which can be cleared or turned off.
  Audio is never stored.
