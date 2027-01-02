import { test, expect, type Page } from '@playwright/test'
import { ChatServer, daysKept } from '../helpers/chatServer'
import { addTurnstile, siteKey } from '../helpers/turnstile'

const site = 'http://localhost:3000'
const siteWithoutChat = 'http://localhost:3200'

// The browser waits a few seconds before it connects again.
const reconnected = { timeout: 15_000 }

let chat: ChatServer

test.beforeEach(async ({ context }) => {
  await addTurnstile(context)
  chat = new ChatServer()
  await chat.start()
})

test.afterEach(() => chat.stop())

const chatWindow = (page: Page) => page.getByRole('dialog', { name: 'Chat' })
const openButton = (page: Page) => page.getByRole('button', { name: 'Open the chat' })
const closeButton = (page: Page) =>
  chatWindow(page).getByRole('button', { name: 'Close the chat', exact: true })
const field = (page: Page) => chatWindow(page).getByRole('textbox', { name: 'Message' })
const sendButton = (page: Page) =>
  chatWindow(page).getByRole('button', { name: 'Send', exact: true })
const said = (page: Page, text: string) => chatWindow(page).getByText(text, { exact: true })
const anotherButton = (page: Page) =>
  chatWindow(page).getByRole('button', { name: /new conversation/i })
const turnstile = (page: Page) => chatWindow(page).getByText('Turnstile')
const unavailable = (page: Page) => chatWindow(page).getByText(/unavailable/i)

async function open(page: Page, address = '/') {
  await page.goto(`${site}${address}`)
  await openButton(page).click()
}

async function ask(page: Page, question: string) {
  await field(page).fill(question)
  await sendButton(page).click()
  await expect(said(page, question)).toBeVisible()
  await expect.poll(() => chat.received.at(-1)?.text).toBe(question)
}

test('before the first message the chat says that it is an AI and for how long it keeps what is written', async ({
  page,
}) => {
  await page.goto(site, { waitUntil: 'networkidle' })
  expect(chat.calls, 'the chat is called only when its window is opened').toBe(0)

  await openButton(page).click()

  await expect(chatWindow(page)).toContainText(/\bAI\b/)
  await expect(chatWindow(page)).toContainText(`${daysKept} days`)
})

test('the answer appears as it arrives, and the next question waits for its end', async ({
  page,
}) => {
  await open(page, '/rooms')
  await ask(page, 'Can I bring my dog?')
  expect(chat.received).toEqual([{ text: 'Can I bring my dog?', ui: { page: '/rooms' } }])

  chat.write('Yes, up to ')
  await expect(said(page, 'Yes, up to')).toBeVisible()
  chat.write('15 kilos.')
  await expect(said(page, 'Yes, up to 15 kilos.')).toBeVisible()

  await field(page).fill('And two dogs?')
  await expect(sendButton(page)).toBeDisabled()
  await field(page).press('Enter')
  await expect(field(page)).toHaveValue('And two dogs?')

  chat.finish()
  await expect(sendButton(page)).toBeEnabled()
  await field(page).press('Enter')
  await expect(said(page, 'And two dogs?')).toBeVisible()
  await expect(field(page)).toHaveValue('')
  chat.write('Only one.')
  await expect(said(page, 'Only one.')).toBeVisible()
  await expect(said(page, 'Yes, up to 15 kilos.')).toBeVisible()
})

test('the conversation goes on in another page and after a reload', async ({ page }) => {
  await open(page, '/rooms')
  await ask(page, 'Which rooms do you have?')
  chat.write('Four types.')
  chat.finish()

  await page.getByRole('navigation').getByRole('link', { name: 'Nearby', exact: true }).click()
  await expect(page).toHaveURL(`${site}/nearby`)
  await expect(said(page, 'Four types.')).toBeVisible()
  await ask(page, 'Is this beach far?')
  expect(chat.received.at(-1)?.ui.page).toBe('/nearby')

  await page.reload()
  await openButton(page).click()
  for (const text of ['Which rooms do you have?', 'Four types.', 'Is this beach far?']) {
    await expect(said(page, text)).toBeVisible()
  }
  await expect(sendButton(page)).toBeDisabled()
  chat.write('Ten minutes.')
  await expect(said(page, 'Ten minutes.')).toBeVisible()
})

