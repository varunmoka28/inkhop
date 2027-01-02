<h1 align="center">Inkhop guide</h1>

<a href="https://icons-that-hop.vercel.app/"><img width="100%" src="cover.webp" alt="InkHop. 24 illustrated tiles surround the InkHop name"></a>

<div align="center"><p><strong><a href="https://icons-that-hop.vercel.app/">Browse the gallery</a></strong> · <a href="../market/catalogue.json">3,656 free moving icons in the catalogue</a> · <a href="https://github.com/varunmoka28/inkhop/blob/main/icons/LICENSE.md">CC0</a></p><p>Pick a pencil for design, a rocket for releases or a bug for triage.</p></div><p><b>Search</b> → Choose a format. Select <b>GitHub</b> to open the file, or <b>Copy link</b> to share its GitHub page.</p><p>Need another icon? Give your agent the <a href="https://github.com/varunmoka28/inkhop/blob/main/market/source/README.md#make-a-new-moving-icon">code and script</a>, then describe what should move.</p>

Inkhop turns a layered SVG drawing and a short motion recipe into an animated WebP, a GIF and a still PNG. It runs on your computer without an AI service.

Start from a [sample](../samples/) with its drawing, recipe and quieter sidebar files, or [download the five loops](../samples/gallery/). They are [free to reuse](../samples/LICENSE.md).

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#from-drawing-to-motion">How it works</a> ·
  <a href="#set-an-icon-with-your-main-agent">Set an icon</a> ·
  <a href="#channel-icon-library">Channel icons</a> ·
  <a href="#icon-market">Icon market</a> ·
  <a href="#openbot-alerts-on-mac">Mac alerts</a> ·
  <a href="#app-compatibility">App compatibility</a> ·
  <a href="#limits">Limits</a>
</p>

## Install

You need Python 3.10 or newer, Git, and [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/). Choose one installer.

```sh
uv tool install git+https://github.com/varunmoka28/inkhop@v0.7.0
pipx install git+https://github.com/varunmoka28/inkhop@v0.7.0
```

If your terminal then does not find `inkhop`, run `uv tool update-shell` or `pipx ensurepath` and open a new terminal.

Try the pencil first.

```sh
git clone --branch v0.7.0 https://github.com/varunmoka28/inkhop
cd inkhop
inkhop make samples/pencil/pencil.json --out motion-out/pencil
```

Open `motion-out/pencil/pencil.webp` in a browser. It starts still. After about ten seconds the pencil moves.

### For AI agents

Copy [`skills/inkhop`](../skills/inkhop/) into your agent’s skills folder. With Node 22.20 or newer you can also use this command.

```sh
npx skills add varunmoka28/inkhop --skill inkhop
```

Then ask your agent for an icon, for example "make a bell icon that rings once".

<details>
<summary>Update an earlier install</summary>

