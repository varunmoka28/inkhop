# Icon market

A free, open collection of moving icons for OpenBot and any app that shows an animated WebP.

- **Browse:** <https://varunmoka28.github.io/inkhop/market/>, search a word, download. In your own copy, open `index.html`.
- **Use from an app or bot:** read [catalogue.json](catalogue.json). Each icon has `name`, `title`, `about`, `words`, `author`, `license` and `path` (from the top of this repository).

## Add your icon

1. Fork this repository (your own copy).
2. Make the icon with InkHop, or any tool that writes a square, endlessly looping WebP of at most 512,000 bytes, 512 px and 120 frames.
3. Put two files in `entries/`: `your-icon.webp` and `your-icon.json`:

```json
{"title": "Your icon", "about": "What it does, in one line.", "words": ["chat", "team"], "author": "your name", "license": "CC0-1.0", "file": "your-icon.webp"}
```

4. Run `python3 -B market/build.py --check` (needs Pillow: `pip install "Pillow>=11"`). The `.json` file may be at most 4,096 bytes.
5. Open a pull request with those two files only. The maintainer looks at it, then rebuilds the catalogue.

For the maintainer: a pull request that touches any other file, `build.py` and `template.html` included, is not an icon. Read it before running anything from it. The check cannot spot film or game characters, so look at every picture.

Your fork works on its own too: run `python3 -B market/build.py` and use your copy without sending anything back.

Only share what you drew or may give away. No game or film characters, logos or private names. Icons here are [CC0](../icons/LICENSE.md): anyone may use them for anything.
