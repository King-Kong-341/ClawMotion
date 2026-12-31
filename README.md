![ClawMotion](docs/images/banner.png)

![Windows 11](https://img.shields.io/badge/Windows-11-0078D4) ![English](https://img.shields.io/badge/Language-English-2ea44f) ![Speech recognition on your PC](https://img.shields.io/badge/Speech_recognition-on_your_PC-D97757) [![MIT license](https://img.shields.io/badge/License-MIT-lightgrey)](LICENSE)

**Say what you want, and your PC does it.** ClawMotion looks at the active window and then clicks, types and opens things for you, in almost any Windows program. Speech recognition runs on your PC. The thinking is done by Claude, through your own Claude plan.

### [⬇ Download ClawMotion for Windows 11](https://github.com/King-Kong-341/ClawMotion/releases/latest/download/ClawMotion-Setup.exe)

Free and open source, about 650 MB, everything it needs is inside.

## How much of my Claude limit does it use?

**Only a little.** ClawMotion uses the Claude plan you already have, there is nothing extra to pay. Our estimate for a **Pro** plan, with one spoken request per minute:

| Time in use | Spoken requests | 5-hour limit | Weekly limit |
|---|---|---|---|
| 30 minutes | 30 | **2 to 3%** | less than 1% |
| 1 hour | 60 | **4 to 5%** | about 1% or less |
| 2 hours | 120 | **8 to 10%** | about 1%, at most 2% |

Listening quietly uses nothing, and simple commands such as "Scroll down" often don't either. Long tasks use more. How this was measured: [Token use](docs/TOKENS.md).

## Install in three steps

1. **Open** the downloaded file `ClawMotion-Setup.exe`.
2. **Click Install.** No administrator rights needed.
3. **Talk.** When the bar at the bottom says "listening", say: *"Open the calculator."*

You need Windows 11, a microphone and [Claude Code](https://code.claude.com/docs/en/setup) with a Claude plan that includes it, such as Pro or Max. If you are already signed in to Claude Code, ClawMotion uses that sign-in. If not, your browser opens Anthropic's sign-in page. If Claude Code is missing, the setup installs it from Anthropic.

![Setup window](docs/images/setup.png)

Windows may show a warning, because the setup is not code-signed. [What it means, and every step in detail](docs/INSTALL.md).

## What it does

- **Listens while you work.** No wake word needed. It starts on the first task while you are still saying the second.
- **Understands meaning, not commands.** "This is way too loud" turns the volume down. "I need to work something out real quick" opens the calculator.
- **Works in normal programs.** Browsers, Office, Explorer, Blender, FL Studio and most others. There are no recorded scripts.
- **Shows you things.** Ask "Where do I export this?" and it circles the button.
- **Watches along.** "Tell me when the export is done." "Remind me in ten minutes."
- **Learns while you use it.** It remembers simple ways that worked, like where a program hides its export. You can also show it a way yourself: "Watch, I'll show you how to ..." The notes start empty, stay readable and you can delete them.
- **Can take things back.** "Undo what you just did."
- **Is easy to stop.** Press **Esc twice**, say "Stop", or move the mouse and it pauses.

![A circle around the Export button with a short note](docs/images/explain.png)

*Illustration drawn with the app's own markers and note window.*

## What gets installed

| | Where it comes from |
|---|---|
| ClawMotion | Included in the setup |
| Python and all packages it needs | Included in the setup, only for ClawMotion |
| Speech recognition | Included in the setup, runs on your PC |
| Claude Code (command-line version) | Uses the one on your PC. If it is missing, the setup installs it from Anthropic |

ClawMotion goes into one folder of your Windows account and shows up under Installed apps, where you can remove it again. It needs about 3.5 GB of free space during setup and about 1.5 GB afterwards.

## Things you can say

| | |
|---|---|
| "This is way too loud" | Turns the volume down |
| "Put the editor on the left and Chrome on the right" | Arranges your windows |
| "Rename the invoice to Rent January" | Finds and renames the file |
| "Where do I export this?" | Circles the button |
| "Tell me when the export is done" | Watches and lets you know |
| "Undo what you just did" | Takes it back |

More examples: [How to use it](docs/USAGE.md).

## The bar

![The bar in its five states](docs/images/bar.png)

## How it works

1. Your PC turns your voice into text.
2. Simple commands are done right away. Everything else goes to Claude, through the Claude Code on your PC.
3. Every action passes a safety check in the program code before it runs.
4. ClawMotion looks at the result and tries another way if something didn't work.

More, with a diagram: [How it works](docs/HOW_IT_WORKS.md).

## Can I trust it?

You are about to let a program listen and use your mouse. You should be careful, so here is what you can check:

- **All code is here**, including the source of the setup program ([installer/Setup.cs](installer/Setup.cs)). You can [build the setup yourself](docs/INSTALL.md#build-the-setup-yourself).
- **Nearly everything is included.** The setup contains Python, all packages and speech recognition, unchanged from their publishers and checked against checksums fixed in this repository. Only Claude Code is not included: ClawMotion uses the one on your PC. The setup also checks itself and stops if the file is damaged.
- **Your voice stays on your PC.** Only the recognized text goes to Claude, with window titles, button names and sometimes a picture. **This includes conversations near the microphone.** Read [Privacy and safety](docs/PRIVACY.md) before you install.
- **Your own Claude account, nobody else's.** There is no key, password or account inside ClawMotion. Without your own sign-in, Claude doesn't answer.
- **No server of ours, no telemetry.** ClawMotion itself only talks to Anthropic, apart from the programs and websites you ask it to open.
- **Some things are blocked in code:** entering passwords, paying, administrator rights, security settings and typing into terminals.
- **It asks first** before deleting, sending or installing.
- **It can be removed cleanly** in Windows Settings > Apps.

It is a young project and it does make mistakes. Watch what it does, and don't use it for anything where a wrong click would be serious.

## Known limits

- English only.
- Windows 11 only, tested on very few computers so far.
- The setup is not code-signed, so Windows may show a warning. See [Install](docs/INSTALL.md#windows-protected-your-pc).
- Games against the clock and very small click targets often go wrong.
- Programs running as administrator cannot be controlled. That is intentional.

## All guides

| | |
|---|---|
| [Install](docs/INSTALL.md) | Every step, update, uninstall |
| [How to use it](docs/USAGE.md) | What you can say, the bar, how to stop it |
| [Help](docs/TROUBLESHOOTING.md) | When something doesn't work |
| [Privacy and safety](docs/PRIVACY.md) | What leaves your PC and what is blocked |
| [Settings](docs/SETTINGS.md) | Every setting explained |
| [Token use](docs/TOKENS.md) | How much of your Claude plan it uses |
| [How it works](docs/HOW_IT_WORKS.md) | Diagram and the most important files |
| [Comparison with Skydive](docs/COMPARISON.md) | Differences, and when each one fits |
| [Changelog](docs/CHANGELOG.md) | What changed |

Something is wrong or missing? [Open an issue](../../issues). Security problem? See [SECURITY](.github/SECURITY.md). Want to help? See [CONTRIBUTING](.github/CONTRIBUTING.md).

## What is in this repository

| Folder | Content |
|---|---|
| `app` | The program |
| `installer` | Builds the setup file |
| `docs` | The guides |

## Legal

Independent project. Not affiliated with, endorsed by, reviewed by or sponsored by Anthropic or OpenAI. ClawMotion controls the Claude Code you installed yourself. Your use of it is subject to Anthropic's terms. "Claude" is a trademark of Anthropic, "ChatGPT" and "OpenAI" of OpenAI. Code: [MIT](LICENSE). Components and their licenses: [COMPONENTS](docs/COMPONENTS.md).
