import type { CollectionConfig } from 'payload'

import { onlyForUsers } from './access'

export const Users: CollectionConfig = {
  slug: 'users',
  access: onlyForUsers,
  admin: {
    useAsTitle: 'email',
  },
  auth: true,
  fields: [
    // Email added by default
    // Add more fields as needed
  ],
}
