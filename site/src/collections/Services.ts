import type { CollectionConfig } from 'payload'

import { photos, wholeNumber } from './fields'

export const Services: CollectionConfig = {
  slug: 'services',
  admin: { useAsTitle: 'name', defaultColumns: ['name', 'included', 'price'] },
  fields: [
    { name: 'name', type: 'text', required: true },
    { name: 'description', type: 'textarea', required: true },
    photos({ required: false }),
    { name: 'schedule', type: 'text' },
    {
      name: 'included',
      type: 'checkbox',
      required: true,
      defaultValue: false,
      admin: { description: "Whether the room's price includes it" },
    },
    // Payload skips the validation of a field whose condition is false.
    wholeNumber('price', {
      admin: { description: 'US dollars', condition: (_, service) => !service?.included },
      // The form hides the price of an included service, so an old one could not be seen or cleared.
      hooks: {
        beforeChange: [({ siblingData, value }) => (siblingData.included ? null : value)],
      },
    }),
  ],
}
