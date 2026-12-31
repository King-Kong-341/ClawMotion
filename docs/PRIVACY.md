# Privacy and safety

[Back to the overview](../README.md)

## What leaves your PC

| | Leaves your PC? |
|---|---|
| Sound from your microphone | **No.** It is turned into text on your PC and not saved |
| What you said, as text | **Yes**, to Anthropic, unless a simple built-in rule handles it |
| Conversations near the microphone | **Yes, as text.** ClawMotion needs Claude to decide what is meant for it |
| Titles of open windows, names of buttons | **Yes**, with a request |
| Picture of the active window or the screen | **When needed**, for example when a button can't be found by name |
| Your remembered wishes and recent requests | **Yes**, so that "undo that" makes sense |
| Ways it learned by itself | **Yes**, the ones for the open program, with a request |
| Passwords | ClawMotion never enters them. But anything visible in a window can be on a picture |
| Usage statistics to the makers of ClawMotion | **No.** There are none |

Anthropic handles this data under the terms and privacy settings of your own Claude account.

**Other people:** tell them when ClawMotion is listening, or mute it. In many places recording or transcribing others without consent is not allowed.

## Programs it keeps private

The contents of programs and windows listed under `[private]` in the settings are never sent: no title, no button names, no picture. What you say while such a window is open is still sent, and so is the file name of the active program. The list contains many password managers, banks and payment services, but it cannot know all of them. **Please add your own bank** before you start. See [Settings](SETTINGS.md).

## What is stored on your PC

All of it is in `%LOCALAPPDATA%\Programs\ClawMotion\app`:

- `logs\<date>.jsonl`: times, token counts and kinds of actions.
- `logs\history.json`: your last 60 requests and what was done. Typed text is not stored, only its length. You can delete it: right-click the icon next to the clock, **Clear history**.
- `logs\heard.json`: up to 40 corrected mishearings.
- `profiles\wishes.txt`: your remembered wishes.
- `learned\<program>.txt`: simple ways of operating a program that worked, for example `save under another name = key f12; (enter text); key enter`. The folder starts empty. What you typed is not stored there, and nothing is learned from chat programs and private programs. File names and personal words are filtered out, but no filter is perfect. The folder never gets bigger than 0.5 GB. You can read, change or delete the files at any time.

**When you show it something** ("Watch, I'll show you how to ..."), ClawMotion notices the buttons you click and the shortcuts you press until you say "done", at most five minutes. To tell shortcuts from typing it has to notice key presses during that time. Typed text is not kept, only that something was typed. A single letter pressed on its own outside a text field counts as a shortcut and is kept. Outside a lesson no key presses are noted.

Pictures are kept in memory only, never on disk. For questions like "What did I just do?" it keeps up to 60 small pictures of the last five minutes, also only in memory.

Your sign-in belongs to your own Claude Code and is stored by it. ClawMotion does not read or copy it. Never share the `logs` and `learned` folders.

## Whose Claude account is used?

Only yours. ClawMotion starts the Claude Code on your PC, with your sign-in. There is no key, password or account in the code or in the setup. We searched both, including every file inside the setup and all earlier versions of the code. We also ran the installed app with an empty Claude folder, like on a new PC: it asked for a sign-in, did nothing without one and used 0 tokens.

**If you use an API key:** when the Windows environment variable `ANTHROPIC_API_KEY` is set on your PC, Claude Code can use that key, and then you pay per use. If you want to use your plan instead, remove the variable.

## What is blocked

These rules are in the program itself ([safety.py](../app/safety.py)), not just a request to the AI:

- entering passwords
- buying and paying
- administrator rights and programs that run with them
- security settings such as the firewall
- typing into Command Prompt, PowerShell and other terminals
- starting downloaded programs by address or path

Deleting, sending, installing and overwriting needs your yes. You can switch this question off with `ask_first = false`, but we don't recommend it.

## What can still go wrong

- **It can misunderstand you** and click the wrong thing.
- **Text on the screen can try to trick it.** A web page could contain hidden instructions. ClawMotion is told to treat such text as content and not as orders, and the blocks above still apply, but no protection of this kind is perfect.
- **Word-based blocks have gaps.** A dangerous button with an unusual name may not be recognized.

So watch what it does, save your work, and press **Esc twice** when something looks wrong.

## Report a problem

Please open an issue. Remove names, window titles and other private details first, and never attach the `logs` or `learned` folder.
