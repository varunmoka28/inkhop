<p align="center"><img src="docs/mosaic.svg" width="100%" alt="InkHop: a mosaic of moving hand-drawn tiles. Icons for agents and agent channels."></p>

<p align="center"><i>Moving icons for your agents and agent channels. And a tap on the shoulder when one needs you.</i></p>

<p align="center"><a href="#-icons-for-agents-and-agent-channels"><b>Agent icons</b></a> · <a href="#-notification-cards"><b>Notification cards</b></a> · <a href="https://icons-that-hop.vercel.app/"><b>Gallery</b></a> · <a href="docs/GUIDE.md"><b>Guide</b></a></p>

## 🎨 Icons for agents and agent channels

Give each agent a face and each channel a picture, so you can tell who is who at a glance. Download the WebP and set it as the picture. Some apps show only the still first frame.

<p align="center"><img src="docs/agents.svg" width="100%" alt="Example: four agents and four channels, each with its own moving icon"></p>

<p align="center"><i>An example with made-up names, in the style of an OpenBot sidebar.</i></p>

<table>
<tr><td align="center" width="20%"><img src="samples/gallery/pencil.gif" width="120" alt="A pencil drawing a curl"></td><td align="center" width="20%"><img src="samples/gallery/paper-plane.gif" width="120" alt="A paper plane flying"></td><td align="center" width="20%"><img src="samples/gallery/round-face.gif" width="120" alt="A smiling face"></td><td align="center" width="20%"><img src="samples/gallery/headset-cube.gif" width="120" alt="A cube with headphones"></td><td align="center" width="20%"><img src="samples/gallery/clapper.gif" width="120" alt="A film clapper snapping"></td></tr>
<tr><td align="center" width="20%"><img src="icons/bell-hop/bell-hop.webp" width="120" alt="A bell ringing"></td><td align="center" width="20%"><img src="icons/card-fan/card-fan.webp" width="120" alt="A fan of cards"></td><td align="center" width="20%"><img src="icons/globe-tap/globe-tap.webp" width="120" alt="A pointer tapping a globe"></td><td align="center" width="20%"><img src="icons/two-bubbles/two-bubbles.webp" width="120" alt="Two chat bubbles bumping"></td><td align="center" width="20%"><img src="icons/puzzle-hands/puzzle-hands.webp" width="120" alt="Hands joining a puzzle"></td></tr>
</table>

<p align="center"><a href="https://icons-that-hop.vercel.app/"><b>Browse the gallery →</b></a> · <a href="market/catalogue.json">1,141 free moving icons in the catalogue</a></p>

<table>
<tr>
<td width="50%" valign="top"><h3>Pick one</h3><p>Search, preview and download. Free to reuse. <a href="https://icons-that-hop.vercel.app/">Open the gallery</a></p></td>
<td width="50%" valign="top"><h3>Make your own</h3><p>Draw a picture, say what moves, run one command. <a href="docs/GUIDE.md#make-your-own">See how</a></p></td>
</tr>
<tr>
<td width="50%" valign="top"><h3>Ask your agent</h3><p>Say “make a bell icon that rings once”. <a href="skills/inkhop/SKILL.md">Get the skill</a></p></td>
<td width="50%" valign="top"><h3>Channel pictures</h3><p>Ready-made moving pictures for channels and groups. <a href="icons/README.md">See them all</a></p></td>
</tr>
</table>

<p align="center"><img src="docs/how-it-works.svg" width="100%" alt="Draw a picture, describe what moves, and get a moving icon"></p>

<details>
<summary><b>Make your first icon</b></summary>

You need Python 3.10 or newer, Git and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install git+https://github.com/varunmoka28/inkhop@v0.3.0
git clone --branch v0.3.0 https://github.com/varunmoka28/inkhop
cd inkhop
inkhop make samples/pencil/pencil.json --out motion-out/pencil
```

Open `motion-out/pencil/pencil.webp` in a browser.

</details>

## 🔔 Notification cards

**Why they exist:** agents work while you do something else, and a question buried in a busy sidebar stops the work. A card brings that question to the top of your screen and keeps it there until it is closed, so nothing waits on you unnoticed.

<p align="center"><img src="docs/cards.svg" width="420" alt="Example pop-up cards: three questions waiting, grouped into new and already seen"></p>

<p align="center"><i>Example cards with made-up names and icons from the gallery. The public download still draws a simpler card.</i></p>

<table>
<tr>
<td width="50%" valign="top"><h3>Questions call you</h3><p>Approval, review or answer: one chime, then the question in a voice. Or run it silent.</p></td>
<td width="50%" valign="top"><h3>Finished jobs stay quiet</h3><p>A <b>Completed</b> card shows up without a sound.</p></td>
</tr>
<tr>
<td width="50%" valign="top"><h3>One click</h3><p>An agent chat opens at once. For a channel, the card names it and you pick it in OpenBot.</p></td>
<td width="50%" valign="top"><h3>Yours alone</h3><p>Reads OpenBot’s database without changing it and sends nothing over the network.</p></td>
</tr>
</table>

> **Preview.** For OpenBot on Mac only. The published add-on has not yet been checked on a real Mac, and an OpenBot update can break it.

<details>
<summary><b>Set up the cards</b></summary>

You need Apple’s Command Line Tools (`xcode-select --install`).

```sh
git clone --branch main https://github.com/varunmoka28/inkhop
cd inkhop/addons/openbot-mac
swiftc cards.swift -o inkhop-cards
python3 inkhop_alerts.py check
python3 inkhop_alerts.py run
```

`check` looks without sound or cards. `run` turns alerts on; add `--silent` for cards only. Press Ctrl+C to stop.

Then give your agents [the two-line rule](addons/openbot-mac/README.md#the-rule-for-your-agents). Everything else is in the [add-on guide](addons/openbot-mac/README.md).

</details>

## More

[Full guide](docs/GUIDE.md) · [Add your icon](market/README.md#add-your-icon) · [App compatibility](docs/GUIDE.md#app-compatibility) · [Limits](docs/GUIDE.md#limits) · [Report a fault](https://github.com/varunmoka28/inkhop/issues) · [Security](SECURITY.md)

Code: [MIT](LICENSE). Sample art and icons: [CC0](samples/LICENSE.md) ([channel icons](icons/LICENSE.md)).
