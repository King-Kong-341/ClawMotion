# How to use ClawMotion

[Back to the overview](../README.md)

Just talk, the way you would to a friend sitting next to you. You don't need special commands.

## Things to say

| You want | Say for example |
|---|---|
| Open something | "Open Spotify", "I need my calendar" |
| Search | "Look for Blender tutorials on YouTube" |
| Move windows | "Put the editor on the left and Chrome on the right" |
| Change something | "Make this text bigger", "This is too loud" |
| Write | "Tell him that Friday doesn't work for me" |
| Files | "Rename the invoice to Rent January" |
| Ask | "What is this button for?", "What do you see on my screen?" |
| Be shown | "Show me with an arrow where Bluetooth is" |
| Let it do that | "Okay, you do it" |
| Several things | "Open the calculator and then close the browser" |
| Be reminded | "Remind me about the pizza in ten minutes" |
| Wait for something | "Tell me when the export is done" |
| Be watched | "Watch me and tell me if I make a mistake" |
| Keep a preference | "Remember, always use Outlook for email" |
| Hint for one program | "Remember for this program: Play is at the top left" |
| Take it back | "Undo what you just did" |

## Correct and stop

- **Correct it:** just say so. "No, the other one."
- **Stop right now:** press **Esc twice**, say "Stop", or click the red ■ on the bar. The emergency stop runs as a separate process, so it still works if the main program hangs.
- **Pause:** move the mouse or use the keyboard. ClawMotion waits and goes on once you have been still for about 1.5 seconds.

## Questions it asks

Before it deletes, sends or installs something, it asks. Answer "Yes" or "No", or press `Ctrl+Enter` or `Esc`. No answer within a minute means no. If sound is playing on your PC, say "Yes, do it", so that a video can't agree for you.

## The bar

![The bar in its five states](images/bar.png)

- **Click the bar** to type instead of talking.
- **Drag it** to move it. It remembers the place.
- **Microphone** closes the microphone completely. `Ctrl+Alt+Space` turns listening on and off.
- **✕** quits ClawMotion.

![The bar with its text field](images/typing.png)

Right-click the ClawMotion icon next to the clock for clicking speed, marker color, history, your wishes, what it learned and settings.

## It learns while you use it

ClawMotion remembers simple ways of operating your programs. If it needed a detour to find something and it worked in the end, it writes down the short way. Next time it can take that way directly.

- **It starts empty.** The folder `learned` fills up only from your own use, one readable text file per program.
- **Only things that stay the same:** opening, closing, switching, saving, exporting, settings.
- **Not your work:** building, drawing, writing or searching for something is not remembered. Neither is the text you type.
- **Say "No, that's wrong" or "Undo that"** right afterwards, and it forgets the way again.
- **It repairs itself.** If a remembered way no longer works, it looks for a new one in the same task and replaces the note. If it finds none, the note goes away.
- **It stays small.** Normally a few kilobytes, and never more than 0.5 GB.
- **Look at it or delete it:** right-click the icon next to the clock, **Open what I learned**. Delete a line and it is forgotten.

### Show it yourself

1. Say *"Watch, I'll show you how to export as PDF."*
2. Do it once, step by step.
3. Say *"Done."*

ClawMotion remembers the buttons, menu entries, shortcuts and opened programs you used. It does not keep what you type, only that you typed something. It learns nothing from chats and private programs. Say "Forget it" to cancel. After five minutes it stops by itself.

For each new note it asks Claude one small question in the background. To turn learning off, set `enabled = false` under `[learning]` in the settings.

## Tips

- One clear sentence works better than a long one with many conditions.
- Mute it during calls and conversations. That saves tokens and protects others.
- If it keeps missing in one program, give it a hint: "Remember for this program: ..."
