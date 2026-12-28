# Inkhop

Give a channel, group chat or bot a hand-drawn icon that moves. Inkhop turns a layered SVG and a short motion recipe into an animated WebP, a GIF and a still PNG. It runs locally without an AI service.

<a href="samples/paper-plane/"><img src="samples/paper-plane/out/paper-plane.gif" width="112" alt="Announcements. A paper plane dips, banks and glides forward"></a>
<a href="samples/headset-cube/"><img src="samples/headset-cube/out/headset-cube.gif" width="112" alt="Listening group. A cube in headphones bobs twice to the beat"></a>
<a href="samples/round-face/"><img src="samples/round-face/out/round-face.gif" width="112" alt="Welcome bot. A smiling face hops and looks left and right"></a>
<a href="samples/pencil/"><img src="samples/pencil/out/pencil.gif" width="112" alt="Writing room. A pencil draws a curl"></a>
<a href="samples/clapper/"><img src="samples/clapper/out/clapper.gif" width="112" alt="Video team. A clapperboard snaps shut and springs back"></a>

**Give them ten seconds.** The plane banks, the headphones bounce, the face looks around, the pencil draws a curl and the clapper snaps shut. Each icon then rests again. Select an icon for its drawing, recipe and ready-to-use files in `out/`. All five [samples](samples/LICENSE.md) are free to reuse.

