# Tailwind CSS v4 with Vite: installing vs connecting

- **Category:** Frontend / tooling
- **Learned while:** scaffolding the Document Copilot frontend (Vite + React + TypeScript), when `shadcn init` failed with "Validating Tailwind CSS ✖ … No Tailwind CSS configuration found"
- **Date:** 2026-11-30

## The problem

`pnpm add -D tailwindcss @tailwindcss/vite` only **downloads** Tailwind. Nothing uses it yet. Tools like `shadcn init` check whether Tailwind is actually **connected** to the build, and fail if it isn't.

## Key terms

- **Tailwind CSS:** a CSS framework where you style elements with small utility classes in the HTML/JSX (`className="p-4 text-sm"`).
- **Vite plugin:** an add-on that Vite runs while serving or building the app. `@tailwindcss/vite` is the plugin that generates Tailwind's CSS.
- **Tailwind v4 vs v3:** v4 is configured **in CSS** (`@import "tailwindcss";`, `@theme { … }`). v3 used a `tailwind.config.js` file. v4 doesn't need that file.

## The two connections (both needed)

1. **Tell Vite to run Tailwind**, in `vite.config.ts`:
   ```ts
   import tailwindcss from '@tailwindcss/vite'
   import react from '@vitejs/plugin-react'
   import { defineConfig } from 'vite'

   export default defineConfig({
     plugins: [react(), tailwindcss()],
   })
   ```
2. **Tell the CSS to include Tailwind**, in the global stylesheet (`src/index.css`, imported in `main.tsx`):
   ```css
   @import "tailwindcss";
   ```

## Order of steps

1. Install: `pnpm add -D tailwindcss @tailwindcss/vite`
2. Add the plugin to `vite.config.ts`.
3. Put `@import "tailwindcss";` at the top of `src/index.css`.
4. Only then run tools that depend on it (e.g. `pnpm dlx shadcn@latest init`).

## Gotchas

- Vite's starter template fills `index.css` with demo styles. These can be replaced. shadcn adds its theme variables to this file during `init`.
- Following a v3 guide (with `tailwind.config.js`, `@tailwind base;` directives) on v4 leads to confusion. Check the installed version in `package.json`.

## Not needed yet (go deeper later)

- `@theme` and design tokens in v4.
- How Tailwind detects which classes are used.

## Sources

- Tailwind with Vite: https://tailwindcss.com/docs/installation/using-vite
- shadcn/ui Vite installation: https://ui.shadcn.com/docs/installation/vite
