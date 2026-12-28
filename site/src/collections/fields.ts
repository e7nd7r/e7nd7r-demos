import type { Field, NumberField, UploadField } from 'payload'
import { number } from 'payload/shared'

export const wholeNumber = (
  name: string,
  options: Pick<NumberField, 'admin' | 'hooks'> = {},
): Field => ({
  name,
  type: 'number',
  required: true,
  min: 1,
  ...options,
  // A custom validation replaces Payload's own, which checks `required` and `min`.
  validate: (value: unknown, args: Parameters<typeof number>[1]) =>
    typeof value === 'number' && !Number.isInteger(value)
      ? 'Enter a whole number'
      : number(value as number, args),
})

export const photos = (options: Pick<UploadField, 'required'> = { required: true }): Field => ({
  name: 'photos',
  type: 'upload',
  relationTo: 'media',
  hasMany: true,
  ...options,
})

export const coordinates: Field[] = [
  { name: 'latitude', type: 'number', required: true, min: -90, max: 90 },
  { name: 'longitude', type: 'number', required: true, min: -180, max: 180 },
]
