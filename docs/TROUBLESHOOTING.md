# Help

[Back to the overview](../README.md)

| Problem | What to do |
|---|---|
| **It doesn't hear me** | Check that the microphone on the bar isn't crossed out. In Windows sound settings, choose the right microphone as default. In Settings > Privacy & security > Microphone, allow desktop apps to use it |
| **It reacts to videos or music** | Use a headset, or mute it |
| **It misunderstands a word** | Add it under `[corrections]` in the [settings](SETTINGS.md) |
| **It interrupts me** | Raise `pause_long`, for example to `0.8` |
| **It ignores me** | Speak English and say clearly what should happen. Or start with "Computer" |
| **It clicks next to the target** | Give it a hint: "Remember for this program: ..." |
| **It can't control one window** | That window probably runs as administrator. This is blocked on purpose |
| **"Your Claude limit is reached"** | Simple commands still work. The rest works again at the time shown |
| **"Your Anthropic account has no credit"** | You signed in with a Console account or set `ANTHROPIC_API_KEY`. Use an account with a Claude plan, or add credit there |
| **"Claude Code is not on this PC"** | [Install Claude Code](https://code.claude.com/docs/en/setup), the command-line version, then open ClawMotion again |
| **The browser doesn't open for sign-in** | Quit ClawMotion with ✕ and open it again. Or open PowerShell, type `claude` and sign in there |
| **Errors about an unknown model or option** | Your Claude Code may be old. Update it with `claude update` or `winget upgrade Anthropic.ClaudeCode` |
| **Setup stops with an error** | Check your free space, then click **Try again**. If it says that the file is damaged, download or copy it again. Details are in `%LOCALAPPDATA%\Programs\ClawMotion\setup.log` |
| **Setup says another version is there** | Remove the older ClawMotion first |

## Questions

**Is it free?** ClawMotion is. You need a Claude plan from Anthropic.

**Does it work without internet?** Only simple commands such as volume or scrolling.

**Is it always recording?** The microphone is open while the bar says "listening". Sound is processed in memory and never saved. Mute closes the microphone completely.

**Can it work while I use the PC?** No. It uses the same mouse and keyboard, so it pauses when you move them.

**Which languages?** English only.

Still stuck? Please open an issue and describe what you said, which program was open and what happened. Leave out private details.
