import type { CollectionConfig } from 'payload'

import { changedByUsers } from './access'
import { photos, wholeNumber } from './fields'

/** One record per type of room, not per physical room. */
export const Rooms: CollectionConfig = {
  slug: 'rooms',
  access: changedByUsers,
  admin: { useAsTitle: 'name', defaultColumns: ['name', 'type', 'capacity', 'pricePerNight'] },
  fields: [
    { name: 'name', type: 'text', required: true },
    {
      name: 'slug',
      type: 'text',
      required: true,
      unique: true,
      admin: { description: "The end of the address of the room's page, such as garden-room" },
    },
    { name: 'type', type: 'text', required: true },
    { name: 'description', type: 'textarea', required: true },
    wholeNumber('pricePerNight', { admin: { description: 'US dollars, taxes included' } }),
    wholeNumber('capacity', { admin: { description: 'How many people fit' } }),
    { name: 'beds', type: 'text', required: true },
    wholeNumber('quantity', { admin: { description: 'How many rooms of this type there are' } }),
    { name: 'roomNumbers', type: 'text' },
    photos(),
    {
      name: 'amenities',
      type: 'array',
      required: true,
      fields: [
        { name: 'name', type: 'text', required: true },
        { name: 'description', type: 'textarea' },
        photos({ required: false }),
      ],
    },
    {
      name: 'includedServices',
      type: 'relationship',
      relationTo: 'services',
      hasMany: true,
      admin: { description: "The services that the room's price includes" },
    },
  ],
}
