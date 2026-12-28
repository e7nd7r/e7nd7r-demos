import { test, expect, type Page } from '@playwright/test'
import { getPayload } from 'payload'
import config from '../../src/payload.config.js'
import type { Service } from '../../src/payload-types.js'
import { login } from '../helpers/login'

const site = 'http://localhost:3000'

async function changePrice(page: Page, address: string, field: string, price: number) {
  await page.goto(`${site}/admin/collections/${address}`)
  await page.locator(`#field-${field}`).fill(String(price))
  await page.click('#action-save')
  await expect(page.getByText(/updated successfully/i)).toBeVisible()
}

async function expectOnPage(page: Page, address: string, price: number) {
  await page.goto(`${site}${address}`)
  // The text as it is laid out: otherwise "$120" above "4 rooms" is read as "$1204 rooms".
  await expect(page.getByRole('main'), address).toContainText(new RegExp(`\\$${price}(?!\\d)`), {
    useInnerText: true,
  })
}

test.beforeEach(async ({ page }) => {
  const { ADMIN_EMAIL: email = '', ADMIN_PASSWORD: password = '' } = process.env
  await login({ page, user: { email, password } })
})

test("the site shows a room's new price as soon as the owner saves it", async ({ page }) => {
  const payload = await getPayload({ config })
  const { docs } = await payload.find({ collection: 'rooms', limit: 1 })
  const [{ id, slug, pricePerNight }] = docs
  const pages = ['/rooms', `/rooms/${slug}`]
  const price = pricePerNight + 7

  // Read before the change, so that a page kept from this visit would show the old price.
  for (const address of pages) await expectOnPage(page, address, pricePerNight)
  try {
    await changePrice(page, `rooms/${id}`, 'pricePerNight', price)
    for (const address of pages) await expectOnPage(page, address, price)
  } finally {
    await payload.update({ collection: 'rooms', id, data: { pricePerNight } })
  }
})

test("the site shows a service's new price as soon as the owner saves it", async ({ page }) => {
  const payload = await getPayload({ config })
  const { docs: rooms } = await payload.find({ collection: 'rooms', pagination: false })
  const { docs: services } = await payload.find({ collection: 'services', pagination: false })
  // A service that some room leaves out, because only there does the room's page show its price.
  const [{ service, room }] = services.flatMap((service) =>
    rooms
      .filter((room) =>
        (room.includedServices as Service[]).every((included) => included.id !== service.id),
      )
      .map((room) => ({ service, room })),
  )
  const pages = ['/', `/rooms/${room.slug}`]
  const price = service.price + 7

  for (const address of pages) await expectOnPage(page, address, service.price)
  try {
    await changePrice(page, `services/${service.id}`, 'price', price)
    for (const address of pages) await expectOnPage(page, address, price)
  } finally {
    await payload.update({ collection: 'services', id: service.id, data: { price: service.price } })
  }
})
