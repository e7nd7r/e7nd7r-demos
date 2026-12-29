import { expect, test } from '@playwright/test'
import { login } from '../helpers/login'

const site = 'http://localhost:3000'

test('the owner signs in with the configured user and finds the content', async ({ page }) => {
  const { ADMIN_EMAIL: email = '', ADMIN_PASSWORD: password = '' } = process.env
  await login({ page, user: { email, password } })

  await page.goto(`${site}/admin/collections/rooms`)
  await expect(page.locator('.collection-list table tbody tr')).toHaveCount(4)

  await page.goto(`${site}/admin/globals/hotel`)
  await expect(page.locator('#field-name')).not.toHaveValue('')
})

test('anyone can open every photo', async ({ request }) => {
  const response = await request.get(`${site}/api/media?pagination=false`)
  expect(response.status()).toBe(200)
  const { docs: photos } = (await response.json()) as { docs: { url: string }[] }

  expect(photos.length).toBeGreaterThan(0)
  for (const { url } of photos) {
    const photo = await request.get(new URL(url, site).href)
    expect(photo.status(), url).toBe(200)
    expect(photo.headers()['content-type'], url).toMatch(/^image\//)
  }
})

for (const address of ['rooms', 'places', 'services', 'users', 'apiClients', 'globals/hotel']) {
  test(`the API does not answer ${address} to a visitor who has not signed in`, async ({
    request,
  }) => {
    const response = await request.get(`${site}/api/${address}`)
    expect(response.status()).toBe(403)
  })
}
