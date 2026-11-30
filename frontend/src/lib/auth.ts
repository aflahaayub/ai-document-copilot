import type { Session } from '@supabase/supabase-js'
import { useEffect, useState } from 'react'

import { supabase } from '@/lib/supabase'

/**
 * The current Supabase session, kept up to date.
 * - `undefined`: not known yet (the client is still loading the saved session)
 * - `null`: signed out
 */
export function useSession(): Session | null | undefined {
  const [session, setSession] = useState<Session | null | undefined>(undefined)

  useEffect(() => {
    // Fires once straight away with the saved session (INITIAL_SESSION),
    // then again on every sign-in, sign-out and token refresh.
    const { data } = supabase.auth.onAuthStateChange((_event, newSession) => {
      setSession(newSession)
    })
    return () => data.subscription.unsubscribe()
  }, [])

  return session
}

export async function signOut() {
  // 'local' signs out this browser only. The library's default, 'global', signs out every device.
  await supabase.auth.signOut({ scope: 'local' })
}
