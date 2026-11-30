import { useEffect, useState } from 'react'

import { Button } from '@/components/ui/button'
import { api, type Me } from '@/lib/api'
import { signOut } from '@/lib/auth'
import { ApiError } from '@/lib/http'

// Placeholder until the chat UI exists.
export function HomePage() {
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // In development, StrictMode runs this effect twice on purpose. `ignore` makes sure only
    // the answer of the latest run is used, so a late first answer can't overwrite it.
    let ignore = false
    api
      .getMe()
      .then((data) => {
        if (!ignore) setMe(data)
      })
      .catch((err: unknown) => {
        if (!ignore) setError(err instanceof ApiError ? err.message : 'Something went wrong')
      })
    return () => {
      ignore = true
    }
  }, [])

  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 p-4">
      <h1 className="text-2xl font-semibold">Document Copilot</h1>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          {me ? `Signed in as ${me.email} (from the backend)` : 'Loading…'}
        </p>
      )}
      {/* No navigate() needed: signing out changes the session, and RequireAuth redirects to /login. */}
      <Button variant="outline" onClick={signOut}>
        Sign out
      </Button>
    </main>
  )
}
