import type { CollectionConfig } from 'payload'

import { onlyForUsers } from './access'

/** Programs that read the content with a key. They cannot sign in to the admin panel. */
export const ApiClients: CollectionConfig = {
  slug: 'apiClients',
  labels: { singular: 'API client', plural: 'API clients' },
  access: onlyForUsers,
  auth: { useAPIKey: true, disableLocalStrategy: true },
  fields: [],
}
