import type { Metadata } from 'next'
import { notFound } from 'next/navigation'

import { Photos, PricedService, Section } from '../../components'
import { countOf, getRoom, getServices } from '../../content'

type Props = { params: Promise<{ slug: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const room = await getRoom((await params).slug)
  return { title: room?.name }
}

export default async function RoomPage({ params }: Props) {
  const [room, services] = await Promise.all([getRoom((await params).slug), getServices()])
  if (!room) notFound()

  const includedIds = (room.includedServices ?? []).map((service) =>
    typeof service === 'object' ? service.id : service,
  )
  const included = services.filter(({ id }) => includedIds.includes(id))
  const others = services.filter(({ id }) => !includedIds.includes(id))

  return (
    <>
      <h1>{room.name}</h1>
      <p className="price">${room.pricePerNight} per night, taxes included</p>
      <p>{room.description}</p>
      <Photos photos={room.photos} />
      <dl>
        <dt>Type</dt>
        <dd>{room.type}</dd>
        <dt>Capacity</dt>
        <dd>{countOf(room.capacity, 'person', 'people')}</dd>
        <dt>Beds</dt>
        <dd>{room.beds}</dd>
        <dt>In the hotel</dt>
        <dd>{countOf(room.quantity, 'room', 'rooms')} of this type</dd>
        {room.roomNumbers && (
          <>
            <dt>Room numbers</dt>
            <dd>{room.roomNumbers}</dd>
          </>
        )}
      </dl>

      <Section title="Amenities">
        <ul>
          {room.amenities.map(({ id, name, description, photos }) => (
            <li key={id}>
              <strong>{name}</strong>
              {description && <p>{description}</p>}
              <Photos photos={photos} />
            </li>
          ))}
        </ul>
      </Section>

      {included.length > 0 && (
        <Section title="Included in the price">
          {/* Not the description, which says what the service costs per person, day or trip. */}
          <div className="cards">
            {included.map((service) => (
              <article key={service.id}>
                <h3>{service.name}</h3>
                {service.schedule && <p>{service.schedule}</p>}
              </article>
            ))}
          </div>
        </Section>
      )}

      {others.length > 0 && (
        <Section title="Other services">
          <div className="cards">
            {others.map((service) => (
              <PricedService key={service.id} service={service} />
            ))}
          </div>
        </Section>
      )}
    </>
  )
}
