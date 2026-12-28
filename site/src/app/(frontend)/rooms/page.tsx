import type { Metadata } from 'next'
import Link from 'next/link'

import { Photos } from '../components'
import { countOf, getRooms } from '../content'

export const metadata: Metadata = { title: 'Rooms' }

export default async function RoomsPage() {
  const rooms = await getRooms()

  return (
    <>
      <h1>Rooms</h1>
      <div className="cards">
        {rooms.map((room) => (
          <article key={room.id}>
            <Photos photos={room.photos.slice(0, 1)} />
            <h2>
              <Link href={`/rooms/${room.slug}`}>{room.name}</Link>
            </h2>
            <p>{countOf(room.capacity, 'person', 'people')}</p>
            <p className="price">${room.pricePerNight} per night</p>
          </article>
        ))}
      </div>
    </>
  )
}
