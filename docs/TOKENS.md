# How many tokens does it use?

[Back to the overview](../README.md)

**In short:** plan for roughly **8,000 new tokens per spoken request** on average. Short tasks need about 1,500 to 3,500, long ones with many looks at the screen need several times that.

## Measured numbers

From the activity log of one PC over two days, 197 requests, including test sessions. Your numbers will differ.

| | Tokens |
|---|---|
| New tokens per request (input and output), average | about 8,200 |
| Reused tokens per request (cached), average | about 47,000 |
| One question to Claude with a picture, typical | about 3,000 new, 70 to 170 of them output |
| One question without a picture, typical | up to about 1,400 new |

Cached tokens are parts Claude has already read, such as the instructions. They weigh much less than new ones.

About a quarter of the requests (54 of 197) turned out to be talk that was not meant for the PC. ClawMotion now drops clear small talk on your PC, before anything is sent. It is careful: a single word it doesn't know as everyday talk is enough to ask Claude. So some talk still costs tokens, and it's best to **mute the microphone during conversations**. The numbers above were measured before this change.

## What a request can cost

| Example | Roughly |
|---|---|
| "Turn the volume down", "Scroll down", "Open the calculator" | often 0, handled on your PC. With other wording, one small question |
| "What is this button for?" | one question with a picture, about 3,000 |
| "Rename the invoice to Rent January" | one or two questions, about 1,500 to 5,000 |
| A task with ten looks at the screen | 20,000 to 30,000 |
| Waiting for something ("Tell me when it's done") | a small picture question from time to time, at most 100 a day |

These examples are estimates based on the measured numbers.

## And my plan?

Usage counts toward the limits of your Claude plan, together with your other use of Claude. Anthropic doesn't publish a fixed number of tokens per plan, so we can't promise how many hours you get. ClawMotion tells you when a limit is close. Simple commands keep working after that.

## How it saves

- It uses the small, fast Claude Haiku first. Claude Sonnet takes over for precise aiming, programming and creative work. Claude Opus only steps in when the others are stuck.
- Simple commands never leave your PC.
- Clear small talk is dropped on your PC.
- It plans several steps at once, also across dialogs, so it needs fewer looks at the screen.
- Pictures are sent only when needed, and an unchanged picture isn't sent twice.
- After your last request it waits quietly. Silence costs nothing.

## See and lower your own use

The number on the bar counts from zero each time you open the app. Point at it to see the last request, reused tokens and what starting up cost.

To use less: mute it when you don't need it, set `always_on = false` so it only reacts to "Computer", or set `assist = false`. See [Settings](SETTINGS.md).
