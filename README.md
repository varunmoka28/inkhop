<p align="center"><img src="docs/mosaic.svg" width="100%" alt="InkHop: a mosaic of moving hand-drawn tiles. Icons for agents and agent channels."></p>

<p align="center"><i>Spot the right bot before you read its name.</i></p>

<p align="center"><a href="#-icons-for-agents-and-agent-channels"><b>Bots and channels</b></a> · <a href="#-notification-cards"><b>Notification bar</b></a> · <a href="#motion-snapshots"><b>Motion snapshots</b></a> · <a href="docs/GUIDE.md"><b>Guide</b></a></p>

[Browse 3,506 free icons](https://icons-that-hop.vercel.app/market/) · [Get a PNG for Grok Bot](docs/GUIDE.md#set-a-grok-bot-avatar) · [See InkHop in OpenBot](https://icons-that-hop.vercel.app/market/#examples)

## 🎨 Icons for agents and agent channels

Give a writing bot a [pencil](samples/pencil/out/pencil.webp) and an announcements channel a [paper plane](samples/paper-plane/out/paper-plane.webp). Download the WebP and set it as the bot avatar or channel picture. Apps that do not play animated WebP may show only the first frame.

In OpenBot, a main agent that has the InkHop skill makes and installs the picture of each new channel. [How it works](docs/GUIDE.md#channel-pictures-are-the-main-agents-job).

### AI mascots

<p align="center"><img src="market/entries/claude-fox.webp" width="90" alt="Claude fox"> <img src="market/entries/codex-terminal.webp" width="90" alt="Codex terminal"> <img src="market/entries/chatgpt-sprout.webp" width="90" alt="ChatGPT sprout"> <img src="market/entries/gemini-twins.webp" width="90" alt="Gemini twins"> <img src="market/entries/dot-beats.webp" width="90" alt="Dot beats"> <img src="market/entries/grok-racer.webp" width="90" alt="Grok racer"></p>

Select **AI mascots** in the [gallery](https://icons-that-hop.vercel.app/market/) to see all 21 characters. These are unofficial InkHop drawings. To find an icon by task, choose one of 33 industries and search within it.

### Genshin fan art

<p align="center"><img src="genshin-agents/hu/icon.webp" width="90" alt="Hu Tao"> <img src="genshin-agents/zhongli/icon.webp" width="90" alt="Zhongli"> <img src="genshin-agents/furina/icon.webp" width="90" alt="Furina"> <img src="genshin-agents/nahida/icon.webp" width="90" alt="Nahida"> <img src="genshin-agents/ganyu/icon.webp" width="90" alt="Ganyu"> <img src="genshin-agents/xiao/icon.webp" width="90" alt="Xiao"></p>

26 characters with three variations each, moved by their own skills and stories: [genshin-agents](genshin-agents/README.md). Unofficial fan art. The characters belong to HoYoverse and these files are not CC0.

### Inside a real OpenBot sidebar

The BMAD team has its own folder. Manny, Paige and Indie each have a different badge. The envelope marks Codex. These are screenshots from a working setup.

<table>
<tr><th>Pinned agents</th><th>BMAD team</th><th>Channels and teams</th></tr>
<tr>
<td align="center"><img src="docs/openbot-agents.jpg" width="170" alt="Two pinned agents"><br><img src="docs/openbot-codex.jpg" width="92" alt="Codex with an envelope avatar"></td>
<td align="center"><img src="docs/openbot-roles.png" width="115" alt="Manny, Paige and Indie in the BMAD team"></td>
<td align="center"><img src="docs/openbot-bmad.jpg" width="348" alt="BMAD team and side agents"><br><img src="docs/openbot-channels.jpg" width="348" alt="Departments, task channels and archive folders"></td>
</tr>
</table>

### How the icons move

<p align="center"><img src="docs/agents.svg" width="100%" alt="Example: four agents and four channels, each with its own moving icon"></p>

<p align="center"><i>Illustrated OpenBot sidebar. <a href="https://icons-that-hop.vercel.app/market/#examples">See the animated examples</a>.</i></p>

<table>
<tr><td align="center" width="20%"><img src="samples/gallery/pencil.gif" width="120" alt="A pencil drawing a curl"></td><td align="center" width="20%"><img src="samples/gallery/paper-plane.gif" width="120" alt="A paper plane flying"></td><td align="center" width="20%"><img src="samples/gallery/round-face.gif" width="120" alt="A smiling face"></td><td align="center" width="20%"><img src="samples/gallery/headset-cube.gif" width="120" alt="A cube with headphones"></td><td align="center" width="20%"><img src="samples/gallery/clapper.gif" width="120" alt="A film clapper snapping"></td></tr>
<tr><td align="center" width="20%"><img src="icons/bell-hop/bell-hop.webp" width="120" alt="A bell ringing"></td><td align="center" width="20%"><img src="icons/card-fan/card-fan.webp" width="120" alt="A fan of cards"></td><td align="center" width="20%"><img src="icons/globe-tap/globe-tap.webp" width="120" alt="A pointer tapping a globe"></td><td align="center" width="20%"><img src="icons/two-bubbles/two-bubbles.webp" width="120" alt="Two chat bubbles bumping"></td><td align="center" width="20%"><img src="icons/puzzle-hands/puzzle-hands.webp" width="120" alt="Hands joining a puzzle"></td></tr>
</table>

<p align="center"><a href="market/catalogue.json">3,506 free moving icons in the catalogue</a></p>

<table>
<tr>
<td width="50%" valign="top"><h3>Pick one</h3><p>Preview the motion. Download the file or copy a prompt for your agent. <a href="https://icons-that-hop.vercel.app/">Open the gallery</a></p></td>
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
uv tool install git+https://github.com/varunmoka28/inkhop@v0.7.0
git clone --branch v0.7.0 https://github.com/varunmoka28/inkhop
cd inkhop
inkhop make samples/pencil/pencil.json --out motion-out/pencil
```

Open `motion-out/pencil/pencil.webp` in a browser.

</details>

## Motion snapshots

The pencil draws a curl, hops and settles. These are frames from the 46 px sidebar preview. The numbers show when each frame appears.

<p align="center"><a href="samples/pencil/out/pencil-46.png"><img src="samples/pencil/out/pencil-46.png" width="700" alt="The pencil at rest, drawing a curl and returning to its starting position"></a></p>

<p align="center"><a href="samples/paper-plane/out/paper-plane-46.png">Paper plane frames</a> · <a href="samples/clapper/out/clapper-46.png">Clapperboard frames</a> · <a href="docs/GUIDE.md">Make your own</a></p>

## 🔔 Notification cards

**Notification bar for OpenBot on Mac · Hop on. Hop off.**

A question hops on: “May I publish the draft?” Click the card to open the chat, or dismiss the reminder to make it hop off. Dismissing a reminder never approves the draft. The optional add-on shows completed jobs silently.

<p align="center"><img src="docs/cards.svg" width="420" alt="Example pop-up cards: three questions waiting, grouped into new and already seen"></p>

<p align="center"><i>Illustration, not a screenshot. The real cards look different.</i></p>

<table>
<tr>
<td width="50%" valign="top"><h3>Questions call you</h3><p>Approval, review or answer: one chime, then the question in a voice. Or run it silent.</p></td>
<td width="50%" valign="top"><h3>Finished jobs stay quiet</h3><p>A <b>Completed</b> card shows up without a sound.</p></td>
</tr>
<tr>
<td width="50%" valign="top"><h3>One click</h3><p>An agent chat opens in OpenBot. For a channel, the card names it and you pick it, or you allow InkHop to open it.</p></td>
<td width="50%" valign="top"><h3>Yours alone</h3><p>Reads OpenBot’s database without changing it. It stays offline unless you add a list or voice program that uses the network.</p></td>
</tr>
</table>

> **Preview.** For OpenBot on Mac only. Two silent tries with made-up test cards have been done on one real Mac. Those tries did not cover clicks on channel cards or sound, and an OpenBot update can break it.

<details>
<summary><b>Set up the cards</b></summary>

You need Apple’s Command Line Tools (`xcode-select --install`).

```sh
git clone --branch main https://github.com/varunmoka28/inkhop
cd inkhop/addons/openbot-mac
python3 inkhop_alerts.py build-app
python3 inkhop_alerts.py check
python3 inkhop_alerts.py run
```

`check` looks without sound or cards. `run` turns alerts on; add `--silent` for cards only. Press Ctrl+C to stop.

Then give your agents [the rule for questions and finished jobs](addons/openbot-mac/README.md#the-rule-for-your-agents). Everything else is in the [add-on guide](addons/openbot-mac/README.md).

</details>

## Agents with an Archon personality

Seven personality profiles (Venti, Zhongli, Raiden Shogun, Nahida, Furina, Mavuika, the Tsaritsa). A profile sets temperament, values and ways of working, and no technical skill: your agent gets only the skills you name. A region turns active once you have an agent from it.

```sh
uv tool install git+https://github.com/varunmoka28/inkhop@v0.7.0
inkhop agency create zhongli --name Ledger --requirements "Keep our release checklist and say what is still open." --skill spreadsheets --out my-agents
inkhop agency create zhongli --name Archivist --requirements "File our decisions so anyone can find them." --out my-agents
inkhop agency list --out my-agents
```

Each agent is a folder with `AGENTS.md` and `agent.json`. Ledger has one skill, Archivist has none, and only Liyue is active. The command writes these files and starts no agent. To let a bot do this for you, give it the text of `inkhop agency creator`.

These are unofficial fan profiles; the characters belong to HoYoverse.

## More

[Full guide](docs/GUIDE.md) · [Add your icon](market/README.md#add-your-icon) · [App compatibility](docs/GUIDE.md#app-compatibility) · [Limits](docs/GUIDE.md#limits) · [Report a fault](https://github.com/varunmoka28/inkhop/issues) · [Security](SECURITY.md)

Code: [MIT](LICENSE). Sample art and icons, except the Genshin fan art: [CC0](samples/LICENSE.md) ([channel icons](icons/LICENSE.md)).
