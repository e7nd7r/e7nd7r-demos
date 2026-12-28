import * as migration_20261228_204651_create_schema from './20261228_204651_create_schema';

export const migrations = [
  {
    up: migration_20261228_204651_create_schema.up,
    down: migration_20261228_204651_create_schema.down,
    name: '20261228_204651_create_schema'
  },
];
