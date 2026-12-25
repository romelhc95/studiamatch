import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { sessionClass } from './admin-session.mjs';

const AdminSession = sessionClass(class {});
const a = 'a'.repeat(64);
const b = 'b'.repeat(64);

// The pinned Node 20 workflow uses an in-memory storage double. Run the same
// cases with Node 22.24+ to execute every statement in native SQLite.
const sqlite = Number(process.versions.node.split('.')[0]) >= 22
  ? await import('node:sqlite') : null;

function sqliteStorage() {
  const db = new sqlite.DatabaseSync(':memory:');
  return {
    sql: {
      exec(sql, ...args) {
        const statement = db.prepare(sql);
        if (sql.startsWith('SELECT')) return { toArray: () => statement.all(...args) };
        statement.run(...args);
      },
    },
    transactionSync(work) {
      db.exec('BEGIN IMMEDIATE');
      try {
        const result = work();
        db.exec('COMMIT');
        return result;
      } catch (error) {
        db.exec('ROLLBACK');
        throw error;
      }
    },
  };
}

function memoryStorage() {
  let row;
  return {
    sql: {
      exec(sql, ...args) {
        if (sql.startsWith('CREATE TABLE')) return;
        if (sql.startsWith('SELECT')) {
          const data = row ? { ...row } : null;
          if (data && sql.startsWith('SELECT phase')) delete data.slot;
          return { toArray: () => data ? [data] : [] };
        }
        if (sql.includes("VALUES (1, 'pending', ?)")) {
          assert.equal(row, undefined);
          row = { slot: 1, phase: 'pending', binding: null, expires: args[0], revision: null };
        } else if (sql.includes("VALUES (1, 'closed')")) {
          row = { slot: 1, phase: 'closed', binding: null, expires: null, revision: null };
        } else if (sql.startsWith("UPDATE session SET phase = 'active'")) {
          row = { ...row, phase: 'active', binding: args[0], revision: 0 };
        } else if (sql.startsWith('UPDATE session SET revision = revision + 1')) {
          row = { ...row, revision: row.revision + 1 };
        } else {
          assert.fail('Consulta inesperada');
        }
      },
    },
    transactionSync(work) {
      const previous = row;
      try {
        const result = work();
        assert.ok(!(result instanceof Promise));
        return result;
      } catch (error) {
        row = previous;
        throw error;
      }
    },
  };
}

function context() {
  let deadline;
  const storage = sqlite ? sqliteStorage() : memoryStorage();
  storage.setAlarm = async time => { deadline = time; };
  storage.deleteAlarm = async () => { deadline = undefined; };
  const restart = () => new AdminSession({ storage });
  return {
    storage, restart, deadline: () => deadline,
    row() {
      const row = storage.sql.exec('SELECT * FROM session').toArray()[0];
      return row && { ...row };
    },
    async fire() {
      assert.notEqual(deadline, undefined);
      deadline = undefined;
      await restart().alarm();
    },
  };
}

function clock(t) {
  let now = 1000;
  t.mock.method(Date, 'now', () => now);
  return ms => { now += ms; };
}

function closed(object) {
  assert.deepEqual(object.row(), {
    slot: 1, phase: 'closed', binding: null, expires: null, revision: null,
  });
}

test('la configuración de certificación expone solo la clase privada SQLite', () => {
  const config = JSON.parse(readFileSync(new URL('./certification.metadata.json', import.meta.url)));
  assert.equal(config.main_module, 'certification.mjs');
  assert.deepEqual(config.bindings, [
    { type: 'durable_object_namespace', name: 'ADMIN_SESSIONS', class_name: 'AdminSession' },
  ]);
  assert.deepEqual(config.migrations.new_sqlite_classes, ['AdminSession']);
  assert.equal('fetch' in AdminSession.prototype, false);
});

test('una sesión por objeto, reinicio, aislamiento y confirmación de un solo uso', async t => {
  clock(t);
  const first = context();
  const second = context();
  assert.equal(await first.restart().issue(a, 301000), true);
  assert.equal(await second.restart().issue(b, 1801000), true);
  assert.equal(first.deadline(), 301000);
  assert.equal(await first.restart().issue(b, 301000), false);
  assert.equal(first.restart().begin(b), null);
  const prior = first.restart().begin(a);
  const current = first.restart().begin(a);
  assert.equal(first.restart().confirm(a, prior), false);
  assert.equal(first.restart().confirm(b, current), false);
  assert.equal(first.restart().confirm(a, current), true);
  assert.equal(first.restart().confirm(a, current), false);
  assert.deepEqual(first.row(), {
    slot: 1, phase: 'active', binding: a, expires: 301000, revision: 3,
  });
  const other = second.restart().begin(b);
  await first.restart().revoke();
  closed(first);
  assert.equal(first.deadline(), undefined);
  assert.equal(first.restart().confirm(a, prior), false);
  assert.equal(await first.restart().issue(a, 301000), false);
  assert.equal(second.restart().confirm(b, other), true);
});

test('alarma sin petición, entrega anticipada, vencimiento y repetición idempotente', async t => {
  const advance = clock(t);
  const first = context();
  const second = context();
  await first.restart().issue(a, 301000);
  await second.restart().issue(b, 301001);
  const pending = first.restart().begin(a);
  advance(299999);
  await first.fire();
  assert.equal(first.deadline(), 301000);
  advance(1);
  await first.fire();
  closed(first);
  assert.equal(first.deadline(), undefined);
  await first.restart().alarm();
  assert.equal(first.restart().confirm(a, pending), false);
  assert.equal(await first.restart().issue(a, 302000), false);
  assert.equal(second.restart().begin(b), 1);
  advance(1);
  assert.equal(second.restart().confirm(b, 1), false);
  closed(second);
});

test('revocación durante la programación impide emitir una sesión tardía', async t => {
  clock(t);
  const first = context();
  const session = first.restart();
  let release;
  const waiting = new Promise(resolve => { release = resolve; });
  const set = first.storage.setAlarm;
  first.storage.setAlarm = async expires => {
    await set(expires);
    await waiting;
  };
  const pending = session.issue(a, 301000);
  assert.equal(first.restart().begin(a), null);
  await first.restart().revoke();
  release();
  assert.equal(await pending, false);
  closed(first);
  assert.equal(await first.restart().issue(a, 301000), false);
  const absent = context();
  await absent.restart().revoke();
  assert.equal(await absent.restart().issue(a, 301000), false);
});

test('fallo de alarma o de cancelación conserva el cierre definitivo', async t => {
  clock(t);
  const first = context();
  first.storage.setAlarm = async () => { throw new Error('alarma simulada'); };
  await assert.rejects(first.restart().issue(a, 301000), /alarma simulada/);
  closed(first);
  assert.equal(await first.restart().issue(a, 301000), false);
  const second = context();
  await second.restart().issue(b, 301000);
  second.storage.deleteAlarm = async () => { throw new Error('cancelación simulada'); };
  await assert.rejects(second.restart().revoke(), /cancelación simulada/);
  closed(second);
  assert.equal(second.restart().begin(b), null);
  await second.fire();
  closed(second);
});

test('rechaza datos en claro y vencimientos inválidos antes de reservar', async t => {
  clock(t);
  const first = context();
  const session = first.restart();
  for (const digest of ['texto', '', null, { id: 'A' }, a + 'x']) {
    assert.equal(await session.issue(digest, 301000), false);
  }
  for (const expires of [null, 1000, 999, 1801001, Infinity, 1010.5]) {
    assert.equal(await session.issue(a, expires), false);
  }
  assert.equal(first.row(), undefined);
  assert.equal(first.deadline(), undefined);
});
