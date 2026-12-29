import type { Metadata } from 'next'

import { getRooms } from '../content'
import { ReservationForm } from './form'

export const metadata: Metadata = { title: 'Reservation' }

export default async function ReservationPage() {
  // Only what the form needs, because all that it is given is sent to the browser.
  const rooms = (await getRooms()).map(({ id, name, capacity }) => ({ id, name, capacity }))

  return (
    <>
      <h1>Reservation</h1>
      <ReservationForm rooms={rooms} />
    </>
  )
}
