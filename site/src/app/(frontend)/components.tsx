import Image from 'next/image'
import type { ReactNode } from 'react'

import type { Room, Service } from '@/payload-types'

/** A part of a page, which assistive technology announces by its heading. */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = title.toLowerCase().replaceAll(' ', '-')
  return (
    <section aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  )
}

export function Photos({ photos }: { photos: Room['photos'] | null | undefined }) {
  // A photo that was deleted from Media comes as its number alone.
  const found = (photos ?? []).filter((photo) => typeof photo === 'object')
  if (found.length === 0) return null
  return (
    <div className="photos">
      {found.map(({ id, url, alt }) => (
        <div className="photo" key={id}>
          {url && <Image src={url} alt={alt} fill sizes="(max-width: 700px) 100vw, 500px" />}
        </div>
      ))}
    </div>
  )
}

export function PricedService({ service }: { service: Service }) {
  return (
    <article>
      <Photos photos={service.photos} />
      <h3>{service.name}</h3>
      <p>{service.description}</p>
      {service.schedule && <p>{service.schedule}</p>}
      <p className="price">${service.price}</p>
    </article>
  )
}
