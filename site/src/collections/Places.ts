import type { CollectionConfig } from 'payload'

import { changedByUsers } from './access'
import { coordinates, photos } from './fields'

export const Places: CollectionConfig = {
  slug: 'places',
  access: changedByUsers,
  admin: { useAsTitle: 'name', defaultColumns: ['name', 'category', 'travelTime'] },
  fields: [
    { name: 'name', type: 'text', required: true },
    { name: 'description', type: 'textarea', required: true },
    {
      name: 'category',
      type: 'select',
      required: true,
      options: ['beach', 'restaurant', 'activity'],
    },
    photos(),
    ...coordinates,
    { name: 'travelTime', type: 'text', required: true },
    { name: 'schedule', type: 'text' },
    {
      name: 'website',
      type: 'text',
      // The address becomes a link, so anything else, such as javascript:, must not get in.
      validate: (value: string | null | undefined) =>
        !value ||
        (/^https?:\/\//.test(value) && URL.canParse(value)) ||
        'Enter an address that starts with https://',
    },
  ],
}
