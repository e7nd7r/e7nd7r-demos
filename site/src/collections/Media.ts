import type { CollectionConfig } from 'payload'

import { changedByUsers } from './access'

export const Media: CollectionConfig = {
  slug: 'media',
  access: {
    ...changedByUsers,
    read: () => true,
  },
  fields: [
    {
      name: 'alt',
      label: 'Description',
      type: 'text',
      required: true,
    },
  ],
  upload: true,
}
