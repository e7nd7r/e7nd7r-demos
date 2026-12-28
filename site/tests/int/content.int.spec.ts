import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import config from '@/payload.config'
import type { Media, Place, Room, Service } from '@/payload-types'
import { getPayload, type Payload } from 'payload'
import { beforeAll, describe, expect, it } from 'vitest'

const text = expect.stringMatching(/\S/)

let payload: Payload

beforeAll(async () => {
  payload = await getPayload({ config })
})

function expectWholeNumberAboveZero(value: unknown) {
  expect(value).toSatisfy((number) => Number.isInteger(number) && Number(number) > 0)
}

function expectPhotos(photos: (number | Media)[] | null | undefined) {
  expect(photos?.length).toBeGreaterThan(0)
  for (const photo of photos ?? []) {
    expect(photo).toMatchObject({ alt: text, url: text })
  }
}

function expectCoordinatesNearSayulita(place: { latitude: number; longitude: number }) {
  expect(Math.abs(place.latitude - 20.87)).toBeLessThan(0.5)
  expect(Math.abs(place.longitude + 105.44)).toBeLessThan(0.5)
}

describe('a newly set up site', () => {
  it('has four types of room, each with photos, capacity and price', async () => {
    const { docs: rooms } = await payload.find({ collection: 'rooms', pagination: false })

    expect(rooms).toHaveLength(4)
    expect(new Set(rooms.map(({ slug }) => slug)).size).toBe(4)
    for (const room of rooms) {
      expect(room).toMatchObject({
        name: text,
        slug: expect.stringMatching(/^[a-z0-9]+(-[a-z0-9]+)*$/),
        type: text,
        description: text,
        beds: text,
      })
      expectWholeNumberAboveZero(room.pricePerNight)
      expectWholeNumberAboveZero(room.capacity)
      expectWholeNumberAboveZero(room.quantity)
      expectPhotos(room.photos)
      expect(room.amenities?.length).toBeGreaterThan(0)
      for (const amenity of room.amenities ?? []) {
        expect(amenity).toMatchObject({ name: text })
      }
    }
  })

  it('has eight nearby places, at least two of each category', async () => {
    const { docs: places } = await payload.find({ collection: 'places', pagination: false })

    expect(places).toHaveLength(8)
    for (const category of ['beach', 'restaurant', 'activity'] satisfies Place['category'][]) {
      const inCategory = places.filter((place) => place.category === category)
      expect(inCategory.length, category).toBeGreaterThanOrEqual(2)
    }
    for (const place of places) {
      expect(place).toMatchObject({ name: text, description: text, travelTime: text })
      expectCoordinatesNearSayulita(place)
      expectPhotos(place.photos)
    }
  })

  it('has rooms that include different services, and breakfast only in some', async () => {
    const { docs: rooms } = await payload.find({ collection: 'rooms', pagination: false })
    const included = rooms.map(({ includedServices }) =>
      (includedServices ?? []).map((service) => (service as Service).name).sort(),
    )

    for (const names of included) {
      expect(names.length).toBeGreaterThan(0)
    }
    expect(new Set(included.map((names) => names.join())).size).toBe(rooms.length)
    const withBreakfast = included.filter((names) => names.includes('Breakfast'))
    expect(withBreakfast.length).toBeGreaterThan(0)
    expect(withBreakfast.length).toBeLessThan(rooms.length)
  })

  it('has four services, each with its price', async () => {
    const { docs: services } = await payload.find({ collection: 'services', pagination: false })

    expect(services).toHaveLength(4)
    for (const service of services) {
      expect(service).toMatchObject({ name: text, description: text })
      expectWholeNumberAboveZero(service.price)
    }
  })

  it('has the hotel, with its policies and six frequent questions', async () => {
    const hotel = await payload.findGlobal({ slug: 'hotel' })

    expect(hotel).toMatchObject({
      name: text,
      description: text,
      address: expect.stringContaining('Sayulita'),
      checkIn: text,
      checkOut: text,
      cancellationPolicy: text,
      petPolicy: text,
      childrenPolicy: text,
    })
    expectCoordinatesNearSayulita(hotel)
    expectPhotos(hotel.photos)
    expect(hotel.faqs).toHaveLength(6)
    for (const faq of hotel.faqs ?? []) {
      expect(faq).toMatchObject({ question: text, answer: text })
    }
  })

  it('shows contact details that cannot reach a real person', async () => {
    const { email, phone } = await payload.findGlobal({ slug: 'hotel' })

    // The .example domain and the numbers from 555-0100 to 555-0199 are reserved for fiction.
    expect(email).toMatch(/@([a-z0-9-]+\.)+example$/)
    expect(phone).toMatch(/^\+1\D*\d{3}\D*555\D*01\d{2}$/)
  })
})

describe('the content form', () => {
  // Rejected records are never saved, and a changed one is restored, so the content stays as it was.
  const service = { name: 'Test', description: 'Test' }

  it('asks for the price of every service', async () => {
    await expect(
      payload.create({ collection: 'services', data: service as Service }),
    ).rejects.toMatchObject({ data: { errors: [{ path: 'price' }] } })
  })

  it('accepts only whole dollars as the price of a service', async () => {
    await expect(
      payload.create({ collection: 'services', data: { ...service, price: 10.5 } as Service }),
    ).rejects.toMatchObject({ data: { errors: [{ path: 'price' }] } })
  })

  it('lets a room include several services, or none', async () => {
    const { docs: services } = await payload.find({ collection: 'services', depth: 0 })
    const { docs: rooms } = await payload.find({ collection: 'rooms', depth: 0, limit: 1 })
    const [{ id, includedServices: original }] = rooms
    const several = services.slice(0, 2).map((service) => service.id)
    const save = (includedServices: Room['includedServices']) =>
      payload.update({ collection: 'rooms', id, data: { includedServices }, depth: 0 })

    try {
      expect((await save(several)).includedServices).toEqual(several)
      expect((await save([])).includedServices).toEqual([])
    } finally {
      await save(original)
    }
  })

  it('accepts only whole dollars as the price of a room', async () => {
    await expect(
      payload.create({ collection: 'rooms', data: { pricePerNight: 99.5 } as Room }),
    ).rejects.toMatchObject({
      data: {
        errors: expect.arrayContaining([expect.objectContaining({ path: 'pricePerNight' })]),
      },
    })
  })
})

it('credits the source, author and licence of every photo in the repository', async () => {
  const folder = path.resolve('src/seed/photos')
  const photos = (await readdir(folder)).filter((file) => /\.(jpe?g|png|webp|avif)$/.test(file))
  const credits = (await readFile(path.join(folder, 'CREDITS.md'), 'utf8')).split('\n')

  expect(photos.length).toBeGreaterThan(0)
  for (const photo of photos) {
    const credit = credits.find((line) => line.includes(photo))
    // A table row: file, source, author, licence.
    const cells = credit?.split('|').map((cell) => cell.trim())
    expect(cells?.slice(1, 5), photo).toEqual([
      expect.stringContaining(photo),
      expect.stringContaining('https://'),
      text,
      text,
    ])
  }
})
