import { test, expect, type Locator, type Page } from '@playwright/test'
import { getPayload } from 'payload'
import config from '../../src/payload.config.js'
import type { Hotel, Media, Place, Room, Service } from '../../src/payload-types.js'

const site = 'http://localhost:3000'

let hotel: Hotel
let rooms: Room[]
let places: Place[]
let services: Service[]

// What the pages have to show is whatever Payload holds.
test.beforeAll(async () => {
  const payload = await getPayload({ config })
  const all = { pagination: false, depth: 2 } as const
  hotel = await payload.findGlobal({ slug: 'hotel', depth: 2 })
  rooms = (await payload.find({ collection: 'rooms', ...all })).docs
  places = (await payload.find({ collection: 'places', ...all })).docs
  services = (await payload.find({ collection: 'services', ...all })).docs
})

const dollars = (amount: number) => new RegExp(`\\$${amount}(?!\\d)`)
const dollarsPerNight = (amount: number) =>
  new RegExp(`\\$${amount}(?!\\d)[^$\\d]{0,20}\\bnight\\b`, 'i')
const people = (count: number) => new RegExp(`\\b${count} (people|person)\\b`)
const addresses = () => ['/', '/rooms', ...rooms.map(({ slug }) => `/rooms/${slug}`), '/nearby']

/** The part of the page that has this heading. */
const region = (page: Page, name: string) => page.getByRole('region', { name, exact: true })

/** The block that describes one room, place or service, in the whole page or in a part of it. */
const entry = (page: Page, name: string, within: Page | Locator = page) =>
  within.getByRole('article').filter({
    // Playwright searches for this from inside each article, so it can't start from `within`,
    // which is outside them.
    has: page.getByRole('heading', { name, exact: true }),
  })

/** Reads the text as it is laid out: otherwise "Suite" above "4 people" is read as "Suite4 people". */
const expectNumber = (within: Locator, pattern: RegExp) =>
  expect(within).toContainText(pattern, { useInnerText: true })

async function expectLoadedPhotos(
  within: Page | Locator,
  photos: Room['photos'] | null | undefined,
) {
  for (const { alt } of (photos ?? []) as Media[]) {
    const image = within.getByRole('img', { name: alt, exact: true }).first()
    // Photos below the fold load only when they come into view.
    await image.scrollIntoViewIfNeeded()
    await expect(image).toBeVisible()
    await expect
      .poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth), {
        message: alt,
      })
      .toBeGreaterThan(0)
  }
}

test('the homepage shows the hotel, its photos, policies and frequent questions', async ({
  page,
}) => {
  await page.goto(site)

  await expect(page.getByRole('heading', { level: 1 })).toHaveText(hotel.name)
  await expect(page.getByRole('main')).toContainText(hotel.description)
  await expectLoadedPhotos(page, hotel.photos)

  const policies = region(page, 'Policies')
  for (const text of [
    hotel.checkIn,
    hotel.checkOut,
    hotel.cancellationPolicy,
    hotel.petPolicy,
    hotel.childrenPolicy,
  ]) {
    await expect(policies).toContainText(text)
  }

  const questions = region(page, 'Frequent questions')
  for (const { question, answer } of hotel.faqs) {
    await expect(questions.getByText(question, { exact: true })).toBeVisible()
    await expect(questions.getByText(answer, { exact: true })).toBeVisible()
  }
})

test('the homepage shows every service with its price', async ({ page }) => {
  await page.goto(site)

  for (const service of services) {
    const block = entry(page, service.name, region(page, 'Services'))
    await expect(block).toContainText(service.description)
    await expectNumber(block, dollars(service.price))
    if (service.schedule) await expect(block).toContainText(service.schedule)
    await expectLoadedPhotos(block, service.photos)
  }
})

test('the navigation leads to the rooms, to each room, nearby and back home', async ({ page }) => {
  await page.goto(site)
  const navigate = (name: string) =>
    page.getByRole('navigation').getByRole('link', { name, exact: true }).click()
  const heading = page.getByRole('heading', { level: 1 })

  for (const room of rooms) {
    await navigate('Rooms')
    await expect(page).toHaveURL(`${site}/rooms`)
    await entry(page, room.name).getByRole('link', { name: room.name }).click()
    await expect(page).toHaveURL(`${site}/rooms/${room.slug}`)
    await expect(heading).toHaveText(room.name)
  }

  await navigate('Nearby')
  await expect(page).toHaveURL(`${site}/nearby`)
  await navigate('Home')
  await expect(page).toHaveURL(`${site}/`)
  await expect(heading).toHaveText(hotel.name)
})

