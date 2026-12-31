# Installation guide

[Back to the overview](../README.md)

## Before you start

| You need | Details |
|---|---|
| Windows | Windows 11, 64-bit |
| Free space | About 3.5 GB during setup, about 1.5 GB afterwards |
| Internet | Needed for using Claude, and during setup only if Claude Code is missing |
| Microphone | A headset works best, because sound from speakers can be mistaken for your voice |
| Claude Code | The command-line version, with a plan that includes it, such as Pro or Max |

You do **not** need Python, Git or administrator rights.

**Do I have Claude Code?** Open PowerShell and type `claude --version`. If you see a number, you have it. The Claude desktop app does not count, because its Claude Code is only for the app itself. If you don't have it, ClawMotion's setup installs it from Anthropic through Windows Package Manager (about 330 MB). You can also [install it yourself](https://code.claude.com/docs/en/setup).

## Step 1: Download

[Download `ClawMotion-Setup.exe`](https://github.com/King-Kong-341/ClawMotion/releases/latest/download/ClawMotion-Setup.exe). This one file is all you need. It is about 650 MB, because Python, all packages and speech recognition are included. You can also copy the file to a USB stick and install it on another PC.

**Optional: check the file.** Open PowerShell in your download folder and run:

```powershell
Get-FileHash .\ClawMotion-Setup.exe
```

The result must match the SHA-256 value on the [Releases page](../../../releases). If it doesn't, delete the file.

## Step 2: Open it

Double-click the file.

### Windows protected your PC

Windows may show this blue message. It appears for programs without a paid code-signing certificate, and this project has none yet. It does not mean that a virus was found, and it does not prove that the file is safe either. If the checksum above matches and you want to continue, click **More info**, then **Run anyway**. If you are not sure, read the source or build the setup yourself (see below).

## Step 3: Install

![Setup window](images/setup.png)

Click **Install**. The setup does this, only for your Windows account:

1. Copies ClawMotion to `%LOCALAPPDATA%\Programs\ClawMotion`.
2. Checks that the setup file is complete and undamaged.
3. Unpacks Python, the required packages and the speech recognition model (about 660 MB).
4. Installs Claude Code from Anthropic, only if it is not on your PC.
5. Adds ClawMotion to the desktop, the start menu and the list of installed apps.

If you already have Claude Code, nothing is downloaded. In our test it took about half a minute on a fast PC. From a USB stick or on an older PC it takes longer.

## Step 4: Sign in

ClawMotion starts by itself and uses your Claude Code sign-in. **Already signed in to Claude Code? Then you are done, go to step 5.**

If not, Claude Code opens Anthropic's sign-in page in your browser:

1. Check that the address belongs to `claude.ai` or `claude.com`.
2. Sign in and click **Authorize**. The page names "Claude Code", because that is the program ClawMotion runs.
3. Go back to your desktop. ClawMotion continues on its own.

You sign in on Anthropic's page. ClawMotion never sees your password. It is the normal sign-in of your own Claude Code.

## Step 5: Try it

When the bar says "listening", say one of these:

- "Open the calculator."
- "Turn the volume down."
- "What do you see on my screen?"

More ideas are in [How to use it](USAGE.md).

## Update

Close ClawMotion, download the new setup and run it. Your settings, remembered wishes, learned ways and sign-in stay.

## Uninstall

Windows **Settings > Apps > Installed apps > ClawMotion > Uninstall**. This also deletes your ClawMotion settings and history. Claude Code and its sign-in stay, because they belong to you and not to ClawMotion.

## Build the setup yourself

The setup is built from this repository with the C# compiler that is part of Windows. You only need Python and internet. It fetches all parts from their publishers, compares them with checksums and packs them into the setup:

```powershell
python installer/build_setup.py --full
```

You will find the result in `dist\ClawMotion-Setup.exe`. Without `--full` you get a tiny setup that downloads the same parts while installing. The checksum differs from the published one, because the compiler writes a time stamp into each build.
