import config from '@/payload.config'
import { addContent } from '@/seed/addContent'
import { createLocalReq, getPayload } from 'payload'
import { afterEach, expect, it, vi } from 'vitest'

afterEach(() => vi.unstubAllEnvs())

it("asks for the chat's key before it adds anything", async () => {
  const payload = await getPayload({ config })
  const create = vi.spyOn(payload, 'create')
  vi.stubEnv('CHAT_API_KEY', '')

  await expect(addContent(payload, await createLocalReq({}, payload))).rejects.toThrow(
    'CHAT_API_KEY',
  )
  expect(create).not.toHaveBeenCalled()
})
