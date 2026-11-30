// The only file that reads import.meta.env. Everything else imports `env` from here.

const HINT = 'Copy frontend/.env.example to frontend/.env, fill it in, and restart `pnpm dev`.'

function required(name: string, value: unknown): string {
  if (typeof value !== 'string' || value.trim() === '') {
    throw new Error(`Missing environment variable ${name}. ${HINT}`)
  }
  return value.trim()
}

function requiredUrl(name: string, value: unknown): string {
  const url = required(name, value)
  if (!URL.canParse(url)) {
    throw new Error(`${name} is not a valid URL: "${url}". ${HINT}`)
  }
  // No trailing slash, so callers can always write `${env.apiBaseUrl}/me`.
  return url.replace(/\/+$/, '')
}

// Each variable is written out in full (not looked up by a name in a loop) because Vite
// replaces `import.meta.env.VITE_...` with the literal value when it builds the app.
export const env = {
  apiBaseUrl: requiredUrl('VITE_API_BASE_URL', import.meta.env.VITE_API_BASE_URL),
  supabaseUrl: requiredUrl('VITE_SUPABASE_URL', import.meta.env.VITE_SUPABASE_URL),
  supabaseAnonKey: required('VITE_SUPABASE_ANON_KEY', import.meta.env.VITE_SUPABASE_ANON_KEY),
}