New versions are listed under [Releases](https://github.com/varunmoka28/inkhop/releases). Run the install line again with the new version number and `--force` at the end.

</details>

## From drawing to motion

<img src="../samples/gallery/pencil.gif" align="right" width="96" alt="The pencil preview, drawing its curl">

Watch the tip of the pencil. As it moves, the line underneath it grows. The [drawing](../samples/pencil/pencil.svg) gives each moving part a name. Here are the three labels with the shapes omitted.

```xml
<path id="curl" class="ink-main" ... />
<g id="pencil"> ... </g>
<g id="spark"> ... </g>
```

The [recipe](../samples/pencil/pencil.json) tells each part when to move. In this excerpt, `[3, 0]` means the sparks are invisible by frame 3. By frame 31 they’re back at full opacity.

```json
{
  "frame_ms": 40,
  "frames": 36,
  "rest_ms": 9900,
  "tracks": [
    {"parts": ["spark"], "accent": true, "opacity": [[0,1],[3,0],[27,0],[31,1],[36,1]]}
  ]
}
```

| Part | What happens |
|---|---|
| `spark` | fades out by frame 3 and returns between frames 27 and 31 |
| `curl` | is rubbed out by frame 6, then drawn again up to frame 27 |
| `pencil` | swings back to the start of the curl, follows the line as it appears and ends with a small hop |

**Timing.** The first picture is held for 9.9 seconds (`rest_ms`). Then come 36 frames of 40 milliseconds each. The last four already look like the resting picture, so the finished file moves for 1.28 seconds and stays still for 10.06 seconds.

The [gallery script](../samples/gallery/make_gallery.py) keeps the same GIF frames and changes only their timing. The pencil now draws a curl every second.

The original sidebar animation looks like this at 46 pixels. The numbers tell you when each frame appears.

<p align="center">
  <a href="../samples/pencil/out/pencil-46.png"><img src="../samples/pencil/out/pencil-46.png" width="700" alt="Contact sheet of the pencil icon at 46 pixels: at rest, the curl disappears, the pencil draws it again, then settles"></a>
</p>

**Checks.** `make` measures nine things, among them size, a clean loop, ink inside the circle and movement you can see at 46 px. The pencil [report](../samples/pencil/out/pencil-report.json) passes all nine. Passing does not make an icon good, so someone who did not make it should also look.

**Pencil files** · [WebP](../samples/pencil/out/pencil.webp) · [GIF](../samples/pencil/out/pencil.gif) · [still PNG](../samples/pencil/out/pencil.png) · [46 px sheet](../samples/pencil/out/pencil-46.png) · [drawing](../samples/pencil/pencil.svg) · [recipe](../samples/pencil/pencil.json)

<details>
<summary>What each file is for</summary>

| File | Use |
|---|---|
| `pencil.webp` | the icon, 192 px (a recipe can ask for 272 px), lossless |
| `pencil.gif` | 128 px, for apps that take no moving WebP |
| `pencil.png` | one still picture, 512 px, for apps that show no movement |
| `pencil-46.png` | every picture at 46 px, to judge the movement at sidebar size |
| `pencil-report.json` | the result of each check |

Some apps turn a moving picture into a still one. Try yours first.

</details>

## Make your own

1. Draw an SVG with `viewBox="0 0 100 100"` and a full flat background. Give every part that moves an `id`. Mark the thick outlines `class="ink-main"`.
2. Write a recipe next to it. The [clapper recipe](../samples/clapper/clapper.json) is a short example.
3. Run `inkhop make my-icon.json --out my-folder` and look at the 46 px sheet.

<details>
<summary>Recipe fields</summary>

Each track names the `parts` it moves. Write each change as `[[frame, value], ...]` and finish in the starting pose.

| Field | Meaning |
|---|---|
| `x`, `y` | move, in drawing units |
| `rotate`, `scale` | turn in degrees, or resize, around `pivot` |
| `opacity` | 0 to 1 |
| `draw` | 0 to 1, how much of a line is drawn |
| `path` | change the shape using the same path commands throughout |
| `show` | `[from, to]`, the part is visible only then |
| `accent` | `true` for small extras such as sparks |

`frames` is the length of the gesture, `frame_ms` the time per picture (40 is good), `rest_ms` the rest.

</details>

<details>
<summary>The nine checks and the four questions</summary>

`make` checks nine marks. A1, A2, A3, A5 and A7 are read from the finished file. A4 compares the file with the drawing and recipe. A6, A8 and A9 also use the drawing and recipe.

To check a finished file again, run `inkhop check my-icon.webp --recipe my-icon.json`. Without the recipe, A4, A6, A8 and A9 are not fully checked.

| Mark | Question |
|---|---|
| A1 | right format and size |
| A2 | at most 512,000 bytes |
| A3 | loops for ever, and ends as it begins |
| A4 | every picture matches the recipe |
| A5 | all ink stays inside the circle |
| A6 | the movement can be seen at 46 px |
| A7 | gesture of 0.7 to 1.5 s, rest of 9 to 15 s |
| A8 | main lines are thick enough at 46 px |
| A9 | no pause that nobody asked for |

For GIFs, Inkhop checks the dimensions (128 × 128 px), size (up to 128,000 bytes), frame count (2 to 50), infinite looping and matching first and last frames. Its pictures and timing are not compared with the recipe. Its colours are reduced.

Ask someone else to watch the loop and answer four questions.

- **J1** What moves, and does it match the gesture?
- **J2** Is it still the same thing at rest and at the peak?
- **J3** Are there no cuts, gaps, halos or steps?
- **J4** Is it clear at 46 px?

</details>

## Set a Grok Bot avatar

In the [gallery](https://icons-that-hop.vercel.app/market/), choose **PNG avatar · Grok Bot** and select **GitHub**. Save the PNG from the file page. On desktop, open a Bot you own, click its picture in the Bot details, choose **Upload**, adjust the crop and select **Set avatar**. See [Grok Bot’s instructions](https://docs.grok.com/grok-bot/bots).

InkHop exports a still first frame below the 25 MB upload limit. A live Grok Bot upload remains untested. The notification cards below belong to the OpenBot add-on for Mac.

## Set an icon with your main agent

Inkhop makes the image files. Your main agent needs permission to use your chat app’s setup tools to apply them. It can reuse a finished sample or use the [Inkhop skill](../skills/inkhop/SKILL.md) to make a new picture.

### Channel pictures are the main agent’s job

In OpenBot, only the main agent makes and installs the InkHop picture of a channel. It does this by default, without being asked, in the turn that opens the channel. It does the same for any channel it finds without a picture.

- Other agents, channel leads and media teams do not draw, request, review or set a channel picture. They may still make their own agent icon.
- A picture the owner chose stays.
- Work in the channel never waits for the picture.

This is an instruction in the [Inkhop skill](../skills/inkhop/SKILL.md), so your main agent needs that skill. The `inkhop` command itself does not watch or change channels.

### Requests to try

Try one of these requests in your main chat.

```text
Create an Announcements channel for the launch team. Use the paper plane from Inkhop as its picture. If the channel already exists, keep its current picture and show me the preview.
```

```text
Start a listening group with the music and podcast bots. Use the bouncing headphones as the group picture. Leave the bots’ own pictures alone.
```

```text
Create a welcome bot that helps new members find their way around. Give it the smiling face and show me its saved profile.
```

The agent can use [the finished WebP](../samples/paper-plane/out/paper-plane.webp) directly. To change the gesture, edit [the recipe](../samples/paper-plane/paper-plane.json) and run this from the repository folder.

```sh
inkhop make samples/paper-plane/paper-plane.json --out motion-out/announcements
```

Check the report and the 46 px frame sheet before applying the picture. Keep the subject inside the circle. Read back the saved picture and watch a full loop in the app. If the app flattens the animation, use the PNG. If the agent cannot change pictures, it can hand you the file to upload.

<details>
<summary>What the agent does in OpenBot</summary>

In [OpenBot](https://github.com/openbot-hub/openbot), the next step depends on what you create. Use a square WebP or PNG up to 512 KB for these tools.

| Create | Picture | What the main agent does |
| --- | --- | --- |
| [Channel](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/channel-agent-tools.ts#L70-L113) | [Paper plane](../samples/paper-plane/out/paper-plane.webp) for announcements | Pass the local WebP path as `imagePath` to `create_channel`. For an approved change later, use `update_channel` with that channel’s ID and the new path. |
| [Group chat](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/channel-agent-tools.ts#L75-L90) | [Headphones](../samples/headset-cube/out/headset-cube.webp) for a listening group | Create a shared channel with the chosen `memberAgentIds` and `imagePath`. A [sidebar folder](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/sidebar-tools.ts#L16-L21) only groups items and has no picture field. |
| [Bot](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/profile-tools.ts#L135-L151) | [Smiling face](../samples/round-face/out/round-face.webp) for a welcome bot | [Create the agent](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/profile-tools.ts#L60-L70) first. Check its profile, then call `update_profile` with the returned `agentId` and the local WebP path as `avatarPath`. |

</details>

## Channel icon library

[`icons/`](../icons/) holds finished channel pictures you can download and reuse: animated WebP files, their drawings and the code that makes them. The [index](../icons/README.md) shows every one, and explains how to change an icon or add a new one. The artwork is [CC0](../icons/LICENSE.md).

## Icon market

- [Browse the icon market](https://icons-that-hop.vercel.app): select **AI mascots** or choose an industry and search by task. Hover or tap to preview the motion.
- [Add your icon](../market/README.md#add-your-icon): share one you drew.

## OpenBot alerts on Mac

The optional [Mac add-on](../addons/openbot-mac/README.md) watches for new OpenBot question cards and requests marked `INKHOP ASK`. It chimes once, names the caller and reads the question. A silent card with a moving icon stays on screen. Click an agent card to open its chat. A channel card names the channel and thread for you to select in OpenBot. Dismissing a card never answers the question or grants approval.

**Mac preview.** Two silent tries with made-up test cards have been done on one real Mac. Clicks on channel cards and sound have not been tried there. It runs from the source folder and stays off until you start it. Use the Mac voice, supply local Kokoro Heart files or choose silent mode. For ordinary messages, give agents the [ASK and DONE rule](../addons/openbot-mac/README.md#the-rule-for-your-agents). Command and file approval dialogs and sign-in prompts need a separate ASK message.

## App compatibility

We checked the picture settings in the source code of [these seven projects](https://github.com/abdshomad/awesome-openbot-as-grok-bot-alternatives). We haven't tested playback in the apps.

<details>
<summary>Results for bot, channel and group pictures</summary>

The links below point to the exact versions reviewed, which may be newer than the copies in the collection.

| Project | Bot picture | Channel or group picture |
| --- | --- | --- |
| [OpenMausBot](https://github.com/milind-soni/OpenMausBot/blob/1aa6f5fc2855e8fad4aafe66b96208a261b2a83d/skills/animated-avatar/SKILL.md#L18) | Choose **Identity → Upload image** and try the GIF. Its own guide describes looping GIFs. The [upload code](https://github.com/milind-soni/OpenMausBot/blob/1aa6f5fc2855e8fad4aafe66b96208a261b2a83d/src/lib/avatar-picture.ts#L16-L36) also preserves animated WebP. | No separate picture field found in the [group creation form](https://github.com/milind-soni/OpenMausBot/blob/1aa6f5fc2855e8fad4aafe66b96208a261b2a83d/src/components/team/CreateGroupDialog.tsx#L29-L36). |
| [Rakazo web](https://github.com/elie222/rakazo/blob/e1279b9c01873a980600914832028f3fe4a47850/apps/web/src/pages/shell/bots/avatar-upload.ts#L15-L31) | Use the PNG. The web uploader saves a single frame. | [Group icons](https://github.com/elie222/rakazo/blob/e1279b9c01873a980600914832028f3fe4a47850/packages/ui-web/src/group-avatar.tsx#L17-L52) use member pictures. |
| [Grok Bot Reconstructed](https://github.com/b-nnett/grok-bot-0.18-reconstructed/blob/a9f633e09d49a85829b8236331b9e21f7e612634/frontend/src/recovered/features/agent-info/avatar-editor/model.ts#L116-L124) | The editor converts uploads to a still PNG. This is a separate project from the official Grok Bot. | Custom group upload unconfirmed. |
| [OpenGrokBot](https://github.com/wolfqing/OpenGrokBot/blob/d95990d326655718389ae34b9d4b202403f0e9f7/web/src/components/BotAvatar.tsx#L89-L126) | Draws a face from a seed and emoji. | [Group rows](https://github.com/wolfqing/OpenGrokBot/blob/d95990d326655718389ae34b9d4b202403f0e9f7/web/src/components/Sidebar.tsx#L197-L215) use the same built-in faces. |
| [CopilotKit OpenBot](https://github.com/CopilotKit/openbot/blob/b267acafb2f9aed9a8c8182c3fdb774f6b28ad63/app/src/components/bot-profile/profile.tsx#L52-L77) | Builds a picture from the bot’s avatar seed. | [Conversation pictures](https://github.com/CopilotKit/openbot/blob/b267acafb2f9aed9a8c8182c3fdb774f6b28ad63/app/src/components/channels/avatar.tsx#L113-L165) come from IDs or participants. |
| [MeetOpenBot](https://github.com/meetopenbot/openbot/blob/276c20ee2f171ddeb0622d349e59d71a77f086ad/src/plugins/storage/service.ts#L534-L552) | Reads an agent’s `image` setting. Display and playback depend on the client. | No dedicated picture field found in the [channel model](https://github.com/meetopenbot/openbot/blob/276c20ee2f171ddeb0622d349e59d71a77f086ad/src/services/plugins/domain.ts#L104-L121). |
| [Hardware OpenBot](https://github.com/ob-f/OpenBot/blob/75e7f8323c3be0e3e9360f5ca57d511eedbd34a6/README.md#L27) | Smartphone robotics project. | No chat avatar workflow applies. |

</details>

## Limits

- Flat backgrounds only. No see-through icons.
- `inkhop make` produces one gesture followed by a rest. To rebuild the five continuous previews, run `python samples/gallery/make_gallery.py` from the repository with Pillow and NumPy installed.
- No gradients and no blur. A drawing that uses them fails mark A8.
- A drawing with hundreds of parts or many heavy effects can take minutes. There is no time limit, so do not run drawings from strangers on a server without one.
- Very faint or very small movements can be judged wrongly. Look at the result yourself.
- The `inkhop` command is tested on Linux with Python 3.12 only. macOS and Windows are not tested.
- Drawings with scripts, outside links or very large contents are refused. This is a safety measure, not a guarantee.
- Do not use characters or logos you have no right to.

## Help and faults

Report a fault under [Issues](https://github.com/varunmoka28/inkhop/issues), with the drawing, the recipe and the report file if you can share them. For a security problem, follow [SECURITY.md](../SECURITY.md) instead.

## Test

<details>
<summary>Run the tests from a copy of this repository</summary>

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install .
python tests/test_extras.py
python tests/test_make_check.py
for t in tests/fix/test_*.py; do python "$t" || break; done
```

</details>

## Licence

The code uses the [MIT licence](../LICENSE). The sample artwork, recipes and icons are [CC0](../samples/LICENSE.md). The channel icon library has [its own note](../icons/LICENSE.md): artwork and recipes are CC0, its code is MIT.
