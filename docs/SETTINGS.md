# Settings

[Back to the overview](../README.md)

Right-click the ClawMotion icon next to the clock and choose **Open settings**. Change the values, save the file and restart ClawMotion. Change only what is on the right of the `=`.

| Section and name | Meaning | Default |
|---|---|---|
| `[listening] microphone` | Microphone. Empty means the Windows default | `""` |
| `[listening] wake_word` | Wake word | `"Computer"` |
| `[listening] always_on` | Always listen. `false`: only after the wake word | `true` |
| `[listening] live` | Start working while you are still speaking | `true` |
| `[listening] assist` | Claude helps decide when a request is complete. Costs a few more tokens | `true` |
| `[listening] pause_long` | Seconds of silence until a sentence is finished. Raise it if it interrupts you | `0.5` |
| `[corrections]` | Words it hears wrong, and what you mean: `"Channel Reck" = "Channel Rack"` | |
| `[display] color` | Marker color: `yellow`, `red`, `green`, `blue`, `purple`, `pink`, `white`, `black` | `"yellow"` |
| `[display] shortcut` | Shortcut to turn listening on and off | `"ctrl+alt+space"` |
| `[display] show_bar` | Show the bar | `true` |
| `[programs]` | Your own names for programs: `"music" = "Spotify"` | |
| `[acting] speed` | Clicking speed: `relaxed`, `normal`, `fast` | `"normal"` |
| `[acting] ask_first` | Ask before deleting, sending, installing and remembering | `true` |
| `[learning] enabled` | Remember simple ways that worked, in the folder `learned` | `true` |
| `[watching] error_help` | Offer help when an error message appears | `true` |
| `[watching] pictures_per_day` | Most automatic pictures per day while it waits for something | `100` |
| `[private] processes` | Programs whose contents are never sent to Claude | password managers |
| `[private] titles` | Windows whose contents are never sent, found by title | banks and similar |
| `[test] save_pictures` | For debugging only: keeps the pictures that were sent on your disk | `false` |

**Add your bank.** Put a word from the title of its window into the `titles` list, in quotes and followed by a comma.
