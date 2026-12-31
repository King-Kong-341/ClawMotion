# How many tokens does it use?

[Back to the overview](../README.md)

**In short:** on a Claude **Pro** plan, half an hour of normal use takes about **2 to 3% of your 5-hour limit**. Listening quietly takes nothing.

## How much of my limit does it use?

With one spoken request per minute, on the Pro plan:

| Time in use | Spoken requests | 5-hour limit | Weekly limit |
|---|---|---|---|
| 30 minutes | 30 | **2 to 3%** | less than 1% |
| 1 hour | 60 | **4 to 5%** | about 1% or less |
| 2 hours | 120 | **8 to 10%** | about 1%, at most 2% |
| 4 hours | 240 | **16 to 20%** | about 2%, at most 4% |

Your use depends on what you ask for:

- **Less:** simple commands such as "Scroll down" often use nothing, because your PC handles them. Pauses use nothing.
- **More:** long tasks, precise aiming, creative work and conversations near the microphone. The busiest half hour in our log would have taken about 5% of the 5-hour limit.

Larger plans have higher limits, so the share is smaller there. We only measured Pro.

**How we measured this:** on December 30, 2026 we sent Claude the same amount and the same mix of models as about 108 average requests, and read the plan limits before and after. The 5-hour limit went from 13% to 21%, the weekly limit from 66% to 67%. An average request comes from the activity log of one PC: 209 requests with 1,031 answers from Claude, December 28 to 30, 2026, including test sessions. This includes a little other use of the same account at that time. The limits are only shown in whole percent, so the weekly numbers are rough. The table is calculated from this one measurement. Anthropic can change the limits at any time.

## Why it doesn't use more

ClawMotion picks a model for each step: two thirds of the answers come from the small Claude Haiku, one third from Sonnet and only 1% from Opus. Compared by Anthropic's [price list](https://platform.claude.com/docs/en/about-claude/pricing), the same tokens would weigh about **2 times as much** with Sonnet alone and about **4 times as much** with Opus alone. That is a calculation, not a second test.

We haven't measured other voice control programs, so we don't claim to use less than they do.

## Measured numbers

From the same 209 requests. Your numbers will differ.

| | Tokens |
|---|---|
| New tokens per request (input and output), average | about 9,300 |
| Reused tokens per request (cached), average | about 54,000 |
| One question to Claude with a picture, typical | about 3,000 new, 70 to 170 of them output |
| One question without a picture, typical | up to about 1,400 new |

Cached tokens are parts Claude has already read, such as the instructions. In Anthropic's price list they count 5 to 10% of new ones.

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

Usage counts toward the limits of your Claude plan, together with your other use of Claude. Anthropic doesn't publish a fixed number of tokens per plan, so the percentages above are a guide, not a promise. ClawMotion tells you when a limit is close. Simple commands keep working after that.

## How it saves

- It uses the small, fast Claude Haiku first. Claude Sonnet takes over for precise aiming, programming and creative work. Claude Opus only steps in when the others are stuck.
- Simple commands never leave your PC.
- Clear small talk is dropped on your PC.
- It plans several steps at once, also across dialogs, so it needs fewer looks at the screen.
- It remembers simple ways that worked, so it can skip the detour next time. Each new note costs one small question.
- Pictures are sent only when needed, and an unchanged picture isn't sent twice.
- After your last request it waits quietly. Silence costs nothing.

## Lower your own use

To use less: mute it when you don't need it, set `always_on = false` so it only reacts to "Computer", or set `assist = false`. See [Settings](SETTINGS.md). The local log notes the tokens of every request, see [Privacy and safety](PRIVACY.md).
