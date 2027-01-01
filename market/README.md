# Icon market

A free, open collection of moving icons for OpenBot and any app that shows an animated WebP.

- **Browse:** <https://icons-that-hop.vercel.app>, search by task and preview the motion. Select **GitHub** or **Copy link** for the selected file. In your own copy, open `index.html` to download files or copy an agent prompt.
- **Use from an app or bot:** read [catalogue.json](catalogue.json). Each icon has `name`, `title`, `about`, `words`, `author`, `license` and `path` (from the top of this repository).
- **Industries:** [industries.json](industries.json) maps each icon name to one or more industry keys. For example, `pollinator` belongs to both `farming` and `climate`.
- **Still avatars:** choose PNG in the gallery and select **GitHub**, or use `avatars/NAME.png`. The build exports the first frame of each icon. See [Grok Bot setup](../docs/GUIDE.md#set-a-grok-bot-avatar).

## Notification mascots

[The notification gallery](mascots/) is separate from the icon catalogue. It previews the [mascots-v1.0.0 artwork release](https://github.com/varunmoka28/inkhop/releases/tag/mascots-v1.0.0). It does not configure OpenBot.

To preview it locally, save `inkhop-mascots.zip` from the release. From the repository root, run:

```sh
python3 market/mascots/prepare.py /path/to/inkhop-mascots.zip
python3 -m http.server 8000 --bind 127.0.0.1
```

Open <http://127.0.0.1:8000/market/mascots/>. The script checks the archive digest before extracting the artwork. Serve `market/mascots/` including the generated `pack/` directory. Do not commit the extracted files.

## Games

[Games](games/) lists the game galleries, one link per game. Add the next game there.

[The Genshin gallery](genshin/) shows 26 characters with three moving icons each, and sample notification cards. It is unofficial fan art. The characters belong to HoYoverse, so these files are not CC0, not in the icon catalogue and not free to reuse. The files are in [genshin-agents](../genshin-agents/README.md). The gallery loads the motion from GitHub.

## Search and source

The page searches by keyword and by meaning. The meaning search is a ready table of word to icons, [semantic.json](semantic.json), made by `semantic.py` with the free model all-MiniLM-L6-v2 (Apache-2.0). No model runs in the browser. How the icons are drawn and moved: [source/](source/README.md).

## Add your icon

1. Fork this repository (your own copy).
2. Make the icon with InkHop, or any tool that writes a square, endlessly looping WebP of at most 512,000 bytes, 512 px and 120 frames.
3. Put two files in `entries/`: `your-icon.webp` and `your-icon.json`:

```json
{"title": "Your icon", "about": "What it does, in one line.", "words": ["chat", "team"], "author": "your name", "license": "CC0-1.0", "file": "your-icon.webp"}
```

4. Run `python3 -B market/build.py --check` (needs Pillow: `pip install "Pillow>=11"`). The `.json` file may be at most 4,096 bytes.
5. Open a pull request with those two files only. The maintainer looks at it, then assigns industry keys in `industries.json` and rebuilds the catalogue.

For the maintainer: a pull request that touches any other file, `build.py` and `template.html` included, is not an icon. Read it before running anything from it. The check cannot spot film or game characters, so look at every picture.

Your fork works on its own too: run `python3 -B market/build.py` and use your copy without sending anything back. The build also writes `stills/`, the first frame of every icon: the page shows these and plays only the icon you point at or tap.

Only share what you drew or may give away. No game or film characters, logos or private names. Icons here are [CC0](../icons/LICENSE.md): anyone may use them for anything.
