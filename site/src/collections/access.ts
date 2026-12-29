import type { PayloadRequest } from 'payload'

/**
 * Whether a person is signed in. Payload's default access accepts the member of any collection that
 * can sign in, and so the keys of `apiClients` too.
 */
export const isUser = ({ req: { user } }: { req: PayloadRequest }) => user?.collection === 'users'

/** For the content: whoever signs in can read it, also with a key, and only a user can change it. */
export const changedByUsers = { create: isUser, update: isUser, delete: isUser }

/** For the collections of those who can sign in, which a key must not read. */
export const onlyForUsers = { ...changedByUsers, read: isUser }
