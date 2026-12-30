# Notification mascots: 16 characters, 24 actions

**Draft design by Codex.** This is a reminder for a future implementation. It does not install assets, change OpenBot, start a watcher or enable notifications.

At 46 pixels the person should recognize the sender. A second glance should show why the agent needs attention. For example, a Codex robot can hold a stamp above a page to request approval. The stamp never lands: the user has not said yes.

## Starting point

- [InkHop v0.4.0](https://github.com/varunmoka28/inkhop/releases/tag/v0.4.0) ships a marketplace and a [Mac add-on](../addons/openbot-mac/README.md). Its public card window uses five fallback GIFs. The marketplace's 19 motion patterns animate individual icons. They do not identify a notification's sender or task.
- A separate card prototype has four action scenes: approval, question, review and completion. Confirm the target build before changing it. The public add-on and that prototype differ.
- The separate industry gallery preview has 21 mascot icons, each with a single motion. This plan covers 16 notification identities. It does not assign model-specific actions to generic provider icons. One mascot icon is not a set of 24 actions. Reuse an existing silhouette wherever possible. Do not count minor recolors or changes in timing as new actions.
- The character sketches are paused. No complete pack has been rendered or accepted. The target is **384 distinct loops**, not 384 more entries in the general icon catalogue. GIF and WebP exports of the same loop count once.

## Character direction

These are working names for original InkHop artwork, not official brand assets. Choose one design per identity before rendering. Keep any existing public icon slugs working. An alias must not silently change a user's chosen avatar.

| Route | Working name | Sketch | Reconcile with the gallery preview |
| --- | --- | --- | --- |
| Claude | Cider | Amber fox | claude-fox |
| Codex | Byte | Blue terminal robot | codex-terminal |
| Dot | Plum | Violet orb | Keep the headphones from dot-beats |
| Gemini | Twirl | Paired stars | gemini-twins |
| Grok | Bandit | Raccoon | grok-racer |
| DeepSeek | Skiff | Blue whale | Decide between the whale and deepseek-diver before batch work |
| Qwen | Quill | Folded lilac bird | qwen-quail |
| Local model | Sprig | Green seedling | Use local-model as the reference, not chatgpt-sprout |
| GPT / ChatGPT | Pip | Mint octopus | Distinguish the ChatGPT sprout from the OpenAI octopus |
| Mistral | Gust | Windblown cloud | mistral-breeze |
| Llama | Tuft | Cream alpaca | llama-scout |
| Kimi | Luna | Midnight cat | kimi-mooncat |
| Copilot | Scout | Aviator frog | copilot-aviator |
| Perplexity | Ponder | Teal owl | Reconcile with perplexity-sleuth and avoid the Anthropic owl |
| GLM | Poppy | Red ladybug | Prefer glm-firefly over the ladybug sketch |
| Gemma | Facet | Blue gemstone | gemma-geode |

Keep the thick round ink outlines, warm paper backgrounds and flat fills. Use distinct silhouettes, expressive eyes and one large prop per action. Avoid tiny lettering, logos and unrelated movement. Use only original or appropriately licensed artwork. Check rights and attribution separately before publishing any third-party material.

## Action storyboard

The four notification meanings for the pilot are **approval, question, review and completed**. The other 20 actions need explicit activity data. A loop must never change a question's status.

| Group | Action key | Key pose and motion |
| --- | --- | --- |
| Needs input | approval | Raise a stamp, lower it and hover above the paper. |
| Needs input | question | Toss a question mark, catch it and tilt the head. |
| Needs input | review | Sweep a magnifier over a document and lean back. |
| In progress | thinking | Look up, tap the chin and light a small bulb. |
| In progress | working | Type with alternating hands and a small head bob. |
| In progress | searching | Scan left and right with binoculars. |
| Interrupted | waiting | Glance at a watch and tap one foot. |
| Interrupted | blocked | Push against a barrier, compress and spring back. |
| Interrupted | error | Recoil from a cracked tile and steady it. |
| Progress and results | retrying | Wind a circular arrow back, release it and reset. |
| Progress and results | progress | Advance a marker along a track without indicating completion. |
| Progress and results | completed | Crouch, jump and land as a check draws itself. |
| Preparation | reading | Follow the page with the eyes and turn one leaf. |
| Preparation | writing | Draw a curling ink stroke and lift the pencil. |
| Preparation | planning | Arrange three notes into a sequence. |
| Engineering | testing | Dip a strip into a flask and inspect the bubbles. |
| Engineering | debugging | Track a small bug and catch it under a cup. |
| Engineering | building | Stack blocks and straighten the top one. |
| Connections | connecting | Bring two plugs together, then pulse the cable. |
| Interrupted | paused | Set down the tool and hold a still pose beside two bars. |
| Transfer | uploading | Lift a parcel from a tray into a cloud. |
| Transfer | downloading | Catch a parcel as it drops from a cloud into a tray. |
| Connections | listening | Cup an ear and follow two soft sound ripples. |
| Transfer | handoff | Pass a folder to a second hand and release it. |

## How a card selects artwork

1. Preserve an explicit user or channel artwork override. Otherwise prefer the actual sender's trusted runtime or model metadata. If absent, consult a configured mapping keyed by server and stable agent ID. A channel lead is not necessarily the sender.
2. Keep product, provider and model identifiers separate. For example, OpenAI alone cannot distinguish Codex from ChatGPT. Never infer the model from a display name, message body, question, secret prompt or answer. Use Sprig for an explicitly local model. Unknown or ambiguous senders retain the existing fallback.
3. Map approval to approval, answer to question, review to review, and a verified completion to completed. Only accept extra activities from an allowlist. Extra activity cannot mark a pending decision complete or override an approval. Do not create a new spoken alert for an activity-only change.
4. Look up a bundled file by a validated pair of identifiers. Never use a path or URL from a feed. Keep the existing icon if a file is missing or cannot be decoded. Use a meaningful still when the user requests reduced motion.
5. Keep notification identity, eligibility, read marks, dismissal, restore, privacy, routing and sound independent of artwork. A change of model must not ring twice or revive a dismissed question. Keep completed cards silent.

## Build and verification plan

- [ ] **Confirm the integration point.** Compare the intended OpenBot version with the public Mac add-on. Document the sender fields actually available for direct chats, channels and completions. Where metadata is missing, test the fallback first.
- [ ] **Approve a small sample.** Start with Claude, Codex and Dot across the four existing actions. Draw the rest pose and peak before the intervening frames. Check the 12 examples at 46 px and at the card's 72 px display size. Measure render time and bytes per format before scaling up.
- [ ] **Build reusable parts.** Separate each character's silhouette, face, hands and props from its action timeline. Use a small anticipation, one clear action, a readable hold and a return to the opening pose. Let eyes lead and props follow. Keep idle motion subtle. Approval must never look granted.
- [ ] **Render off-device.** Use the [ClaudeAnimationBase guide](https://github.com/JohnHeibel/ClaudeAnimationBase/blob/0ac8bf2b31942376cb6b8c4074715595d512acd2/ANIMATION_GUIDE.md) for staging and frame review. The reference toolkit uses p5.js, p5.brush and Puppeteer Core. InkHop can render original vector frames with Python, resvg and Pillow. Use Chrome and FFmpeg for previews as needed. Keep development tools off the notification runtime.
- [ ] **Export and inspect.** Produce 384 animated WebPs, matching GIFs for the existing Mac image view, and stills for reduced motion. Build a manifest with the character ID, action, dimensions, duration, fallback and relative asset paths. Verify every pair exists once, decodes, moves, loops cleanly and stays inside the safe crop.
- [ ] **Build a preview.** Filter by mascot or action. Show the opening, peak and return frames at 46 px beside a card-size loop. Include pause, reduced motion and keyboard controls. Make download formats explicit. Keep this collection separate from generic marketplace icons.
- [ ] **Test on an isolated server.** Use synthetic records only. Exercise missing and malformed fields, provider ambiguity, same-name agents, channel overrides, aliases, offline recovery, dismissal after a restore request, restart and failed image loads. Confirm no extra calls, approvals or messages. Compare the public add-on's existing tests before and after the change.
- [ ] **Verify on a separate Mac before release.** Linux rendering cannot certify native playback, focus, accessibility, resizing, sleep or wake. Check those on an authorized test Mac. Confirm card clicks and dismissal still work with motion disabled.
- [ ] **Hand off for manual installation.** Provide a versioned asset pack, a compatibility note and rollback steps. Preserve existing mappings and preferences. Do not modify a running OpenBot installation as part of this PR.

**Storage estimate:** reserve 100 MB for animation exports until the pilot gives measured sizes. The rough 41 MB estimate for both formats comes from simpler existing icons. It excludes dependencies, source art, stills, temporary frames and build caches. No paid rendering service is required by the proposed workflow.

**Related work:** [dismissals and deleted messages](https://github.com/varunmoka28/inkhop/pull/1) and [full question wording](https://github.com/varunmoka28/inkhop/pull/2). Track the restore-on-outage bug separately. A new picture does not fix a lost card.
