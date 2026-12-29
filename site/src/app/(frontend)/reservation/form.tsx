'use client'

import { useState, useSyncExternalStore, type FormEvent } from 'react'

import type { Room } from '@/payload-types'

type RoomChoice = Pick<Room, 'id' | 'name' | 'capacity'>

const neverChanges = () => () => {}

export function ReservationForm({ rooms }: { rooms: RoomChoice[] }) {
  const [sent, setSent] = useState(false)
  // False in the page that the server renders, and true once its scripts run.
  const ready = useSyncExternalStore(
    neverChanges,
    () => true,
    () => false,
  )

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const field = (name: string) => form.elements.namedItem(name) as HTMLInputElement

    // Checked here, against what the fields hold now: a limit left from an earlier attempt, or
    // one not yet set for what was typed before the scripts ran, would give the wrong answer.
    const arrival = field('arrival').value
    const departure = field('departure')
    departure.setCustomValidity(
      departure.value && departure.value <= arrival
        ? 'The departure has to be after the arrival.'
        : '',
    )
    const room = rooms.find(({ id }) => String(id) === field('room').value)
    field('people').max = String(room?.capacity ?? '')

    setSent(form.reportValidity())
  }

  return (
    // The browser's own check, made before `send`, would use the limits of the earlier attempt.
    <form className="reservation" noValidate onSubmit={send}>
      <label>
        Name
        <input name="name" autoComplete="name" required />
      </label>
      <label>
        E-mail
        <input name="email" type="email" autoComplete="email" required />
      </label>
      <label>
        Arrival
        <input name="arrival" type="date" required />
      </label>
      <label>
        Departure
        <input name="departure" type="date" required />
      </label>
      <label>
        Number of people
        <input name="people" type="number" min={1} required />
      </label>
      {/* Not inside its label, which would add the chosen room to the field's name. */}
      <div>
        <label htmlFor="room">Room type</label>
        <select id="room" name="room" required defaultValue="">
          <option value="">Choose a room</option>
          {rooms.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </div>
      {/* Disabled until then, so that the browser can't send the form by itself. */}
      <button disabled={!ready}>Send</button>
      <div role="status">
        {sent && (
          // Scrolled to, because it can appear below the edge of a small screen.
          <p ref={(notice) => notice?.scrollIntoView({ block: 'nearest' })}>
            This is a demo: no reservation was made.
          </p>
        )}
      </div>
    </form>
  )
}
