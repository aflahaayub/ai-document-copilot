# Path aliases (`@/…`) in TypeScript + Vite

- **Category:** Frontend / tooling
- **Learned while:** scaffolding the Document Copilot frontend, when `shadcn init` failed with "Validating import alias ✖"
- **Date:** 2026-11-30

## The problem

Deep relative imports are hard to read and break when files move:

```ts
import { api } from '../../../lib/api'
```

An **alias** is a shortcut: `@` means "the `src` folder", so every file can write:

```ts
import { api } from '@/lib/api'
```

## Key point: two tools read your imports, so define the alias twice

| Tool | What it does with imports | Where the alias goes |
|---|---|---|
| **TypeScript** | type-checks and powers editor autocomplete. With `noEmit` it doesn't produce runnable code. | `tsconfig.json` and `tsconfig.app.json` → `compilerOptions.paths` |
| **Vite** | actually finds the files when serving and building the app | `vite.config.ts` → `resolve.alias` |

If only TypeScript knows the alias, the editor is happy but the app fails to load. If only Vite knows it, the app runs but the editor shows red errors.

## Config

`tsconfig.json` (shadcn reads this one) and `tsconfig.app.json` (TypeScript uses it for `src/`):

```json
{
  "compilerOptions": {
    "paths": { "@/*": ["./src/*"] }
  }
}
```

`vite.config.ts`:

```ts
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'

export default defineConfig({
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
})
```

- `new URL('./src', import.meta.url)` = the `src` folder next to this config file. `fileURLToPath` turns it into a normal file path. This works in ES modules (`"type": "module"` in `package.json`), where `__dirname` isn't defined by Node.
- `paths` works without `baseUrl` (supported since TypeScript 4.1). Many older guides add `"baseUrl": "."`. My understanding is that TypeScript 6 deprecates `baseUrl`; check the TypeScript 6.0 release notes before relying on that.

## Gotchas

- Keep the three definitions in sync (two tsconfigs + Vite).
- `@types/node` must be installed for `node:url` to type-check in `vite.config.ts`.

## Not needed yet (go deeper later)

- Project references (`tsconfig.json` → `tsconfig.app.json` / `tsconfig.node.json`) and why Vite splits them.
- `imports` field in `package.json` (`#/…` aliases) as an alternative.

## Sources

- TypeScript `paths`: https://www.typescriptlang.org/tsconfig/#paths
- Vite `resolve.alias`: https://vite.dev/config/shared-options#resolve-alias
- shadcn import alias setup: https://ui.shadcn.com/docs/installation/vite
