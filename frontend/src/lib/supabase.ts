import { createClient } from '@supabase/supabase-js'

import { env } from '@/lib/env'

// One shared client for the whole app. Uses the anon (public) key only: it is safe in the browser
// because row-level security decides what it can touch. The service_role key must never be here.
//
// The default auth options are what we want, so none are passed:
// - persistSession: the session is saved in localStorage, so a page refresh keeps you signed in.
// - autoRefreshToken: the short-lived access token is renewed before it expires.
export const supabase = createClient(env.supabaseUrl, env.supabaseAnonKey)
