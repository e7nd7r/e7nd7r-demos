import type { MigrateDownArgs, MigrateUpArgs } from '@payloadcms/db-postgres'

import { addContent } from '../seed/addContent'

// This has to stay the last migration: it writes with the current collections, so it needs all
// their tables and columns.
export async function up({ payload, req }: MigrateUpArgs): Promise<void> {
  await addContent(payload, req)
}

// The migration before this one drops the tables, and the content with them.
export async function down(_: MigrateDownArgs): Promise<void> {}
