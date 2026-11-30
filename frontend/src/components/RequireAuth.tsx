import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'

import { useSession } from '@/lib/auth'

/** Shows `children` only to signed-in users. Everyone else is sent to /login. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const session = useSession()

  // Session not loaded yet: render nothing for a moment instead of wrongly redirecting.
  if (session === undefined) return null
  if (session === null) return <Navigate to="/login" replace />
  return children
}
