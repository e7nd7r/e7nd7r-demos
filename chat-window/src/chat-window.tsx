'use client'

import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { Conversation, emptyConversation } from './conversation'
import styles from './styles.module.css'

type Props = {
  /** The address of the chat's server. */
  chatUrl: string
  /** The path of the page where the visitor is. */
  page: string
}

export function ChatWindow({ chatUrl, page }: Props) {
  const [view, setView] = useState<'unopened' | 'open' | 'closed'>('unopened')
  const [draft, setDraft] = useState('')
  const [state, setState] = useState(emptyConversation)
  const [conversation] = useState(() => new Conversation(chatUrl, setState))
  const log = useRef<HTMLDivElement>(null)
  const field = useRef<HTMLTextAreaElement>(null)

  const { messages, answering, refused, unavailable, daysKept } = state
  const question = messages.at(-1)
  const failed = !answering && question?.role === 'user'
  const canSend = !answering && !unavailable && daysKept !== undefined

  useEffect(() => {
    if (view !== 'open') return
    conversation.connect()
    return () => conversation.disconnect()
  }, [view, conversation])

  // The styles keep the end in view while an answer grows, unless the visitor scrolls up to read.
  useEffect(() => {
    log.current?.scrollTo(0, 0)
  }, [messages.length])

  function send(text: string) {
    // The button that was pressed is disabled or goes away, and the focus would be lost with it.
    field.current?.focus()
    return conversation.send(text, page)
  }

  async function sendDraft() {
    if (!canSend || !draft.trim()) return
    setDraft('')
    if (!(await send(draft))) {
      // Before what the visitor has typed in the meantime.
      setDraft((typed) => (typed ? `${draft}\n${typed}` : draft))
    }
  }

  function sendWithEnter(event: KeyboardEvent) {
    // While composing, as in Japanese, Enter chooses a word.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    sendDraft()
  }

  if (view !== 'open') {
    return (
      // Focused when the window closes, so that the keyboard goes on from here.
      <button autoFocus={view === 'closed'} className={styles.open} onClick={() => setView('open')}>
        Open the chat
      </button>
    )
  }

  return (
    <div
      role="dialog"
      aria-label="Chat"
      className={styles.window}
      onKeyDown={({ key }) => key === 'Escape' && setView('closed')}
    >
      <button className={styles.close} onClick={() => setView('closed')}>
        Close the chat
      </button>
      <div ref={log} role="log" aria-busy={answering} tabIndex={0} className={styles.log}>
        <div>
          {daysKept !== undefined && (
            <p>
              I am an AI assistant, and I can make mistakes. This conversation is stored for{' '}
              {daysKept} days.
            </p>
          )}
          {messages.map(({ role, text }, index) =>
            role === 'user' ? (
              <p key={index} className={styles.question}>
                {text}
              </p>
            ) : (
              <div key={index} className={styles.answer}>
                {/* The browser would call the address of an image without a click. */}
                <Markdown remarkPlugins={[remarkGfm]} disallowedElements={['img']}>
                  {text}
                </Markdown>
              </div>
            ),
          )}
          {answering && question?.role === 'user' && <p>Answering…</p>}
          {failed && (
            <p>
              The answer failed.{' '}
              <button disabled={!canSend} onClick={() => send(question.text)}>
                Try again
              </button>
            </p>
          )}
          {refused && <p>The message was not accepted.</p>}
          {unavailable && <p>The chat is unavailable.</p>}
        </div>
      </div>
      <form
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault()
          sendDraft()
        }}
      >
        <textarea
          ref={field}
          aria-label="Message"
          autoFocus
          maxLength={2000}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={sendWithEnter}
        />
        <button disabled={!canSend}>Send</button>
      </form>
    </div>
  )
}
