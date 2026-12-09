# Notice

## fenn.py

`fenn.py` is the official plugin helper that ships inside **Fenn**
(Copyright © 2026 Gegucha). It is **not** covered by this repository's MIT
licence. It is included unchanged, byte-for-byte as embedded in Fenn 0.7.0,
because the file's own instructions tell plugin authors to copy it next to
their plugin's `main.py`.

## Quran text

The Arabic text is the **Tanzil Project** Uthmani text (https://tanzil.net),
fetched at run time from AlQuran Cloud. Tanzil's terms: the text may be
reproduced as long as it is not changed, Tanzil is credited, and a link to
tanzil.net is given. The plugin shows the text exactly as served. The one
adjustment is that AlQuran Cloud joins the Bismillah onto verse 1 of surahs
2–114 (except 9). The plugin shows that Bismillah as a heading above the surah
instead, without changing any letter of it or of the verse. The test suite
checks that every other ayah is byte-for-byte the provider's text.

If AlQuran Cloud is unreachable, the Uthmani text from the Quran.com API is
used instead.

## Translations

Translations come from the Tanzil.net translation collection, served by
AlQuran Cloud. They are shown unchanged, with the translator's name. Tanzil
allows them for non-commercial use, with attribution. Check each translation's
terms on tanzil.net before any commercial use.

QuranEnc translations come from https://quranenc.com through its API. Their terms:
used without changes, "Source: QuranEnc.com" shown with the translation name and
version number where the text appears, free for users, and errors reported to
them instead of corrected here. The plugin shows them with their footnotes.

## Audio

Recitations are **streamed** while you listen. No audio is packaged with the
plugin or kept on disk by it:

- AlQuran Cloud / Islamic Network CDN (`cdn.islamic.network`)
- Quran.com (`verses.quran.com`, `mirrors.quranicaudio.com`)
- EveryAyah.com (`everyayah.com`): Yasser ad-Dussary

The recordings belong to their reciters and publishers. The plugin plays
them from the addresses each provider's API returns, the same way their own
websites do. It does not redistribute them.

## Services

- AlQuran Cloud API (https://alquran.cloud/api): surah list, text,
  translations, audio editions, search. Free, no key.
- EveryAyah (https://everyayah.com): the reciter list and one MP3 per ayah. Free, no key.
- Quran.com API v4 (https://api-docs.quran.com): extra reciters and their
  styles, and the text fallback. Free, no key.

- QuranEnc API (https://quranenc.com/en/home#devs_api): more translations. Free,
  no key.

## References studied

These open-source projects were studied for features and behaviour. No code
was copied from them:

- [ibnuh/quran](https://github.com/ibnuh/quran) (MIT): verse-by-verse fallback
  through AlQuran Cloud, A–B repeat, sleep timer
- [Obscyra/quran-desktop](https://github.com/Obscyra/quran-desktop) (GPL-3.0)
- [voidwave/Quran](https://github.com/voidwave/Quran) (Apache-2.0)

## Everything else

Every other file is covered by the MIT licence in [`LICENSE`](LICENSE).
