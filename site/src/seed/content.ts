import type { Hotel, Media, Place, Room, Service } from '@/payload-types'

/** The description of each file in `photos/`, by its name without the extension. */
export const photoDescriptions = {
  bathroom: 'Bathroom with a glass shower, a marble washbasin and a large mirror',
  'beach-waves': 'Waves breaking on golden sand, seen from above',
  breakfast: 'Bowl of scrambled eggs with radish, beside a cup of black coffee',
  ceviche: 'Ceviche topped with avocado on a blue plate, with a basket of tortilla chips',
  coffee: 'Cappuccino in a white cup on a wooden table',
  courtyard: 'Potted plants against a coral wall with a yellow shutter',
  'cove-and-jungle': 'Green jungle meeting a small sandy cove, seen from above',
  'family-loft': 'Wood-panelled loft with two beds, a desk and an arched window',
  garden: 'Garden with a hammock and a white bench under hanging plants',
  'garden-room': 'Bedroom with a low wooden bed and glass doors to a private garden',
  'jungle-path': 'Dirt path through a shady tropical forest',
  'palms-over-the-sea': 'Calm sea framed by palm trees',
  suite: 'Bright bedroom with a large bed and a balcony that faces the sea',
  surfboards: 'Row of colourful surfboards lying on the sand',
  terrace: 'Terrace with two wooden chairs among palm leaves',
  'two-bed-room': 'White room with two beds and tall windows over a garden',
  'whale-tail': 'Tail of a whale rising out of the sea',
}

export type PhotoName = keyof typeof photoDescriptions

/** A record as it is written here: with the names of its photos instead of Payload's records. */
type Content<T> = T extends (infer Item)[]
  ? Content<Item>[]
  : T extends object
    ? {
        [Key in keyof Omit<T, 'id' | 'createdAt' | 'updatedAt'>]: Key extends 'photos'
          ? PhotoName[]
          : Content<T[Key]>
      }
    : T

export type PhotoIds = Record<PhotoName, Media['id']>

type ServiceName = 'Breakfast' | 'Beach kit' | 'Airport transfer' | 'Massage'

/** The services that a room includes are written by name too. */
type RoomContent = Omit<Content<Room>, 'includedServices'> & { includedServices: ServiceName[] }

export const rooms: RoomContent[] = [
  {
    name: 'Garden Room',
    slug: 'garden-room',
    type: 'Standard',
    description:
      'A quiet room on the ground floor, with warm wood, a low king bed and glass doors that open onto its own small garden.',
    pricePerNight: 120,
    capacity: 2,
    beds: '1 king',
    quantity: 4,
    roomNumbers: '101 to 104',
    photos: ['garden-room', 'bathroom'],
    amenities: [
      { name: 'Private garden', description: 'A small walled garden with tropical plants.' },
      { name: 'Air conditioning' },
      { name: 'Wi-Fi' },
    ],
    includedServices: ['Breakfast'],
  },
  {
    name: 'Palm Room',
    slug: 'palm-room',
    type: 'Double',
    description:
      'A bright corner room with two double beds and tall windows over the palms. A good choice for friends or a family with one child.',
    pricePerNight: 150,
    capacity: 3,
    beds: '2 doubles',
    quantity: 3,
    roomNumbers: '105 to 107',
    photos: ['two-bed-room', 'bathroom'],
    amenities: [
      { name: 'Air conditioning' },
      { name: 'Wi-Fi' },
      { name: 'Television' },
      { name: 'Small fridge' },
    ],
    includedServices: ['Beach kit'],
  },
  {
    name: 'Ocean Suite',
    slug: 'ocean-suite',
    type: 'Suite',
    description:
      'A suite on the top floor, with a king bed, a sofa bed, and a balcony that faces the sea.',
    pricePerNight: 240,
    capacity: 4,
    beds: '1 king and 1 sofa bed',
    quantity: 2,
    roomNumbers: '301 and 302',
    photos: ['suite', 'terrace', 'bathroom'],
    amenities: [
      {
        name: 'Balcony',
        description: 'Two chairs, shade in the afternoon and a view of the sea.',
        photos: ['terrace'],
      },
      { name: 'Air conditioning' },
      { name: 'Wi-Fi' },
      { name: 'Coffee maker', description: 'With coffee grown in Nayarit.' },
    ],
    includedServices: ['Breakfast', 'Beach kit', 'Airport transfer'],
  },
  {
    name: 'Family Loft',
    slug: 'family-loft',
    type: 'Loft',
    description:
      'A wood-panelled loft under the roof, with two queen beds, a sofa bed, and a desk by the window. Room for the whole family.',
    pricePerNight: 210,
    capacity: 6,
    beds: '2 queens and 1 sofa bed',
    quantity: 2,
    photos: ['family-loft', 'bathroom'],
    amenities: [
      { name: 'Kitchenette', description: 'A small fridge, a microwave and dishes for six.' },
      { name: 'Ceiling fan' },
      { name: 'Air conditioning' },
      { name: 'Wi-Fi' },
    ],
    includedServices: ['Breakfast', 'Beach kit'],
  },
]

