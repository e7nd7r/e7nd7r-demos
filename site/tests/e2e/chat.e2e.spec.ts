import { test, expect, type Page } from '@playwright/test'
import { ChatServer, daysKept } from '../helpers/chatServer'

const site = 'http://localhost:3000'
const siteWithoutChat = 'http://localhost:3200'

// The browser waits a few seconds before it connects again.
const reconnected = { timeout: 15_000 }

let chat: ChatServer

test.beforeEach(async () => {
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
  await sendButton(page).click()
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
})

test('the answer is shown with its format, and HTML in it stays as text', async ({ page }) => {
  await open(page)
  await ask(page, 'What do you offer?')
  chat.write('**Two** things:\n\n- Breakfast\n- Surf\n\n')
  chat.write('| Room | Price |\n| :- | -: |\n| Suite | $240 |\n\n')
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
  await expect(answer.getByRole('img', { name: 'injected' })).toHaveCount(0)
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

test('an answer goes on where it was when only the connection is lost', async ({ page }) => {
  await open(page)
  await ask(page, 'When is breakfast?')
  chat.write('From eight')
  await expect(said(page, 'From eight')).toBeVisible()

  chat.cutConnections()
  chat.write(' to eleven.')
  chat.finish()

  await expect(said(page, 'From eight to eleven.')).toBeVisible(reconnected)
  await field(page).fill('Thanks')
  await expect(sendButton(page)).toBeEnabled()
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

test('the chat can be used with only the keyboard', async ({ page }) => {
  await page.goto(site)
  await openButton(page).focus()
  await page.keyboard.press('Enter')
  await expect(field(page)).toBeFocused()
  await expect(sendButton(page)).toBeEnabled()

  await page.keyboard.type('Can I pay')
  await page.keyboard.press('Shift+Enter')
  await page.keyboard.type('by card?')
  await page.keyboard.press('Enter')
  await expect.poll(() => chat.received.map(({ text }) => text)).toEqual(['Can I pay\nby card?'])
  await expect(field(page)).toBeFocused()

  await page.keyboard.press('Escape')
  await expect(chatWindow(page)).toHaveCount(0)
  await expect(openButton(page)).toBeFocused()
})

test.describe('on a phone 390 pixels wide', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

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