test('the answer is shown with its format, without images, and HTML in it stays as text', async ({
  page,
}) => {
  await open(page)
  await ask(page, 'What do you offer?')
  chat.write('**Two** things:\n\n- Breakfast\n- Surf\n\n')
  chat.write('| Room | Price |\n| :- | -: |\n| Suite | $240 |\n\n')
  chat.write('![A photo](https://photos.example/1.png)\n\n')
  chat.write('See [the menu](https://menu.example/). <img src="/x" alt="injected">')

  const answer = chatWindow(page)
  await expect(answer.getByRole('strong')).toHaveText('Two')
  await expect(answer.getByRole('listitem').filter({ hasText: /^Surf$/ })).toBeVisible()
  await expect(answer.getByRole('cell', { name: '$240', exact: true })).toBeVisible()
  await expect(answer.getByRole('link', { name: 'the menu' })).toHaveAttribute(
    'href',
    'https://menu.example/',
  )
  await expect(answer).toContainText('alt="injected"')
  await expect(answer.getByRole('img')).toHaveCount(0)
})

test('the question can be tried again when its answer fails', async ({ page }) => {
  await open(page)
  await ask(page, 'Is there parking?')
  chat.write('Let me ch')
  await expect(said(page, 'Let me ch')).toBeVisible()
  chat.fail()

  await expect(chatWindow(page).getByText(/failed/i)).toBeVisible()
  await expect(said(page, 'Let me ch')).toHaveCount(0)
  await chatWindow(page).getByRole('button', { name: 'Try again' }).click()

  await expect.poll(() => chat.received.length).toBe(2)
  expect(chat.received[1]).toEqual(chat.received[0])
  await expect(chatWindow(page).getByText(/failed/i)).toHaveCount(0)
  chat.write('Yes, it is free.')
  await expect(said(page, 'Yes, it is free.')).toBeVisible()
})

test('a message that is not accepted goes back to the text field', async ({ page }) => {
  // The chat accepts no page with an accent in its address.
  await open(page, '/rooms/habitación')
  await field(page).fill('Is this room free?')
  const refused = page.waitForResponse((response) => response.status() === 422)
  await sendButton(page).click()
  await refused

  await expect(field(page)).toHaveValue('Is this room free?')
  await expect(chatWindow(page).getByRole('paragraph').getByText('Is this room free?')).toHaveCount(
    0,
  )
  await expect(sendButton(page)).toBeEnabled()
})

test('only the message that starts a conversation has the token of Turnstile', async ({ page }) => {
  await open(page)
  await expect(turnstile(page)).toBeVisible()
  await ask(page, 'Can I bring my dog?')
  await expect(turnstile(page)).toHaveCount(0)
  chat.write('Yes.')
  chat.finish()
  await ask(page, 'And two dogs?')

  expect(chat.tokens).toEqual([`${siteKey} 1`, undefined])
})

test('a conversation that is not accepted can be tried again, with another token', async ({
  page,
}) => {
  await open(page)
  chat.refusal = 403
  await field(page).fill('Can I bring my dog?')
  await sendButton(page).click()
  await expect(chatWindow(page).getByText(/not accepted/i)).toBeVisible()
  await expect(field(page)).toHaveValue('Can I bring my dog?')

  // A token works only once.
  await sendButton(page).click()
  await expect.poll(() => chat.tokens).toEqual([`${siteKey} 1`, `${siteKey} 2`])
  await expect.poll(() => chat.received.length).toBe(1)
})

for (const { limit, status, message } of [
  { limit: 'conversations of a day', status: 429, message: /today/i },
  { limit: 'tokens of the month', status: 503, message: /unavailable/i },
]) {
  test(`the chat says it when the ${limit} are spent, and keeps what was written`, async ({
    page,
  }) => {
    await open(page)
    chat.refusal = status
    await field(page).fill('Can I bring my dog?')
    await sendButton(page).click()

    await expect(chatWindow(page).getByText(message)).toBeVisible()
    await expect(field(page)).toHaveValue('Can I bring my dog?')
  })
}

test('a message has at most 2,000 characters', async ({ page }) => {
  await open(page)
  await field(page).focus()
  await page.keyboard.insertText('a'.repeat(2001))

  await expect(field(page)).toHaveValue('a'.repeat(2000))
})

test('the site works without its chat, which says that it is unavailable until it is back', async ({
  page,
}) => {
  await chat.stop()
  await open(page)
  await expect(unavailable(page)).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Rooms', exact: true }).click()
  await expect(page).toHaveURL(`${site}/rooms`)
  await expect(page.getByRole('main').getByRole('article').first()).toBeVisible()

  await chat.start()
  await expect(unavailable(page)).toHaveCount(0, reconnected)
  await ask(page, 'Are you there?')
  chat.write('I am h')
  await expect(said(page, 'I am h')).toBeVisible()

  // The answer in progress is lost with the chat.
  await chat.stop()
  await expect(unavailable(page)).toBeVisible()
  await chat.start()
  await expect(unavailable(page)).toHaveCount(0, reconnected)
  await expect(said(page, 'Are you there?')).toBeVisible()
  await expect(chatWindow(page).getByRole('button', { name: 'Try again' })).toBeVisible()
})

