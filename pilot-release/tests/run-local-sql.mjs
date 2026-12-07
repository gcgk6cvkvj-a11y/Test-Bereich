import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

// A disposable in-memory PostgreSQL check. Never connects to an actual project.
// Usage: node tests/run-local-sql.mjs /path/to/local/pglite/dist/index.js
const modulePath = process.argv[2];
if (!modulePath || process.argv.length !== 3) throw new Error('Provide the installed local PGlite module path.');
const { PGlite } = await import(pathToFileURL(resolve(modulePath)));
const db = new PGlite();
const migration = new URL('../supabase/migrations/20261205222852_add_isolated_school_pilot.sql', import.meta.url);
const fixture = new URL('../supabase/tests/school_pilot_scope.sql', import.meta.url);
try {
  await db.exec(`
    CREATE ROLE anon NOLOGIN;
    CREATE ROLE authenticated NOLOGIN;
    CREATE SCHEMA auth;
    CREATE TABLE auth.users(id uuid PRIMARY KEY,email text,aud text,role text,created_at timestamptz,updated_at timestamptz);
    CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE SQL STABLE
      AS $$ SELECT nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
    GRANT USAGE ON SCHEMA public, auth TO anon, authenticated;
  `);
  await db.exec(await readFile(migration, 'utf8'));
  await db.exec(await readFile(fixture, 'utf8'));
  await db.exec(await readFile(new URL('../supabase/migrations/20261207103000_add_operator_school_overview.sql', import.meta.url), 'utf8'));
  await db.exec(await readFile(new URL('../supabase/tests/operator_school_overview.sql', import.meta.url), 'utf8'));
  const check = await db.query('SELECT count(*)::int AS schools FROM public.gc_pilot_schools');
  const accounts = await db.query('SELECT count(*)::int AS users FROM auth.users');
  assert.equal(check.rows[0].schools, 0, 'fictional schools must be rolled back');
  assert.equal(accounts.rows[0].users, 0, 'fictional accounts must be rolled back');
  console.log('PASS school isolation, operator-only aggregate overview and fixture rollback in local PostgreSQL. Auth, e-mail and hosting were not tested.');
} finally {
  await db.close();
}