// The beaches and the hill are real. The restaurants and the companies are invented, and .example
// addresses never lead anywhere.
export const places: Content<Place>[] = [
  {
    name: 'Playa Sayulita',
    description:
      'The main beach of the town, lively all day. Its waves are gentle enough to learn to surf.',
    category: 'beach',
    photos: ['beach-waves'],
    latitude: 20.871,
    longitude: -105.4406,
    travelTime: '5 min walk',
  },
  {
    name: 'Playa los Muertos',
    description: 'A small, sheltered beach a short walk from the town, calmer than the main one.',
    category: 'beach',
    photos: ['palms-over-the-sea'],
    latitude: 20.8723,
    longitude: -105.4468,
    travelTime: '15 min walk',
  },
  {
    name: 'Playa Carricitos',
    description:
      'A quiet beach at the end of a path through the jungle. The currents are strong, so it is better for a walk than for a swim. Bring water: there are no shops.',
    category: 'beach',
    photos: ['cove-and-jungle'],
    latitude: 20.8692,
    longitude: -105.4539,
    travelTime: '35 min walk',
  },
  {
    name: 'Fogón Pelícano',
    description:
      'Ceviche, grilled fish and handmade tortillas, at shared tables under a palm roof.',
    category: 'restaurant',
    photos: ['ceviche'],
    latitude: 20.8697,
    longitude: -105.4412,
    travelTime: '4 min walk',
    schedule: 'Every day, 1:00 PM to 10:00 PM',
    website: 'https://fogon-pelicano.example',
  },
  {
    name: 'Café Tres Chachalacas',
    description: 'Coffee from the hills of Nayarit, sweet bread and long breakfasts.',
    category: 'restaurant',
    photos: ['coffee'],
    latitude: 20.8685,
    longitude: -105.4399,
    travelTime: '3 min walk',
    schedule: 'Tuesday to Sunday, 7:30 AM to 2:00 PM',
  },
  {
    name: 'Surf lesson with Ola Caracol',
    description:
      'Two hours on the main beach with an instructor, for beginners. The board is included.',
    category: 'activity',
    photos: ['surfboards'],
    latitude: 20.8709,
    longitude: -105.4412,
    travelTime: '5 min walk',
    schedule: 'Every day, 8:00 AM and 11:00 AM',
    website: 'https://ola-caracol.example',
  },
  {
    name: 'Whale watching with Aleta Serena',
    description:
      'A three-hour boat trip to look for humpback whales, which spend the winter in these waters.',
    category: 'activity',
    photos: ['whale-tail'],
    latitude: 20.8713,
    longitude: -105.4401,
    travelTime: '6 min walk',
    schedule: 'December to March, 9:00 AM',
    website: 'https://aleta-serena.example',
  },
  {
    name: 'Hike up Cerro del Mono',
    description:
      'A steep path through the forest, known as Monkey Mountain, with a wide view of the coast at the top. Go early, before the heat.',
    category: 'activity',
    photos: ['jungle-path'],
    latitude: 20.822,
    longitude: -105.4653,
    travelTime: '20 min drive',
  },
]

export const services: (Content<Service> & { name: ServiceName })[] = [
  {
    name: 'Breakfast',
    description:
      'Eggs to order, fruit, sweet bread and coffee, served in the courtyard. The price is per person.',
    photos: ['breakfast'],
    schedule: 'Every day, 7:30 AM to 10:30 AM',
    price: 14,
  },
  {
    name: 'Beach kit',
    description:
      'Towels, an umbrella and two chairs to take to the beach for the day. The price is per day.',
    price: 20,
  },
  {
    name: 'Airport transfer',
    description:
      'A private car from or to Puerto Vallarta airport, for up to four people. The price is per trip.',
    schedule: 'Any time, booked one day ahead',
    price: 85,
  },
  {
    name: 'Massage',
    description: 'A one-hour massage on the garden terrace. The price is per person.',
    schedule: 'Every day, 10:00 AM to 6:00 PM',
    price: 70,
  },
]

export const hotel: Content<Hotel> = {
  name: 'Hotel Brisa Caracola',
  description:
    'A small hotel with eleven rooms around a garden, a few minutes on foot from the beach in Sayulita.',
  photos: ['garden', 'courtyard'],
  address: '12 Camino de la Caracola, Sayulita, Nayarit, Mexico',
  latitude: 20.8689,
  longitude: -105.4407,
  // Numbers from 555-0100 to 555-0199 and .example domains are reserved, so nobody has them.
  phone: '+1 619 555 0142',
  email: 'hello@brisa-caracola.example',
  checkIn: '3:00 PM',
  checkOut: '11:00 AM',
  cancellationPolicy:
    'Free cancellation up to 7 days before arrival. After that, we charge the first night.',
  petPolicy:
    'One dog of up to 15 kg is welcome in the Garden Rooms, at no extra cost. Other rooms do not take pets.',
  childrenPolicy:
    'Children of any age are welcome and count towards the capacity of the room. Cots are free: ask for one when you book.',
  faqs: [
    {
      question: 'How do I get to the hotel from the airport?',
      answer:
        'Puerto Vallarta airport is about an hour away by car. We can pick you up: see Airport transfer in our services. You can also take a taxi or the bus to Sayulita.',
    },
    {
      question: 'Is there parking?',
      answer: 'Yes, there are six free spaces for guests. They cannot be reserved.',
    },
    {
      question: 'Is breakfast included?',
      answer:
        'It depends on the room: each one says which services its price includes. In the others you can add it: see Breakfast in our services.',
    },
    {
      question: 'Do prices change with the season?',
      answer:
        'No. Each room has one price per night all year, in US dollars with taxes included, for any number of guests that fits.',
    },
    {
      question: 'Can I leave my bags before check-in or after check-out?',
      answer: 'Yes, we keep them for free at reception on the day you arrive or leave.',
    },
    {
      question: 'Is there Wi-Fi?',
      answer: 'Yes, it is free in all the rooms and in the garden.',
    },
  ],
}
