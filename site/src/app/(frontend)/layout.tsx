import type { Metadata } from 'next'
import Link from 'next/link'
import type { ReactNode } from 'react'

import { Chat } from './chat'
import { getHotel } from './content'
import './styles.css'

// For every page: otherwise a production build keeps the content it had when it was built.
export const dynamic = 'force-dynamic'

export async function generateMetadata(): Promise<Metadata> {
  const { name, description } = await getHotel()
  return { title: { default: name, template: `%s | ${name}` }, description }
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const hotel = await getHotel()
  const chatUrl = process.env.CHAT_URL

  return (
    <html lang="en">
      <body>
        <header>
          <nav>
            <Link href="/">Home</Link>
            <Link href="/rooms">Rooms</Link>
            <Link href="/nearby">Nearby</Link>
            <Link href="/reservation">Reservation</Link>
          </nav>
        </header>
        <main>{children}</main>
        <footer>
          <p>{hotel.name}</p>
          <p>{hotel.address}</p>
          <p>{hotel.phone}</p>
          <p>{hotel.email}</p>
          <p>This is a demo: the hotel does not exist.</p>
        </footer>
        {chatUrl && (
          <Chat url={chatUrl} siteKey={process.env.TURNSTILE_SITE_KEY ?? ''}>
            <p>
              <Link href="/reservation">Open the reservation form</Link>, or contact the hotel:{' '}
              {hotel.phone}, {hotel.email}.
            </p>
          </Chat>
        )}
      </body>
    </html>
  )
}
