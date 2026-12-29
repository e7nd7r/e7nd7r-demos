import type { GlobalConfig } from 'payload'

import { isUser } from '../collections/access'
import { coordinates, photos } from '../collections/fields'

export const Hotel: GlobalConfig = {
  slug: 'hotel',
  access: { update: isUser },
  fields: [
    { name: 'name', type: 'text', required: true },
    { name: 'description', type: 'textarea', required: true },
    photos(),
    { name: 'address', type: 'text', required: true },
    ...coordinates,
    { name: 'phone', type: 'text', required: true },
    { name: 'email', type: 'text', required: true },
    { name: 'checkIn', type: 'text', required: true },
    { name: 'checkOut', type: 'text', required: true },
    { name: 'cancellationPolicy', type: 'textarea', required: true },
    { name: 'petPolicy', type: 'textarea', required: true },
    { name: 'childrenPolicy', type: 'textarea', required: true },
    {
      name: 'faqs',
      type: 'array',
      label: 'Frequent questions',
      required: true,
      fields: [
        { name: 'question', type: 'text', required: true },
        { name: 'answer', type: 'textarea', required: true },
      ],
    },
  ],
}
