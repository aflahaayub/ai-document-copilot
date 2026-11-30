import { useState, type KeyboardEvent, type SubmitEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'

type ChatInputProps = {
  /** True while a question is sent or its answer is streaming. */
  busy: boolean
  onSend: (text: string) => void
  onStop: () => void
}

/** The question box. Enter sends, Shift+Enter adds a new line. */
export function ChatInput({ busy, onSend, onStop }: ChatInputProps) {
  const [text, setText] = useState('')

  function send() {
    const question = text.trim()
    if (!question || busy) return
    onSend(question)
    setText('')
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    send()
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: don't send while an input method is still composing a character
    // (e.g. typing Japanese or Chinese), where Enter confirms the character.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      send()
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex items-end gap-2">
      <Textarea
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask about the 10-K filings…"
        aria-label="Your question"
        rows={2}
        className="resize-none"
      />
      {busy ? (
        <Button type="button" variant="outline" onClick={onStop}>
          Stop
        </Button>
      ) : (
        <Button type="submit" disabled={!text.trim()}>
          Send
        </Button>
      )}
    </form>
  )
}
