# Windows `.cmd` launchers and "Cannot find module …\corepack\dist\pnpm.js"

- **Category:** Tooling / dev environment (Windows)
- **Learned while:** running `pnpm dlx shadcn@latest init` in the Document Copilot frontend, after installing pnpm with `corepack enable pnpm`
- **Date:** 2026-11-30

## The problem

`pnpm --version` worked in the terminal, but when another tool (shadcn) ran pnpm for us it crashed with:

```
Error: Cannot find module 'D:\document-copilot\frontend\node_modules\corepack\dist\pnpm.js'
```

The real file was at `D:\nodejs\node_modules\corepack\dist\pnpm.js`, so the launcher was looking in the **current folder** instead of its **own folder**.

## Key terms

- **Corepack:** a tool shipped with Node that installs package managers (pnpm, Yarn). `corepack enable pnpm` doesn't install a `pnpm.exe`. It creates small **launcher scripts** (`pnpm`, `pnpm.cmd`, `pnpm.ps1`) in Node's folder.
- **`.cmd` launcher (shim):** a Windows batch file that starts the real program. It finds the real program using `%~dp0`, which is supposed to mean "the folder this batch file is in".
- **cross-spawn:** the library many Node CLI tools (via `execa`) use to start other programs on Windows.

## What went wrong, in order

1. shadcn asked cross-spawn to run `pnpm add …`.
2. cross-spawn found `D:\nodejs\pnpm.CMD`, but told `cmd.exe` to run it by its **quoted bare name** (`"pnpm"`), not its full path.
3. When a batch file is started that way, `%~dp0` comes out as the **current directory** (`frontend\`), a known `cmd.exe` quirk.
4. The launcher then looked for `frontend\node_modules\corepack\dist\pnpm.js`, which doesn't exist → crash.

Typing `pnpm` yourself in a terminal doesn't trigger the quirk, so it looked like pnpm worked.

## Fix

Use a real **`pnpm.exe`** instead of a `.cmd` launcher. `.exe` files are started directly, with no batch file and no `%~dp0`.

```bash
corepack disable pnpm                       # remove Corepack's pnpm launchers
winget install --id pnpm.pnpm -e            # installs pnpm.exe and adds it to PATH
```

Then **restart VS Code completely** (not just the terminal). Terminals inside VS Code inherit PATH from the VS Code process, which still has the old value.

How to verify: `which pnpm` (Git Bash) or `Get-Command pnpm` (PowerShell) should point at a `pnpm.exe` under `...\WinGet\Packages\pnpm.pnpm...`, not at `D:\nodejs\pnpm`.

## Gotchas

- "Works when I type it, fails when a tool runs it" points at **how the program is launched** (launchers, PATH, quoting), not at the program itself.
- After any PATH change on Windows, already-open programs keep the old PATH until restarted.

## Not needed yet (go deeper later)

- How cross-spawn decides between running a file directly and going through `cmd.exe`.
- Other ways to install pnpm on Windows (standalone PowerShell installer, `npm i -g pnpm`) and their trade-offs.

## Sources

- pnpm installation (Windows, winget, Corepack): https://pnpm.io/installation
- cross-spawn (why it exists, Windows behaviour): https://github.com/moxystudio/node-cross-spawn
- `%~dp0` and batch parameter modifiers: https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/call#batch-parameters
- The quoted-name `%~dp0` behaviour is a long-known `cmd.exe` quirk. I confirmed it here by reproducing the crash with cross-spawn, not from an official Microsoft page.
