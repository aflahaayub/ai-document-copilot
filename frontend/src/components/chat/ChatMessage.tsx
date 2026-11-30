import type { UIMessage } from 'ai'

import { cn } from '@/lib/utils'

/** One message bubble: questions on the right, answers on the left. Plain text for now. */
export function ChatMessage({ message }: { message: UIMessage }) {
  // A message is a list of parts; ours only have text parts (later: citations, sources).
  const text = message.parts.map((part) => (part.type === 'text' ? part.text : '')).join('')
  const isUser = message.role === 'user'

  return (
    <div className={cn('flex', isUser ? 'justify-end' : 'justify-start')}>
      <div
        className={cn(
          'max-w-[80%] rounded-lg px-4 py-2 text-sm whitespace-pre-wrap',
          isUser ? 'bg-primary text-primary-foreground' : 'bg-muted',
        )}
      >
        {text}
      </div>
    </div>
  )
}
