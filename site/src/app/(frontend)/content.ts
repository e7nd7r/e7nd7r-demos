import config from '@payload-config'
import { getPayload } from 'payload'
import { cache } from 'react'

// Only signed-in users can read the content through the API. These pages show it to everyone.
const all = { pagination: false, sort: 'id', overrideAccess: true } as const

// `cache` keeps an answer only while one page is rendered, for the parts of it that ask the same.
export const getHotel = cache(async () => {
  const payload = await getPayload({ config })
  return payload.findGlobal({ slug: 'hotel', overrideAccess: true })
})

export async function getRooms() {
  const payload = await getPayload({ config })
  return (await payload.find({ collection: 'rooms', ...all })).docs
}

export const getRoom = cache(async (slug: string) => {
  // Next gives the slug encoded, as it is in the address. Decoding it would fail for some addresses.
  return (await getRooms()).find((room) => encodeURIComponent(room.slug) === slug)
})

export async function getServices() {
  const payload = await getPayload({ config })
  return (await payload.find({ collection: 'services', ...all })).docs
}

export async function getPlaces() {
  const payload = await getPayload({ config })
  return (await payload.find({ collection: 'places', ...all })).docs
}

export const countOf = (count: number, one: string, several: string) =>
  `${count} ${count === 1 ? one : several}`
