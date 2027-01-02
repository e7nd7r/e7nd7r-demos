type Message = { role: 'user' | 'assistant'; text: string }

type State = {
  messages: Message[]
  /** An answer is being written, or the question is on its way. */
  answering: boolean
  /** The status with which the last message was not accepted, or 0 without an answer. */
  refusal?: number
  /** It has all the messages that it can have. */
  closed: boolean
  /** The chat cannot be reached. */
  unavailable: boolean
  /** Known once the chat has sent the conversation. */
  daysKept?: number
}

export const emptyConversation: State = {
  messages: [],
  answering: false,
  refusal: undefined,
  closed: false,
  unavailable: false,
}

type Snapshot = { messages: Message[]; answering: boolean; closed: boolean; days_kept: number }

/** The browser keeps the id, so that a reload goes on with the same conversation. */
function conversationId() {
  const id = localStorage.getItem('chat-conversation') ?? crypto.randomUUID()
  localStorage.setItem('chat-conversation', id)
  return id
}

/** The conversation of this browser, which gives its state each time that it changes. */
export class Conversation {
  private state = emptyConversation
  private events?: EventSource
  /** Kept here too, because another tab can change the one that the browser keeps. */
  private id?: string

  constructor(
    private readonly chatUrl: string,
    private readonly onChange: (state: State) => void,
  ) {}

  /** Asks for the saved conversation, and follows what happens in it from then on. */
  connect() {
    this.disconnect()
    this.id ??= conversationId()
    // When the connection is lost it connects again by itself, and goes on where it was.
    const events = new EventSource(`${this.chatUrl}/conversations/${this.id}/events`)
    this.events = events
    events.onopen = () => this.change({ unavailable: false })
    events.onerror = () => this.change({ unavailable: true })
    events.addEventListener('snapshot', ({ data }) => {
      const { messages, answering, closed, days_kept }: Snapshot = JSON.parse(data)
      this.change({ messages, answering, closed, daysKept: days_kept })
    })
    events.addEventListener('text', ({ data }) => this.addText(JSON.parse(data).text))
    events.addEventListener('done', () => this.change({ answering: false }))
    events.addEventListener('closed', () => this.change({ closed: true }))
    // The saved conversation has the question, without what was written of its answer.
    events.addEventListener('failed', () => this.connect())
  }

  disconnect() {
    this.events?.close()
    this.events = undefined
  }

  /** Leaves this conversation and begins another. */
  startAnother() {
    localStorage.removeItem('chat-conversation')
    this.id = undefined
    this.change(emptyConversation)
    this.connect()
  }

  /** Tells whether the chat accepted the message. The first one needs Turnstile's token. */
  async send(text: string, page: string, turnstile?: string) {
    const { messages } = this.state
    // Before the chat accepts it, because the answer can arrive first.
    this.change({
      messages: [...messages, { role: 'user', text }],
      answering: true,
      refusal: undefined,
    })
    const status = await fetch(`${this.chatUrl}/conversations/${this.id}/messages`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, ui: { page }, turnstile }),
    }).then(
      (response) => response.status,
      () => 0,
    )
    const accepted = status === 202
    if (!accepted) {
      this.change({ messages, answering: false, refusal: status })
      // Another tab may be waiting for an answer in this same conversation. Without `events` the
      // window was closed in the meantime.
      if (this.events) this.connect()
    }
    return accepted
  }

  private addText(text: string) {
    const { messages, answering } = this.state
    // The question was asked in another tab, and only the saved conversation has it.
    if (!answering) return this.connect()
    const last = messages.at(-1)
    this.change({
      messages:
        last?.role === 'assistant'
          ? [...messages.slice(0, -1), { ...last, text: last.text + text }]
          : [...messages, { role: 'assistant', text }],
    })
  }

  private change(changes: Partial<State>) {
    this.state = { ...this.state, ...changes }
    this.onChange(this.state)
  }
}
