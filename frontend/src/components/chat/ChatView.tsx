import { useChat } from '@ai-sdk/react'
import type { UIMessage } from 'ai'
import { useEffect, useRef, useState } from 'react'

import { ChatInput } from '@/components/chat/ChatInput'
import { ChatMessage } from '@/components/chat/ChatMessage'
import { ScrollArea } from '@/components/ui/scroll-area'
import { chatErrorMessage, createChatTransport } from '@/lib/chat'

type ChatViewProps = {
  threadId: string
  /** The thread's saved messages. Only read once, when this component first appears. */
  initialMessages: UIMessage[]
}

/** The live conversation: saved messages first, then new questions and streamed answers. */
export function ChatView({ threadId, initialMessages }: ChatViewProps) {
  // useState with a function: the transport is created once, not on every render.
  const [transport] = useState(createChatTransport)
  // id = our thread id, so the request body's `id` tells the backend which thread this is.
  const { messages, sendMessage, status, error, stop } = useChat({
    id: threadId,
    messages: initialMessages,
    transport,
  })
  const busy = status === 'submitted' || status === 'streaming'

  // Keep the newest message in view, including while an answer grows word by word.
  const bottomRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [messages])

  return (
    <>
      <ScrollArea className="min-h-0 flex-1">
        <div className="flex flex-col gap-3 pr-3">
          {messages.length === 0 && (
            <p className="text-sm text-muted-foreground">Ask a question to start.</p>
          )}
          {messages.map((message) => (
            <ChatMessage key={message.id} message={message} />
          ))}
          {status === 'submitted' && <p className="text-sm text-muted-foreground">Thinking…</p>}
          <div ref={bottomRef} />
        </div>
      </ScrollArea>

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {chatErrorMessage(error)}
        </p>
      )}
      <ChatInput busy={busy} onSend={(text) => void sendMessage({ text })} onStop={() => void stop()} />
    </>
  )
}