test('a second tab shows what is asked in the first', async ({ page, context }) => {
  await open(page)
  await ask(page, 'Do you have Wi-Fi?')
  chat.write('Yes.')
  chat.finish()
  const second = await context.newPage()
  await open(second)
  await expect(said(second, 'Yes.')).toBeVisible()

  await ask(page, 'Is it fast?')
  chat.write('Very fast.')

  await expect(said(second, 'Is it fast?')).toBeVisible()
  await expect(said(second, 'Very fast.')).toBeVisible()
  await expect(said(second, 'Yes.')).toBeVisible()
})

test('a new conversation in a second tab leaves the one of the first as it is', async ({
  page,
  context,
}) => {
  await open(page)
  await ask(page, 'Can I bring my dog?')
  chat.write('Yes.')
  chat.finish()
  chat.close()
  const second = await context.newPage()
  await open(second)
  await anotherButton(page).click()
  await ask(page, 'And my cat?')
  chat.write('Cats too.')
  chat.finish()

  await anotherButton(second).click()
  await expect(field(second)).toBeVisible()
  await ask(page, 'And two cats?')

  await expect(said(page, 'Cats too.')).toBeVisible()
})

test.describe('on a phone 390 pixels wide', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('a closed conversation offers the form, the contact of the hotel and another conversation', async ({
    page,
  }) => {
    await open(page)
    await ask(page, 'Can I bring my dog?')
    chat.write('Yes.')
    chat.finish()
    chat.close()
    const form = chatWindow(page).getByRole('link', { name: /reserv/i })
    await expect(form).toBeVisible()
    await expect(chatWindow(page).getByRole('log')).toBeFocused()
    await page.reload()
    await openButton(page).tap()

    await expect(said(page, 'Yes.')).toBeVisible()
    await expect(chatWindow(page).getByText(/limit/i)).toBeVisible()
    await expect(field(page)).toHaveCount(0)
    const [phone, email] = await page.getByRole('contentinfo').getByText(/^\+|@/).allTextContents()
    for (const contact of [phone, email]) {
      await expect(chatWindow(page)).toContainText(contact)
    }
    for (const control of [form, anotherButton(page), closeButton(page)]) {
      await expect(control).toBeInViewport({ ratio: 1 })
    }

    await form.tap()
    await expect(page).toHaveURL(`${site}/reservation`)
    await expect(chatWindow(page)).toHaveCount(0)
    await expect(page.getByRole('main').getByRole('textbox').first()).toBeInViewport()

    await openButton(page).tap()
    await anotherButton(page).tap()
    await expect(said(page, 'Yes.')).toHaveCount(0)
    await ask(page, 'And my cat?')
    expect(chat.tokens).toEqual([expect.any(String), expect.any(String)])
  })

  test('the chat can be opened, asked, read and closed by touch', async ({ page }) => {
    await page.goto(site)
    await openButton(page).tap()
    for (const control of [field(page), sendButton(page), closeButton(page)]) {
      await expect(control).toBeInViewport({ ratio: 1 })
    }
    await field(page).fill('Tell me everything')
    await sendButton(page).tap()
    await expect.poll(() => chat.received.length).toBe(1)

    const cells = (text: string) => `|${` ${text} |`.repeat(8)}\n`
    chat.write(cells('A wide column') + cells('-') + cells('$1,200') + '\n')
    chat.write(`https://long.example/${'a'.repeat(100)}\n\n`)
    chat.write('A paragraph.\n\n'.repeat(40) + 'The end.')
    chat.finish()

    await expect(said(page, 'The end.')).toBeInViewport({ ratio: 1 })
    const widths = await page.evaluate(() => [
      window.innerWidth,
      document.documentElement.scrollWidth,
    ])
    expect(widths).toEqual([390, 390])
    await expect(closeButton(page)).toBeInViewport({ ratio: 1 })
    await closeButton(page).tap()
    await expect(chatWindow(page)).toHaveCount(0)
    await expect(page.getByRole('heading', { level: 1 })).toBeInViewport()
  })
})

test('a site that is not given the address of a chat has no chat window', async ({ page }) => {
  for (const address of ['/', '/rooms', '/nearby', '/reservation']) {
    await page.goto(`${siteWithoutChat}${address}`, { waitUntil: 'networkidle' })
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(openButton(page)).toHaveCount(0)
  }
})
