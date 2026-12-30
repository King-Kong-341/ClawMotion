# How many tokens does it use?

[Back to the overview](../README.md)

**In short:** at Anthropic's API list prices, an average spoken request would be worth **about 1.5 to 2 US cents**. You don't pay that amount. It uses the limits of the Claude plan you already have, and many simple commands use nothing at all.

## Is that a lot?

| Compared by API list price | Worth about |
|---|---|
| "Scroll down", "Turn the volume down" | often $0, handled on your PC |
| One average ClawMotion request | $0.014 to $0.022 |
| 100 ClawMotion requests | $1.40 to $2.20 |
| One day of programming with Claude Code, average per developer | [$13, according to Anthropic](https://code.claude.com/docs/en/costs) |

So one average day of programming with Claude Code is worth as much as roughly 600 to 900 spoken requests.

Most of the saving comes from choosing the right model for each step. The same tokens, priced for one model only:

| Model | Per request | |
|---|---|---|
| **ClawMotion's mix** (two thirds Haiku, one third Sonnet, 1% Opus) | **$0.014 to $0.022** | |
| Everything with Claude Sonnet | $0.029 to $0.046 | about 2 times as much |
| Everything with Claude Opus | $0.058 to $0.093 | about 4 times as much |

**How we calculated this:** 209 requests with 1,031 answers from Claude, December 28 to 30, 2026, one PC, including test sessions and starting the app, at Anthropic's [prices](https://platform.claude.com/docs/en/about-claude/pricing) of December 30, 2026. The low figure counts all new input at the normal price, the high one at the price for storing it for an hour. The model comparison is a calculation, not a second test: another model might need more or fewer steps. We don't have measurements of other voice control programs, so we don't claim to use less than they do.

## Measured numbers

From the same 209 requests. Your numbers will differ.

| | Tokens |
|---|---|
| New tokens per request (input and output), average | about 9,300 |
| Reused tokens per request (cached), average | about 54,000 |
| One question to Claude with a picture, typical | about 3,000 new, 70 to 170 of them output |
| One question without a picture, typical | up to about 1,400 new |

Cached tokens are parts Claude has already read, such as the instructions. At list prices they cost 5 to 10% of new ones.

In an earlier count, about a quarter of the requests (54 of 197) turned out to be talk that was not meant for the PC. ClawMotion now drops clear small talk on your PC, before anything is sent. It is careful: a single word it doesn't know as everyday talk is enough to ask Claude. So some talk still costs tokens, and it's best to **mute the microphone during conversations**. Nearly all of the numbers above were measured before this change.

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

Usage counts toward the limits of your Claude plan, together with your other use of Claude. Anthropic doesn't publish a fixed number of tokens per plan, so we can't promise how many hours you get, and list prices can't be converted into a share of your plan. ClawMotion tells you when a limit is close. Simple commands keep working after that.

## How it saves

- It uses the small, fast Claude Haiku first. Claude Sonnet takes over for precise aiming, programming and creative work. Claude Opus only steps in when the others are stuck.
- Simple commands never leave your PC.
- Clear small talk is dropped on your PC.
- It plans several steps at once, also across dialogs, so it needs fewer looks at the screen.
- Pictures are sent only when needed, and an unchanged picture isn't sent twice.
- After your last request it waits quietly. Silence costs nothing.

## Lower your own use

To use less: mute it when you don't need it, set `always_on = false` so it only reacts to "Computer", or set `assist = false`. See [Settings](SETTINGS.md). The local log notes the tokens of every request, see [Privacy and safety](PRIVACY.md).
