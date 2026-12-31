# How it works

[Back to the overview](../README.md)

```mermaid
flowchart LR
    A[Microphone] --> B[Speech recognition<br>on your PC]
    B --> C{Simple command?}
    C -- yes --> F[Safety check]
    C -- no --> D[Claude Code<br>on your PC]
    D <--> E[Claude<br>at Anthropic]
    D --> F
    F -- allowed --> G[Mouse, keyboard,<br>windows]
    F -- needs your yes --> H[Question]
    F -- blocked --> I[Refused]
    H -- yes --> G
    G --> J{Did it work?}
    J -- no --> D
```

## Step by step

1. **Listening.** [Silero VAD](https://github.com/snakers4/silero-vad) notices when somebody speaks. [Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) turns the sound into text. Both run on your PC. Sentences that are not English are dropped.
2. **Simple commands** such as volume, scrolling or opening a program are done directly, without Claude.
3. **Everything else goes to Claude**, together with the names of the buttons and fields in the active window. A picture is added only when it is needed.
4. **Claude answers with short action lines**, for example "press this button" or "type this text". ClawMotion starts with the first line while the rest is still arriving. That is why it feels quick.
5. **Every action passes a safety check** before it runs. The check is ordinary program code, so nothing Claude writes can skip it. See [Privacy and safety](PRIVACY.md).
6. **ClawMotion looks again.** If something didn't work, Claude gets the new state and tries another way.

## Which Claude model does what

| Model | Used for |
|---|---|
| Claude Haiku | Most requests, because it is quick and light |
| Claude Sonnet | Precise aiming, programming and creative tasks |
| Claude Opus | Only when a task is still stuck |

## Why the emergency stop still works when something hangs

It runs as a separate process. Pressing **Esc twice** stops all input even if the main program has frozen.

## The most important files

| File | What it does |
|---|---|
| [`app/main.py`](../app/main.py) | Starts everything and leads through a task |
| [`app/listening.py`](../app/listening.py) | Listening and speech recognition |
| [`app/router.py`](../app/router.py) | Simple commands without Claude |
| [`app/brain.py`](../app/brain.py), [`app/prompts.py`](../app/prompts.py) | Connection to Claude and its instructions |
| [`app/connection.py`](../app/connection.py) | Finds your Claude Code and starts its sign-in |
| [`app/watching.py`](../app/watching.py), [`app/win.py`](../app/win.py) | Reads windows, buttons and pictures |
| [`app/actions.py`](../app/actions.py) | Carries out actions |
| [`app/safety.py`](../app/safety.py), [`app/safety_words.toml`](../app/safety_words.toml) | What is blocked and what needs your yes |
| [`app/emergency_stop.py`](../app/emergency_stop.py) | Emergency stop |
| [`app/learning.py`](../app/learning.py) | Remembers simple ways that worked, in the folder `app/learned` |
| [`app/teaching.py`](../app/teaching.py) | Turns something you show it into such a way |
| [`app/interface.py`](../app/interface.py) | The bar, notes and markers |
| [`app/profiles`](../app/profiles) | Shortcuts and hints for common programs |
| [`installer/Setup.cs`](../installer/Setup.cs) | The setup program |

`safety_words.toml` is the only file with words in other languages. Many people use Windows or single programs in another language, and a "Delete" or "Buy" button has to be recognized there too. ClawMotion itself speaks and understands English only.
