import { test, expect, type Locator, type Page } from '@playwright/test'
import { getPayload } from 'payload'
import config from '../../src/payload.config.js'
import type { Hotel, Room } from '../../src/payload-types.js'

const site = 'http://localhost:3000'
const address = `${site}/reservation`

let hotel: Hotel
let rooms: Room[]
let smallest: Room
let largest: Room

test.beforeAll(async () => {
  const payload = await getPayload({ config })
  hotel = await payload.findGlobal({ slug: 'hotel' })
  rooms = (await payload.find({ collection: 'rooms', pagination: false })).docs
  const bySize = [...rooms].sort((a, b) => a.capacity - b.capacity)
  smallest = bySize[0]
  largest = bySize[bySize.length - 1]
})

// Words that appear nowhere else, and that stay as they are inside an address or a request body.
const typedName = 'Quetzalli Zyxwvut'
const typedEmail = 'qzj9137@visitor.example'
const typedWords = ['Quetzalli', 'Zyxwvut', 'qzj9137', '2031-03-1']

const fields = (page: Page) => ({
  name: page.getByLabel('Name', { exact: true }),
  email: page.getByLabel('E-mail', { exact: true }),
  arrival: page.getByLabel('Arrival', { exact: true }),
  departure: page.getByLabel('Departure', { exact: true }),
  people: page.getByLabel('Number of people', { exact: true }),
  room: page.getByLabel('Room type', { exact: true }),
})

async function fill(page: Page) {
  const { name, email, arrival, departure, people, room } = fields(page)
  await name.fill(typedName)
  await email.fill(typedEmail)
  await arrival.fill('2031-03-10')
  await departure.fill('2031-03-14')
  await people.fill('2')
  await room.selectOption({ label: smallest.name })
}

const sendButton = (page: Page) => page.getByRole('button', { name: 'Send', exact: true })

const notice = (page: Page) => page.getByRole('main').getByText(/no reservation was made/i)

async function expectSent(page: Page) {
  await expect(notice(page)).toBeVisible()
  await expect(notice(page)).toContainText(/this is a demo/i)
}

/** Sends a form that has something wrong in it, which must not count as sent. */
async function expectRefused(page: Page, reason: string) {
  await sendButton(page).click()
  await expect(notice(page), reason).toHaveCount(0)
}

test('the navigation of every page leads to the reservation form', async ({ page }) => {
  const addresses = ['/', '/rooms', ...rooms.map(({ slug }) => `/rooms/${slug}`), '/nearby']

  for (const from of addresses) {
    await page.goto(`${site}${from}`)
    await page
      .getByRole('navigation')
      .getByRole('link', { name: 'Reservation', exact: true })
      .click()
    await expect(page, from).toHaveURL(address)
    for (const field of Object.values(fields(page))) await expect(field).toBeVisible()
    await expect(sendButton(page)).toBeVisible()
  }
})

test("the reservation page has the hotel's contact, address and demo notice at its foot", async ({
  page,
}) => {
  await page.goto(address)
  const footer = page.getByRole('contentinfo')

  for (const text of [hotel.name, hotel.address, hotel.phone, hotel.email]) {
    await expect(footer).toContainText(text)
  }
  await expect(footer).toContainText(/this is a demo/i)
})

test('the form offers every room type', async ({ page }) => {
  await page.goto(address)
  const options = fields(page).room.getByRole('option')

  for (const { name } of rooms) {
    await expect(options.filter({ hasText: name })).toHaveCount(1)
  }
})

test('sending the form shows that this is a demo and that no reservation was made', async ({
  page,
}) => {
  await page.goto(address)
  await expect(notice(page)).toHaveCount(0)

  await fill(page)
  await sendButton(page).click()

  await expectSent(page)
  await expect(page).toHaveURL(address)
})

const required = ['name', 'email', 'arrival', 'departure', 'people', 'room'] as const

for (const missing of required) {
  test(`the form is not sent without its ${missing}`, async ({ page }) => {
    await page.goto(address)
    await fill(page)
    const field: Locator = fields(page)[missing]
    // The empty choice of the list of rooms is the one it starts with.
    if (missing === 'room') await field.selectOption({ index: 0 })
    else await field.fill('')

    await expectRefused(page, missing)
  })
}

test('the departure has to be after the arrival', async ({ page }) => {
  await page.goto(address)
  await fill(page)
  const { arrival, departure } = fields(page)

  await departure.fill('2031-03-10')
  await expectRefused(page, 'leaving the day of arrival')
  await departure.fill('2031-03-09')
  await expectRefused(page, 'leaving before arriving')
  // The arrival is changed after the departure was accepted.
  await departure.fill('2031-03-14')
  await arrival.fill('2031-03-15')
  await expectRefused(page, 'arrival moved past the departure')

  await arrival.fill('2031-03-13')
  await sendButton(page).click()
  await expectSent(page)
})

