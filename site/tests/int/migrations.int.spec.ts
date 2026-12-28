import config from '@/payload.config'
import { getPayload } from 'payload'
import { expect, it } from 'vitest'

it('has a schema that comes only from migrations', async () => {
  const payload = await getPayload({ config })
  const { docs } = await payload.find({ collection: 'payload-migrations', pagination: false })

  expect(docs.length).toBeGreaterThan(0)
  // Payload records a schema that it pushed by itself as batch -1.
  expect(docs.filter(({ batch }) => batch === -1)).toEqual([])
})
