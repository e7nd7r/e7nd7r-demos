import { Photos, PricedService, Section } from './components'
import { getHotel, getServices } from './content'

export default async function HomePage() {
  const [hotel, services] = await Promise.all([getHotel(), getServices()])

  return (
    <>
      <h1>{hotel.name}</h1>
      <p>{hotel.description}</p>
      <Photos photos={hotel.photos} />

      <Section title="Services">
        <div className="cards">
          {services.map((service) => (
            <PricedService key={service.id} service={service} />
          ))}
        </div>
      </Section>

      <Section title="Policies">
        <dl>
          <dt>Check-in</dt>
          <dd>{hotel.checkIn}</dd>
          <dt>Check-out</dt>
          <dd>{hotel.checkOut}</dd>
          <dt>Cancellation</dt>
          <dd>{hotel.cancellationPolicy}</dd>
          <dt>Pets</dt>
          <dd>{hotel.petPolicy}</dd>
          <dt>Children</dt>
          <dd>{hotel.childrenPolicy}</dd>
        </dl>
      </Section>

      <Section title="Frequent questions">
        {hotel.faqs.map(({ id, question, answer }) => (
          <div key={id}>
            <h3>{question}</h3>
            <p>{answer}</p>
          </div>
        ))}
      </Section>
    </>
  )
}
