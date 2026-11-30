import { Link } from 'react-router-dom'

import type { Thread } from '@/lib/api'

// The browser's language and time zone decide the format, e.g. "30 Nov 2026, 13:05".
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** The user's chats, most recently active first (the backend sorts them). */
export function ThreadList({ threads }: { threads: Thread[] }) {
  if (threads.length === 0) {
    return <p className="text-sm text-muted-foreground">No chats yet. Start one above.</p>
  }

  return (
    <ul className="flex flex-col divide-y rounded-lg border">
      {threads.map((thread) => (
        <li key={thread.id}>
          <Link
            to={`/chat/${thread.id}`}
            className="flex items-baseline justify-between gap-4 px-4 py-3 hover:bg-muted"
          >
            <span className="truncate text-sm">{thread.title}</span>
            <span className="shrink-0 text-xs text-muted-foreground">
              {dateFormat.format(new Date(thread.updatedAt))}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
