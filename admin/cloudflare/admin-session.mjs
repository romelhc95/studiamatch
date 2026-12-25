// One Durable Object per random session digest. No HTTP handler or Auth transport.
const isDigest = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const maxLifetime = 30 * 60 * 1000;

export function sessionClass(DurableObject) {
  return class AdminSession extends DurableObject {
    #storage;

    constructor(ctx, env) {
      super(ctx, env);
      this.#storage = ctx.storage;
      this.#storage.sql.exec(`CREATE TABLE IF NOT EXISTS session (
        slot INTEGER PRIMARY KEY CHECK (slot = 1),
        phase TEXT NOT NULL CHECK (phase IN ('pending', 'active', 'closed')),
        binding TEXT, expires INTEGER, revision INTEGER
      )`);
    }

    #row() {
      return this.#storage.sql.exec(
        'SELECT phase, binding, expires, revision FROM session WHERE slot = 1'
      ).toArray()[0];
    }

    #retire() {
      // A terminal marker prevents a late issue from recreating this object.
      this.#storage.sql.exec(`INSERT INTO session (slot, phase) VALUES (1, 'closed')
        ON CONFLICT(slot) DO UPDATE SET phase = 'closed', binding = NULL,
        expires = NULL, revision = NULL`);
    }

    #current() {
      const row = this.#row();
      if (!row || row.phase === 'closed') return null;
      if (row.expires <= Date.now()) {
        this.#retire();
        return null;
      }
      return row;
    }

    async issue(binding, expires) {
      const now = Date.now();
      if (!isDigest(binding) || !Number.isSafeInteger(expires)
          || expires <= now || expires > now + maxLifetime) return false;
      const reserved = this.#storage.transactionSync(() => {
        if (this.#row()) return false;
        this.#storage.sql.exec(
          "INSERT INTO session (slot, phase, expires) VALUES (1, 'pending', ?)", expires
        );
        return true;
      });
      if (!reserved) return false;
      try {
        await this.#storage.setAlarm(expires);
      } catch (error) {
        this.#storage.transactionSync(() => this.#retire());
        throw error;
      }
      return this.#storage.transactionSync(() => {
        if (this.#current()?.phase !== 'pending') return false;
        this.#storage.sql.exec(
          "UPDATE session SET phase = 'active', binding = ?, revision = 0 WHERE slot = 1", binding
        );
        return true;
      });
    }

    begin(binding) {
      return this.#storage.transactionSync(() => {
        const row = this.#current();
        if (row?.phase !== 'active' || row.binding !== binding) return null;
        this.#storage.sql.exec('UPDATE session SET revision = revision + 1 WHERE slot = 1');
        return row.revision + 1;
      });
    }

    confirm(binding, revision) {
      return this.#storage.transactionSync(() => {
        const row = this.#current();
        if (row?.phase !== 'active' || row.binding !== binding
            || row.revision !== revision || revision < 1) return false;
        this.#storage.sql.exec('UPDATE session SET revision = revision + 1 WHERE slot = 1');
        return true;
      });
    }

    async revoke() {
      this.#storage.transactionSync(() => this.#retire());
      await this.#storage.deleteAlarm();
    }

    async alarm() {
      const row = this.#storage.transactionSync(() => this.#current());
      if (row) await this.#storage.setAlarm(row.expires);
    }
  };
}
