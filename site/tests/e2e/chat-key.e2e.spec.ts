import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { login } from '../helpers/login'

const site = 'http://localhost:3000'
const key = process.env.CHAT_API_KEY ?? ''
const owner = { email: process.env.ADMIN_EMAIL ?? '', password: process.env.ADMIN_PASSWORD ?? '' }

const withKey = { Authorization: `apiClients API-Key ${key}` }

const content = ['rooms', 'places', 'services', 'media']
const accounts = ['users', 'apiClients']

/** The headers of the owner, signed in without the browser. */
async function signIn(request: APIRequestContext) {
  const response = await request.post(`${site}/api/users/login`, { data: owner })
  expect(response.status()).toBe(200)
  const { token } = (await response.json()) as { token: string }
  return { Authorization: `JWT ${token}` }
}

/** All that the owner, already signed in, finds at an address of the API. */
async function read(
  request: APIRequestContext,
  headers: { Authorization: string },
  address: string,
) {
  const response = await request.get(`${site}/api/${address}?depth=0&pagination=false`, {
    headers,
  })
  expect(response.status(), address).toBe(200)
  return (await response.json()) as Record<string, unknown> & {
    docs: ({ id: number } & Record<string, unknown>)[]
  }
}

test.describe("the chat's key", () => {
  for (const address of [...content, 'globals/hotel']) {
    test(`reads ${address}`, async ({ request }) => {
      const response = await request.get(`${site}/api/${address}`, { headers: withKey })
      expect(response.status()).toBe(200)
    })
  }

  for (const collection of accounts) {
    test(`does not read ${collection}`, async ({ request }) => {
      const [{ id }] = (await read(request, await signIn(request), collection)).docs

      for (const address of [collection, `${collection}/${id}`, `${collection}/count`]) {
        const response = await request.get(`${site}/api/${address}`, { headers: withKey })
        expect(response.status(), address).toBe(403)
      }
    })
  }

  for (const collection of [...content, ...accounts]) {
    test(`does not create, change or delete anything in ${collection}`, async ({ request }) => {
      // Once, because signing in adds a session to the user.
      const asOwner = await signIn(request)
      const before = await read(request, asOwner, collection)
      const { id, ...record } = before.docs[0]
      const all = `${site}/api/${collection}`
      const everyRecord = `${all}?where[id][exists]=true`
      const one = `${all}/${id}`

      // The same values that are already there, so that a key that can write leaves them as they were.
      const refused = {
        create: await request.post(all, { headers: withKey, data: {} }),
        'change one': await request.patch(one, { headers: withKey, data: record }),
        'change all': await request.patch(everyRecord, { headers: withKey, data: {} }),
        // A record that does not exist: a key that can delete gets 404, and nothing is lost.
        'delete one': await request.delete(`${all}/0`, { headers: withKey }),
        'delete several': await request.delete(`${all}?where[id][equals]=0`, { headers: withKey }),
      }

      for (const [action, response] of Object.entries(refused)) {
        expect.soft(response.status(), action).toBe(403)
      }
      expect(await read(request, asOwner, collection)).toEqual(before)

      // Other tests change the rest as the owner.
      if (collection === 'media') {
        const data = { alt: record.alt }
        const response = await request.patch(one, { headers: asOwner, data })
        expect(response.status()).toBe(200)
      }
    })
  }

  test('does not change the hotel', async ({ request }) => {
    const asOwner = await signIn(request)
    const before = await read(request, asOwner, 'globals/hotel')

    const response = await request.post(`${site}/api/globals/hotel`, { headers: withKey, data: {} })

    expect(response.status()).toBe(403)
    expect(await read(request, asOwner, 'globals/hotel')).toEqual(before)

    const data = { phone: before.phone }
    const asBefore = await request.post(`${site}/api/globals/hotel`, { headers: asOwner, data })
    expect(asBefore.status()).toBe(200)
  })

  test('is the only one that works', async ({ request }) => {
    for (const wrong of [`${key}x`, '']) {
      const response = await request.get(`${site}/api/rooms`, {
        headers: { Authorization: `apiClients API-Key ${wrong}` },
      })
      expect(response.status()).toBe(403)
    }
  })

  test('never reaches the browser, not even in the admin panel', async ({ page, request }) => {
    const asOwner = await signIn(request)
    const [{ id }] = (await read(request, asOwner, 'apiClients')).docs
    const [{ slug }] = (await read(request, asOwner, 'rooms')).docs
    const visited = [
      ...['/', '/rooms', `/rooms/${slug}`, '/nearby', '/reservation'],
      ...['/admin/collections/apiClients', `/admin/collections/apiClients/${id}`],
    ]
    const received = keepResponses(page)

    expect(key).not.toBe('')
    await login({ page, user: owner })
    for (const address of visited) {
      const response = await page.goto(`${site}${address}`, { waitUntil: 'networkidle' })
      expect(response?.status(), address).toBe(200)
    }

    const bodies = await received()
    expect(bodies.size).toBeGreaterThan(visited.length)
    for (const [address, body] of bodies) {
      expect(body.includes(key), address).toBe(false)
    }
  })
})

/** Keeps the pages, scripts and data that the browser receives, by address. */
function keepResponses(page: Page) {
  const bodies = new Map<string, Promise<string>>()
  page.on('response', (response) => {
    if (['document', 'script', 'fetch', 'xhr'].includes(response.request().resourceType())) {
      // A redirect has no body, and the browser drops the ones of a page that it leaves.
      const body = response.text().catch(() => '')
      bodies.set(`${bodies.size} ${response.url()}`, body)
    }
  })
  return async () =>
    new Map(await Promise.all([...bodies].map(async ([url, body]) => [url, await body] as const)))
}

test('the owner still adds, changes and deletes the users of the panel', async ({
  page,
  request,
}) => {
  const email = 'second-owner@hotel.example'
  const changed = 'changed-owner@hotel.example'
  const users = `${site}/admin/collections/users`

  await login({ page, user: owner })
  try {
    await page.goto(`${users}/create`)
    await page.fill('#field-email', email)
    await page.fill('#field-password', 'example-only')
    await page.fill('#field-confirm-password', 'example-only')
    await page.click('#action-save')
    await expect(page).toHaveURL(/\/users\/\d+/)

    await page.fill('#field-email', changed)
    await page.click('#action-save')
    await expect(page.getByText(/updated successfully/i)).toBeVisible()

    await page.goto(users)
    await expect(page.getByRole('link', { name: changed })).toBeVisible()
  } finally {
    const response = await request.delete(
      `${site}/api/users?where[email][in]=${email},${changed}`,
      { headers: await signIn(request) },
    )
    expect(response.status()).toBe(200)
    expect(((await response.json()) as { docs: unknown[] }).docs).toHaveLength(1)
  }
})
