import assert from 'node:assert/strict';
import { sessionClass } from './admin-session.mjs';

export const AdminSession = sessionClass(class {});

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
  let row, first, receipt;
  return {
    sql: {
      exec(sql, ...args) {
        if (sql.startsWith('CREATE TABLE')) return;
        if (sql.startsWith('SELECT binding, expires FROM totp_return')) {
          return { toArray: () => receipt ? [{ ...receipt }] : [] };
        }
        if (sql.startsWith('INSERT INTO totp_return')) {
          assert.equal(receipt, undefined);
          receipt = { binding: args[0], expires: args[1] };
          return;
        }
        if (sql.startsWith('DELETE FROM totp_return')) {
          receipt = undefined;
          return;
        }
        if (sql.startsWith('SELECT binding, expires FROM login_form')) {
          return { toArray: () => first ? [{ ...first }] : [] };
        }
        if (sql.startsWith('INSERT INTO login_form')) {
          first = { binding: args[0], expires: args[1] };
          return;
        }
        if (sql.startsWith('DELETE FROM login_form')) {
          first = undefined;
          return;
        }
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
      const previous = row, priorForm = first;
      try {
        const result = work();
        assert.ok(!(result instanceof Promise));
        return result;
      } catch (error) {
        row = previous;
        first = priorForm;
        throw error;
      }
    },
  };
}

export function context() {
  let deadline;
  const storage = sqlite ? sqliteStorage() : memoryStorage();
  storage.sync = async () => {};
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
