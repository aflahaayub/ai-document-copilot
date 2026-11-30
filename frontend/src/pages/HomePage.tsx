import { Button } from '@/components/ui/button'
import { signOut } from '@/lib/auth'

// Placeholder until the chat UI exists.
export function HomePage() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 p-4">
      <h1 className="text-2xl font-semibold">Document Copilot</h1>
      {/* No navigate() needed: signing out changes the session, and RequireAuth redirects to /login. */}
      <Button variant="outline" onClick={signOut}>
        Sign out
      </Button>
    </main>
  )
}
