import type { Payload, PayloadRequest } from 'payload'
import path from 'path'
import { fileURLToPath } from 'url'

import type { Service } from '@/payload-types'

import {
  hotel,
  photoDescriptions,
  places,
  rooms,
  services,
  type PhotoIds,
  type PhotoName,
} from './content'

const photosFolder = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'photos')

/** Fills an empty site: its first user, the chat's key, its photos and its content. */
export async function addContent(payload: Payload, req: PayloadRequest): Promise<void> {
  const { ADMIN_EMAIL: email, ADMIN_PASSWORD: password, CHAT_API_KEY: apiKey } = process.env
  if (!email || !password) {
    throw new Error('Set ADMIN_EMAIL and ADMIN_PASSWORD: they are the first user of the panel.')
  }
  if (!apiKey) {
    throw new Error('Set CHAT_API_KEY: the chat reads the content with it.')
  }
  await payload.create({ collection: 'users', data: { email, password }, req })
  await payload.create({ collection: 'apiClients', data: { enableAPIKey: true, apiKey }, req })

  const ids = {} as PhotoIds
  for (const [name, alt] of Object.entries(photoDescriptions)) {
    const filePath = path.join(photosFolder, `${name}.webp`)
    const { id } = await payload.create({ collection: 'media', data: { alt }, filePath, req })
    ids[name as PhotoName] = id
  }
  const withIds = <T extends { photos?: PhotoName[] | null }>(record: T) => ({
    ...record,
    photos: record.photos?.map((name) => ids[name]) ?? [],
  })

  // Before the rooms, which refer to them.
  const serviceIds = new Map<string, Service['id']>()
  for (const service of services) {
    const { id } = await payload.create({ collection: 'services', data: withIds(service), req })
    serviceIds.set(service.name, id)
  }
  for (const room of rooms) {
    const data = {
      ...withIds(room),
      amenities: room.amenities.map(withIds),
      includedServices: room.includedServices.map((name) => serviceIds.get(name)!),
    }
    await payload.create({ collection: 'rooms', data, req })
  }
  for (const place of places) {
    await payload.create({ collection: 'places', data: withIds(place), req })
  }
  await payload.updateGlobal({ slug: 'hotel', data: withIds(hotel), req })
}
