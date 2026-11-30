# WSL vs Windows: installed dependencies are tied to one operating system

- **Category:** Tooling / dev environment
- **Learned while:** setting up the Document Copilot frontend. `pnpm install` was run in WSL, while the backend and VS Code ran on Windows.
- **Date:** 2026-11-30

## The problem

**WSL** (Windows Subsystem for Linux) runs a real Linux inside Windows. Both can open the same project folder, but **dependencies installed by one generally don't work in the other.** Mixing them gives errors like `Cannot find module …` or missing "binding" packages.

## How to tell which one you're in

- Path starts with `/mnt/c/…` or `/mnt/d/…` → **WSL** (Linux view of Windows drives).
- Path starts with `C:\…` or `D:\…` → **Windows**.

## Why dependencies don't transfer

1. **Native binaries:** some packages ship compiled programs, one per OS. The package manager installs only the one for the current OS. Seen in this project: `@rolldown/binding-linux-x64-gnu`, `@tailwindcss/oxide-linux-x64-gnu`, `lightningcss-linux-x64-gnu`. Windows would need the `win32` versions instead.
2. **pnpm's symlinks:** pnpm builds `node_modules` from links into a shared store. Links created in WSL couldn't be followed from Windows. Even pure-JavaScript packages like TypeScript failed with `Cannot find module`.
3. **Python virtual environments too:** a Windows `.venv` has `Scripts\*.exe`, while a Linux one has `bin/`. Neither runs on the other OS.

## Rule

**One environment per project folder.** Run every install and run command for the project from the same OS.

To switch, delete and reinstall from the new environment:

```powershell
# frontend
Remove-Item -Recurse -Force node_modules
pnpm install
```

```bash
# backend (uv)
rm -rf .venv
uv sync
```

## Gotchas

- VS Code's built-in terminal is usually **PowerShell (Windows)** unless a WSL terminal is opened explicitly, so it's easy to switch without noticing.
- If you do use WSL, Microsoft recommends keeping the project inside the Linux filesystem (e.g. `~/projects`) rather than `/mnt/c` or `/mnt/d`, because cross-filesystem access is slower.

## Not needed yet (go deeper later)

- VS Code's "WSL" remote mode.
- How npm/pnpm pick platform-specific optional dependencies (`os` / `cpu` fields).

## Sources

- WSL file storage and performance: https://learn.microsoft.com/en-us/windows/wsl/filesystems#file-storage-and-performance-across-file-systems
- pnpm symlinked `node_modules` structure: https://pnpm.io/symlinked-node-modules-structure