test('no more people than the room holds, in any room', async ({ page }) => {
  for (const room of rooms) {
    await page.goto(address)
    await fill(page)
    const fieldsOnPage = fields(page)
    await fieldsOnPage.room.selectOption({ label: room.name })

    await fieldsOnPage.people.fill(String(room.capacity + 1))
    await expectRefused(page, `too many for ${room.name}`)
    await fieldsOnPage.people.fill('0')
    await expectRefused(page, 'nobody')

    await fieldsOnPage.people.fill(String(room.capacity))
    await sendButton(page).click()
    await expectSent(page)
  }
})

test('a smaller room chosen afterwards is checked against the number of people', async ({
  page,
}) => {
  expect(smallest.capacity).toBeLessThan(largest.capacity)
  await page.goto(address)
  await fill(page)
  const { people, room } = fields(page)
  await room.selectOption({ label: largest.name })
  await people.fill(String(largest.capacity))

  await room.selectOption({ label: smallest.name })
  await expectRefused(page, 'the people no longer fit')

  await room.selectOption({ label: largest.name })
  await sendButton(page).click()
  await expectSent(page)
})

/** Every request from now on, with all that it carries. */
function recordRequests(page: Page) {
  const requests: Promise<string>[] = []
  page.context().on('request', (request) => {
    requests.push(
      request
        .allHeaders()
        .then((headers) =>
          decodeURIComponent(
            [request.url(), request.postData() ?? '', ...Object.values(headers)].join(' '),
          ),
        ),
    )
  })
  return () => Promise.all(requests)
}

/** Time for a request that the page might make a moment after what caused it. */
const settle = (page: Page) => page.waitForTimeout(1000)

test('filling in and sending the form makes no request', async ({ page }) => {
  // The page asks in advance for the pages that its links lead to.
  await page.goto(address, { waitUntil: 'networkidle' })
  const recorded = recordRequests(page)

  await fill(page)
  await sendButton(page).click()
  await expectSent(page)
  await settle(page)
  expect(await recorded()).toEqual([])

  // Nor does anything typed go out when the visitor leaves the page.
  await page.getByRole('navigation').getByRole('link', { name: 'Home', exact: true }).click()
  await expect(page).toHaveURL(`${site}/`)
  await settle(page)
  for (const request of await recorded()) {
    for (const word of typedWords) expect(request).not.toContain(word)
  }
})

test("nothing typed goes out before the page's scripts run", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false })
  const page = await context.newPage()
  await page.goto(address, { waitUntil: 'networkidle' })
  const recorded = recordRequests(page)

  await fill(page)
  // Both ways a visitor can send a form. Forced, because the button may be disabled.
  await fields(page).name.press('Enter')
  await sendButton(page).click({ force: true })
  await settle(page)

  expect(await recorded()).toEqual([])
  await context.close()
})

test('nothing typed is kept in the browser', async ({ page }) => {
  await page.goto(address)
  await fill(page)
  await sendButton(page).click()
  await expectSent(page)
  await settle(page)

  const stored = JSON.stringify([
    await page.context().storageState({ indexedDB: true }),
    await page.evaluate(() => Object.entries(sessionStorage)),
  ])
  for (const word of typedWords) expect(stored).not.toContain(word)

  await page.reload()
  await expect(fields(page).name).toHaveValue('')
  await expect(fields(page).email).toHaveValue('')
})

test.describe('on a phone 390 pixels wide', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('the form can be filled in and sent by touch', async ({ page }) => {
    await page.goto(`${site}/`)
    await page.getByRole('navigation').getByRole('link', { name: 'Reservation', exact: true }).tap()
    await expect(page).toHaveURL(address)

    for (const control of [...Object.values(fields(page)), sendButton(page)]) {
      await control.tap()
      await expect(control).toBeInViewport({ ratio: 1 })
      // The smallest target that the accessibility guidelines accept.
      const box = await control.boundingBox()
      expect(box?.height).toBeGreaterThanOrEqual(24)
    }
    await fill(page)
    await sendButton(page).tap()
    await expectSent(page)

    // A page that is too wide makes a phone zoom out, which widens the window too.
    const widths = await page.evaluate(() => [
      window.innerWidth,
      document.documentElement.scrollWidth,
    ])
    expect(widths).toEqual([390, 390])
  })
})
