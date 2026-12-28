import * as migration_20261228_204651_create_schema from './20261228_204651_create_schema';
import * as migration_20261228_213000_add_content from './20261228_213000_add_content';

export const migrations = [
  {
    up: migration_20261228_204651_create_schema.up,
    down: migration_20261228_204651_create_schema.down,
    name: '20261228_204651_create_schema'
  },
  {
    up: migration_20261228_213000_add_content.up,
    down: migration_20261228_213000_add_content.down,
    name: '20261228_213000_add_content'
  },
];