test('the list of rooms shows each one with its photo, capacity and price', async ({ page }) => {
  await page.goto(`${site}/rooms`)

  for (const room of rooms) {
    const block = entry(page, room.name)
    await expectNumber(block, people(room.capacity))
    await expectNumber(block, dollarsPerNight(room.pricePerNight))
    await expectLoadedPhotos(block, room.photos.slice(0, 1))
  }
})

test("a room's page shows its photos, capacity, price and everything else about it", async ({
  page,
}) => {
  for (const room of rooms) {
    await page.goto(`${site}/rooms/${room.slug}`)
    const main = page.getByRole('main')

    await expectNumber(main, people(room.capacity))
    await expectNumber(main, dollarsPerNight(room.pricePerNight))
    for (const text of [room.type, room.description, room.beds, room.roomNumbers]) {
      if (text) await expect(main).toContainText(text)
    }
    await expectNumber(main, new RegExp(`\\b${room.quantity} rooms?\\b`))
    await expectLoadedPhotos(main, room.photos)
    // Looked up in their own part, because an amenity can share a photo with the room.
    const amenities = region(page, 'Amenities')
    for (const amenity of room.amenities) {
      await expect(amenities).toContainText(amenity.name)
      if (amenity.description) await expect(amenities).toContainText(amenity.description)
      await expectLoadedPhotos(amenities, amenity.photos)
    }
  }
})

test("a room's page separates the services it includes from those that cost extra", async ({
  page,
}) => {
  for (const room of rooms) {
    await page.goto(`${site}/rooms/${room.slug}`)
    const includedIds = (room.includedServices as Service[]).map(({ id }) => id)
    const included = region(page, 'Included in the price')
    const others = region(page, 'Other services')

    for (const service of services) {
      const isIncluded = includedIds.includes(service.id)
      const block = entry(page, service.name, isIncluded ? included : others)
      await expect(block, `${room.name}: ${service.name}`).toBeVisible()
      await expect(entry(page, service.name, isIncluded ? others : included)).toHaveCount(0)
      if (isIncluded) await expect(block).not.toContainText('$')
      else await expectNumber(block, dollars(service.price))
    }
  }
})

test('the nearby page groups places by category, with a map and any website', async ({ page }) => {
  await page.goto(`${site}/nearby`)
  const categories = { beach: 'Beaches', restaurant: 'Restaurants', activity: 'Activities' }

  for (const place of places) {
    const block = entry(page, place.name, region(page, categories[place.category]))
    await expect(block).toContainText(place.description)
    await expect(block).toContainText(place.travelTime)
    if (place.schedule) await expect(block).toContainText(place.schedule)
    await expectLoadedPhotos(block, place.photos)

    const map = await block.getByRole('link', { name: /map/i }).getAttribute('href')
    expect(map).toContain(String(place.latitude))
    expect(map).toContain(String(place.longitude))

    const website = block.getByRole('link', { name: /website/i })
    if (place.website) await expect(website).toHaveAttribute('href', place.website)
    else await expect(website).toHaveCount(0)
  }
})

test("every page has the hotel's contact, address and demo notice at its foot", async ({
  page,
}) => {
  for (const address of addresses()) {
    await page.goto(`${site}${address}`)
    const footer = page.getByRole('contentinfo')

    for (const text of [hotel.name, hotel.address, hotel.phone, hotel.email]) {
      await expect(footer, address).toContainText(text)
    }
    await expect(footer, address).toContainText(/this is a demo/i)
  }
})

test('no page links to a page of the site that does not exist', async ({ page, request }) => {
  const linked = new Set<string>()
  for (const address of addresses()) {
    await page.goto(`${site}${address}`)
    const hrefs = await page
      .locator('a[href]')
      .evaluateAll((links: HTMLAnchorElement[]) => links.map((link) => link.href))
    hrefs.filter((href) => href.startsWith(`${site}/`)).forEach((href) => linked.add(href))
  }

  expect(linked.size).toBeGreaterThan(0)
  for (const href of linked) {
    expect((await request.get(href)).status(), href).toBe(200)
  }
})

test('there is no page for a room that does not exist', async ({ page }) => {
  const response = await page.goto(`${site}/rooms/no-such-room`)

  expect(response?.status()).toBe(404)
})

test('every page can be read on a 390 pixel wide screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })

  for (const address of addresses()) {
    const response = await page.goto(`${site}${address}`)
    expect(response?.status(), address).toBe(200)

    for (const link of await page.getByRole('navigation').getByRole('link').all()) {
      await expect(link, address).toBeInViewport()
    }
    const width = await page.evaluate(() => document.documentElement.scrollWidth)
    expect(width, address).toBeLessThanOrEqual(390)
  }
})
