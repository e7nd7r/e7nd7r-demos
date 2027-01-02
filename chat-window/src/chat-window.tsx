'use client'

import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
} from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { Conversation, emptyConversation } from './conversation'
import styles from './styles.module.css'
import { Turnstile } from './turnstile'

type Props = {
  /** The address of the chat's server. */
  chatUrl: string
  /** The path of the page where the visitor is. */
  page: string
  /** Turnstile's, which is public. */
  siteKey: string
  /** What a conversation that is closed offers instead. */
  children: ReactNode
}

function refusalText(status: number) {
  if (status === 429) return 'You have started all the conversations of today.'
  if (status === 503) return 'The chat is unavailable.'
  return 'The message was not accepted.'
}

export function ChatWindow({ chatUrl, page, siteKey, children }: Props) {
  const [view, setView] = useState<'unopened' | 'open' | 'closed'>('unopened')
  const [draft, setDraft] = useState('')
  const [token, setToken] = useState<string>()
  const [state, setState] = useState(emptyConversation)
  const [conversation] = useState(() => new Conversation(chatUrl, setState))
  const log = useRef<HTMLDivElement>(null)
  const field = useRef<HTMLTextAreaElement>(null)

  const { messages, answering, refusal, closed, unavailable, daysKept } = state
  const question = messages.at(-1)
  const failed = !answering && question?.role === 'user'
  const connected = !unavailable && daysKept !== undefined
  const ended = closed && !answering
  // Only the message that starts a conversation needs Turnstile's token.
  const starting = connected && messages.length === 0
  const checking = starting && token === undefined
  const canSend = connected && !answering && !closed && !checking

  useEffect(() => {
    if (view !== 'open') return
    conversation.connect()
    return () => conversation.disconnect()
  }, [view, conversation])

  // The styles keep the end in view while an answer grows, unless the visitor scrolls up to read.
  useEffect(() => {
    log.current?.scrollTo(0, 0)
  }, [messages.length])

  // The text field goes away with the focus in it, and the keyboard would lose its place.
  useEffect(() => {
    if (view === 'open' && ended && document.activeElement === document.body) {
      log.current?.focus()
    }
  }, [view, ended])

  function send(text: string) {
    // The button that was pressed is disabled or goes away, and the focus would be lost with it.
    field.current?.focus()
    setToken(undefined)
    return conversation.send(text, page, token)
  }

  async function sendDraft() {
    if (!canSend || !draft.trim()) return
    setDraft('')
    if (!(await send(draft))) {
      // Before what the visitor has typed in the meantime.
      setDraft((typed) => (typed ? `${draft}\n${typed}` : draft))
    }
  }

  /** On a phone, the window would cover the page that the link opens. */
  function closeWithLink({ target }: MouseEvent) {
    if ((target as Element).closest('a')) setView('closed')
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
              {!closed && (
                <button disabled={!canSend} onClick={() => send(question.text)}>
                  Try again
                </button>
              )}
            </p>
          )}
          {refusal !== undefined && <p>{refusalText(refusal)}</p>}
          {unavailable && <p>The chat is unavailable.</p>}
          {checking && (
            <p>You can send a message once Cloudflare has checked that you are not a bot.</p>
          )}
          {starting && <Turnstile siteKey={siteKey} onToken={setToken} />}
          {ended && (
            <>
              <p>This conversation has reached its limit of messages.</p>
              <div onClick={closeWithLink}>{children}</div>
              <button onClick={() => conversation.startAnother()}>Start a new conversation</button>
            </>
          )}
        </div>
      </div>
      {!ended && (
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
      )}
    </div>
  )
}
