import { once } from 'node:events'
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http'
import { json } from 'node:stream/consumers'

/** Where the site under test looks for its chat. */
export const chatUrl = 'http://localhost:8100'
export const daysKept = 12

const site = 'http://localhost:3000'

type NewMessage = { text: string; ui: { page: string }; turnstile?: string }

class Conversation {
  messages: { role: 'user' | 'assistant'; text: string }[] = []
  /** The pieces of the answer in progress, if there is one. */
  answer: string[] | null = null
  closed = false
  connections = new Set<ServerResponse>()
}

const event = (name: string, data: object) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`

/**
 * A chat with the endpoints and the events of the real one, in `chat/`, and without a model: each
 * test writes the answers.
 */
export class ChatServer {
  /** The calls of the browser to the events and to the messages. */
  calls = 0
  received: Omit<NewMessage, 'turnstile'>[] = []
  /** The token of each message that arrived, accepted or not. */
  tokens: (string | undefined)[] = []
  /** The status that the next message gets, instead of being accepted. */
  refusal?: number
  private conversations = new Map<string, Conversation>()
  private asked = new Conversation()
  private server = createServer((request, response) => this.handle(request, response))

  async start() {
    this.server.listen(Number(new URL(chatUrl).port))
    await once(this.server, 'listening')
  }

  /** Loses the answer in progress, and keeps the messages. */
  async stop() {
    this.server.close()
    this.server.closeAllConnections()
    await once(this.server, 'close')
    for (const conversation of this.conversations.values()) conversation.answer = null
  }

  /** Writes a piece of the answer to the last question. */
  write(text: string) {
    this.asked.answer?.push(text)
    this.send('text', { text })
  }

  finish() {
    const { messages, answer } = this.asked
    messages.push({ role: 'assistant', text: answer?.join('') ?? '' })
    this.asked.answer = null
    this.send('done', {})
  }

  /** Ends the conversation of the last question. */
  close() {
    this.asked.closed = true
    this.send('closed', {})
  }

  fail() {
    this.asked.answer = null
    this.send('failed', {})
  }

  private send(name: string, data: object) {
    for (const connection of this.asked.connections) connection.write(event(name, data))
  }

  private async handle(request: IncomingMessage, response: ServerResponse) {
    response.setHeader('Access-Control-Allow-Origin', site)
    if (request.method === 'OPTIONS') {
      response.setHeader('Access-Control-Allow-Headers', 'content-type').end()
      return
    }
    this.calls += 1
    const [, id, endpoint] = /^\/conversations\/([0-9a-f-]{36})\/(\w+)$/.exec(request.url!) ?? []
    const conversation = this.conversations.get(id) ?? new Conversation()
    this.conversations.set(id, conversation)

    if (request.method === 'GET' && endpoint === 'events') {
      this.connect(conversation, response)
    } else if (request.method === 'POST' && endpoint === 'messages') {
      response.statusCode = this.add(conversation, (await json(request)) as NewMessage)
      response.end('null')
    } else {
      response.writeHead(404).end()
    }
  }

  private add(conversation: Conversation, { turnstile, ...message }: NewMessage) {
    const { text, ui } = message
    this.tokens.push(turnstile)
    const { refusal } = this
    this.refusal = undefined
    if (refusal) return refusal
    if (!/\S/.test(text) || text.length > 2000 || !/^\/[A-Za-z0-9/_-]*$/.test(ui.page)) return 422
    if (conversation.answer !== null) return 409
    if (conversation.closed) return 410
    if (conversation.messages.length === 0 && !turnstile) return 403
    this.received.push(message)
    conversation.messages.push({ role: 'user', text })
    conversation.answer = []
    this.asked = conversation
    return 202
  }

  private connect(conversation: Conversation, response: ServerResponse) {
    const { messages, answer, closed, connections } = conversation
    response.writeHead(200, { 'Content-Type': 'text/event-stream' })
    const snapshot = { messages, answering: answer !== null, closed, days_kept: daysKept }
    response.write(event('snapshot', snapshot))
    for (const text of answer ?? []) response.write(event('text', { text }))
    connections.add(response)
    response.on('close', () => connections.delete(response))
  }
}
