import { once } from 'node:events'
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http'
import { json } from 'node:stream/consumers'

/** Where the site under test looks for its chat. */
export const chatUrl = 'http://localhost:8100'
export const daysKept = 12

const site = 'http://localhost:3000'

type NewMessage = { text: string; ui: { page: string } }

class Conversation {
  messages: { role: 'user' | 'assistant'; text: string }[] = []
  events: { name: string; data: object }[] = []
  /** How many events there were before the answer in progress, if there is one. */
  answerAfter: number | null = null
  connections = new Set<ServerResponse>()
}

/**
 * A chat with the endpoints and the events of the real one, in `chat/`, and without a model: each
 * test writes the answers.
 */
export class ChatServer {
  /** The calls of the browser to the events and to the messages. */
  calls = 0
  received: NewMessage[] = []
  private conversations = new Map<string, Conversation>()
  private asked = new Conversation()
  private starts = 0
  private server = createServer((request, response) => this.handle(request, response))

  async start() {
    this.starts += 1
    this.server.listen(Number(new URL(chatUrl).port))
    await once(this.server, 'listening')
  }

  /** Loses the events and the answer in progress, and keeps the messages. */
  async stop() {
    this.server.close()
    this.cutConnections()
    await once(this.server, 'close')
    for (const conversation of this.conversations.values()) {
      conversation.events = []
      conversation.answerAfter = null
    }
  }

  cutConnections() {
    this.server.closeAllConnections()
  }

  /** Writes a piece of the answer to the last question. */
  write(text: string) {
    this.send('text', { text })
  }

  finish() {
    const { events, messages, answerAfter } = this.asked
    const pieces = events.slice(answerAfter ?? 0) as { data: { text: string } }[]
    messages.push({ role: 'assistant', text: pieces.map(({ data }) => data.text).join('') })
    this.send('done', {})
    this.asked.answerAfter = null
  }

  fail() {
    this.send('failed', {})
    this.asked.answerAfter = null
  }

  private send(name: string, data: object) {
    this.asked.events.push({ name, data })
    for (const connection of this.asked.connections) {
      connection.write(this.format(name, data, this.asked.events.length))
    }
  }

  private format(name: string, data: object, number: number) {
    return `event: ${name}\ndata: ${JSON.stringify(data)}\nid: ${this.starts}-${number}\n\n`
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
      this.connect(conversation, request.headers['last-event-id'], response)
    } else if (request.method === 'POST' && endpoint === 'messages') {
      response.statusCode = this.add(conversation, (await json(request)) as NewMessage)
      response.end('null')
    } else {
      response.writeHead(404).end()
    }
  }

  private add(conversation: Conversation, message: NewMessage) {
    const { text, ui } = message
    if (!/\S/.test(text) || text.length > 2000 || !/^\/[A-Za-z0-9/_-]*$/.test(ui.page)) return 422
    if (conversation.answerAfter !== null) return 409
    this.received.push(message)
    conversation.messages.push({ role: 'user', text })
    conversation.answerAfter = conversation.events.length
    this.asked = conversation
    return 202
  }

  private connect(
    conversation: Conversation,
    lastId: string | string[] | undefined,
    response: ServerResponse,
  ) {
    response.writeHead(200, { 'Content-Type': 'text/event-stream' })
    const { messages, events, answerAfter } = conversation
    const [start, number] = String(lastId).split('-')
    let sent = Number(number)
    if (start !== String(this.starts)) {
      sent = answerAfter ?? events.length
      const snapshot = { messages, answering: answerAfter !== null, days_kept: daysKept }
      response.write(this.format('snapshot', snapshot, sent))
    }
    events.slice(sent).forEach(({ name, data }, index) => {
      response.write(this.format(name, data, sent + index + 1))
    })
    response.flushHeaders()
    conversation.connections.add(response)
    response.on('close', () => conversation.connections.delete(response))
  }
}
