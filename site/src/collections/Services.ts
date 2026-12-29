import type { CollectionConfig } from 'payload'

import { changedByUsers } from './access'
import { photos, wholeNumber } from './fields'

export const Services: CollectionConfig = {
  slug: 'services',
  access: changedByUsers,
  admin: { useAsTitle: 'name', defaultColumns: ['name', 'price'] },
  fields: [
    { name: 'name', type: 'text', required: true },
    { name: 'description', type: 'textarea', required: true },
    photos({ required: false }),
    { name: 'schedule', type: 'text' },
    wholeNumber('price', {
      admin: { description: 'US dollars, in a room that does not include it' },
    }),
  ],
}