[Install](#install) · [OpenBot alerts on Mac](#openbot-alerts-on-mac) · [Set an icon with your main agent](#set-an-icon-with-your-main-agent) · [Check app compatibility](#app-compatibility)

## Install

You need Python 3.10 or newer, Git, and [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/). Pick one line:

```
uv tool install git+https://github.com/varunmoka28/inkhop@v0.2.0
pipx install git+https://github.com/varunmoka28/inkhop@v0.2.0
```

If your terminal then does not find `inkhop`, run `uv tool update-shell` or `pipx ensurepath` and open a new terminal.

Make your first icon from a sample:

```
git clone --branch v0.2.0 https://github.com/varunmoka28/inkhop
cd inkhop
inkhop make samples/pencil/pencil.json --out motion-out/pencil
```

Open `motion-out/pencil/pencil.webp` in a browser. The pencil rests about ten seconds between its moves.

### For AI agents

Copy the folder `skills/inkhop` into your agent's skills folder, or, with Node 22.20 or newer:

```
npx skills add varunmoka28/inkhop --skill inkhop
```

Then ask your agent for an icon, for example "make a bell icon that rings once".

### Update

New versions are listed under [Releases](https://github.com/varunmoka28/inkhop/releases). Run the install line again with the new version number and `--force` at the end.

## OpenBot alerts on Mac

The optional [Mac add-on](addons/openbot-mac/README.md) watches for new OpenBot question cards and requests marked `INKHOP ASK`. It chimes once, names the caller and reads the question. A silent card with a moving icon stays on screen. Click an agent card to open its chat. A channel card names the channel and thread for you to select in OpenBot. Dismissing a card never answers the question or grants approval.

**Mac preview.** This add-on has not been tested on macOS. It runs from the source folder and stays off until you start it. Use the Mac voice, supply local Kokoro Heart files or choose silent mode. For ordinary messages, give agents the [ASK and DONE rule](addons/openbot-mac/README.md#the-rule-for-your-agents). Command and file approval dialogs and sign-in prompts need a separate ASK message.

## Set an icon with your main agent

Inkhop makes the image files. Your main agent needs permission to use your chat app’s setup tools to apply them. It can reuse a finished sample or use the [Inkhop skill](skills/inkhop/SKILL.md) to make a new picture.

Try one of these requests in your main chat.

> Create an Announcements channel for the launch team. Use the paper plane from Inkhop as its picture. If the channel already exists, keep its current picture and show me the preview.

> Start a listening group with the music and podcast bots. Use the bouncing headphones as the group picture. Leave the bots’ own pictures alone.

> Create a welcome bot that helps new members find their way around. Give it the smiling face and show me its saved profile.

The agent can use [the finished WebP](samples/paper-plane/out/paper-plane.webp) directly. To change the gesture, edit [the recipe](samples/paper-plane/paper-plane.json) and run this from the repository folder.

```sh
inkhop make samples/paper-plane/paper-plane.json --out motion-out/announcements
```

Check the report and the 46 px frame sheet before applying the picture. Keep the subject inside the circle. In [OpenBot](https://github.com/openbot-hub/openbot), the next step depends on what you create.

| Create | Picture | What the main agent does |
| --- | --- | --- |
| [Channel](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/channel-agent-tools.ts#L70-L113) | [Paper plane](samples/paper-plane/out/paper-plane.webp) for announcements | Pass the local WebP path as `imagePath` to `create_channel`. For an approved change later, use `update_channel` with that channel’s ID and the new path. |
| [Group chat](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/channel-agent-tools.ts#L75-L90) | [Headphones](samples/headset-cube/out/headset-cube.webp) for a listening group | Create a shared channel with the chosen `memberAgentIds` and `imagePath`. A [sidebar folder](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/sidebar-tools.ts#L16-L21) only groups items and has no picture field. |
| [Bot](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/profile-tools.ts#L135-L151) | [Smiling face](samples/round-face/out/round-face.webp) for a welcome bot | [Create the agent](https://github.com/openbot-hub/openbot/blob/79a93d1e40771b01d4266ac4c465d01c0bc28d7d/src/backend/agent/profile-tools.ts#L60-L70) first. Check its profile, then call `update_profile` with the returned `agentId` and the local WebP path as `avatarPath`. |

Use a square WebP or PNG up to 512 KB for these OpenBot tools. Read back the saved picture and watch a full loop in the app. If the app flattens the animation, use the PNG. If the agent cannot change pictures, it can hand you the file to upload.

## App compatibility

We checked the picture settings in the source code of [these seven projects](https://github.com/abdshomad/awesome-openbot-as-grok-bot-alternatives). We haven't tested playback in the apps. The links below point to the exact versions reviewed, which may be newer than the copies in the collection.

| Project | Bot picture | Channel or group picture |
| --- | --- | --- |
| [OpenMausBot](https://github.com/milind-soni/OpenMausBot/blob/1aa6f5fc2855e8fad4aafe66b96208a261b2a83d/skills/animated-avatar/SKILL.md#L18) | Choose **Identity → Upload image** and try the GIF. Its own guide describes looping GIFs. The [upload code](https://github.com/milind-soni/OpenMausBot/blob/1aa6f5fc2855e8fad4aafe66b96208a261b2a83d/src/lib/avatar-picture.ts#L16-L36) also preserves animated WebP. | No separate picture field found in the [group creation form](https://github.com/milind-soni/OpenMausBot/blob/1aa6f5fc2855e8fad4aafe66b96208a261b2a83d/src/components/team/CreateGroupDialog.tsx#L29-L36). |
| [Rakazo web](https://github.com/elie222/rakazo/blob/e1279b9c01873a980600914832028f3fe4a47850/apps/web/src/pages/shell/bots/avatar-upload.ts#L15-L31) | Use the PNG. The web uploader saves a single frame. | [Group icons](https://github.com/elie222/rakazo/blob/e1279b9c01873a980600914832028f3fe4a47850/packages/ui-web/src/group-avatar.tsx#L17-L52) use member pictures. |
| [Grok Bot Reconstructed](https://github.com/b-nnett/grok-bot-0.18-reconstructed/blob/a9f633e09d49a85829b8236331b9e21f7e612634/frontend/src/recovered/features/agent-info/avatar-editor/model.ts#L116-L124) | The editor converts uploads to a still PNG. This is a separate project from the official Grok Bot. | Custom group upload unconfirmed. |
| [OpenGrokBot](https://github.com/wolfqing/OpenGrokBot/blob/d95990d326655718389ae34b9d4b202403f0e9f7/web/src/components/BotAvatar.tsx#L89-L126) | Draws a face from a seed and emoji. | [Group rows](https://github.com/wolfqing/OpenGrokBot/blob/d95990d326655718389ae34b9d4b202403f0e9f7/web/src/components/Sidebar.tsx#L197-L215) use the same built-in faces. |
| [CopilotKit OpenBot](https://github.com/CopilotKit/openbot/blob/b267acafb2f9aed9a8c8182c3fdb774f6b28ad63/app/src/components/bot-profile/profile.tsx#L52-L77) | Builds a picture from the bot’s avatar seed. | [Conversation pictures](https://github.com/CopilotKit/openbot/blob/b267acafb2f9aed9a8c8182c3fdb774f6b28ad63/app/src/components/channels/avatar.tsx#L113-L165) come from IDs or participants. |
| [MeetOpenBot](https://github.com/meetopenbot/openbot/blob/276c20ee2f171ddeb0622d349e59d71a77f086ad/src/plugins/storage/service.ts#L534-L552) | Reads an agent’s `image` setting. Display and playback depend on the client. | No dedicated picture field found in the [channel model](https://github.com/meetopenbot/openbot/blob/276c20ee2f171ddeb0622d349e59d71a77f086ad/src/services/plugins/domain.ts#L104-L121). |
| [Hardware OpenBot](https://github.com/ob-f/OpenBot/blob/75e7f8323c3be0e3e9360f5ca57d511eedbd34a6/README.md#L27) | Smartphone robotics project. | No chat avatar workflow applies. |

## What you get

| File | Use |
|---|---|
| `pencil.webp` | the icon, 192 px (or 272 px), lossless |
| `pencil.gif` | 128 px, for apps that take no moving WebP |
| `pencil.png` | one still picture, 512 px, for apps that show no movement |
| `pencil-46.png` | every picture at 46 px, to judge the movement at sidebar size |
| `pencil-report.json` | the result of each mark |

Some apps turn a moving picture into a still one. Try yours first.

## Make your own

1. Draw an SVG with `viewBox="0 0 100 100"` and a full flat background. Give every part that moves an `id`. Mark the thick outlines `class="ink-main"`.
2. Write a recipe next to it. [`samples/clapper/clapper.json`](samples/clapper/clapper.json) is a short example.
3. Run `inkhop make my-icon.json --out my-folder` and look at the 46 px sheet.

A recipe has tracks. A track names `parts` and the values that change, each as `[[frame, value], ...]` from frame 0 to the last frame, ending where it began:

| Field | Meaning |
|---|---|
| `x`, `y` | move, in drawing units |
| `rotate`, `scale` | turn in degrees, or resize, around `pivot` |
| `opacity` | 0 to 1 |
| `draw` | 0 to 1, how much of a line is drawn |
| `path` | the shape itself; every shape needs the same commands |
| `show` | `[from, to]`, the part is visible only then |
| `accent` | `true` for small extras such as sparks |

`frames` is the length of the gesture, `frame_ms` the time per picture (40 is good), `rest_ms` the rest.

## The checks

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

The GIF gets a smaller check: 128 by 128 px, at most 128,000 bytes, 2 to 50 pictures, an endless loop, and an end that matches the start. Its pictures and timing are not compared with the recipe. Its colours are reduced.

Passing does not make an icon good. Four questions need a person, or an agent that did not make the icon:

- **J1** What moves, and does it match the gesture?
- **J2** Is it still the same thing at rest and at the peak?
- **J3** Are there no cuts, gaps, halos or steps?
- **J4** Is it clear at 46 px?

## Limits

- Flat backgrounds only. No see-through icons.
- Rest loops only: one gesture, then a long rest.
- No gradients and no blur. A drawing that uses them fails mark A8.
- A drawing with hundreds of parts or many heavy effects can take minutes. There is no time limit, so do not run drawings from strangers on a server without one.
- Very faint or very small movements can be judged wrongly. Look at the result yourself.
- Tested on Linux with Python 3.12 only. macOS and Windows are not tested.
- Drawings with scripts, outside links or very large contents are refused. This is a safety measure, not a guarantee.
- Do not use characters or logos you have no right to.

## Help and faults

Report a fault under [Issues](https://github.com/varunmoka28/inkhop/issues), with the drawing, the recipe and the report file if you can share them. For a security problem, follow [SECURITY.md](SECURITY.md) instead.

## Test

From a copy of this repository:

```
python3 -m venv .venv
. .venv/bin/activate
pip install .
python tests/test_extras.py
python tests/test_make_check.py
for t in tests/fix/test_*.py; do python "$t" || break; done
```

## Licence

Code: [MIT](LICENSE). Samples: [CC0](samples/LICENSE.md).
