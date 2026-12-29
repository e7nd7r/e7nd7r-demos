import type { Metadata } from 'next'

import { Photos, Section } from '../components'
import { getPlaces } from '../content'

export const metadata: Metadata = { title: 'Nearby' }

const categories = [
  { category: 'beach', title: 'Beaches' },
  { category: 'restaurant', title: 'Restaurants' },
  { category: 'activity', title: 'Activities' },
] as const

export default async function NearbyPage() {
  const places = await getPlaces()

  return (
    <>
      <h1>Nearby</h1>
      {categories.map(({ category, title }) => (
        <Section key={category} title={title}>
          <div className="cards">
            {places
              .filter((place) => place.category === category)
              .map((place) => (
                <article key={place.id}>
                  <Photos photos={place.photos} />
                  <h3>{place.name}</h3>
                  <p>{place.description}</p>
                  <p>{place.travelTime}</p>
                  {place.schedule && <p>{place.schedule}</p>}
                  <p className="links">
                    <a
                      href={`https://www.google.com/maps/search/?api=1&query=${place.latitude},${place.longitude}`}
                    >
                      Map
                    </a>
                    {place.website && <a href={place.website}>Website</a>}
                  </p>
                </article>
              ))}
          </div>
        </Section>
      ))}
    </>
  )
}
