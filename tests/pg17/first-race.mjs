import {spawn,execFileSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import assert from 'node:assert/strict';
import {firstReservationSQL} from '../../db/free-nueva/contrato.mjs';

// Clon efímero sin cuentas de gestión. El DDL y los permisos son los de 007.
export async function firstRace(source,witness,request){
  const bin='/usr/lib/postgresql/17/bin/',db='first_lab';
  const flags=['-w','-U','supabase_admin'];
  const args=['-X','-qAt','-w','-v','ON_ERROR_STOP=1','-d',db,'-U'];
  const run=input=>execFileSync(bin+'psql',[...args,'supabase_admin'],{input,encoding:'utf8'}).trim();
  execFileSync(bin+'createdb',[...flags,'-O','postgres','-T',source,db]);
  const clients=[];
  try{
    run('TRUNCATE admin_privado.memberships,admin_privado.access_audit');
    const query="SET LOCAL sm.expected_target='"+run(witness)+"'; SET LOCAL sm.owner_request='"+
      JSON.stringify(request)+"';"+firstReservationSQL+" SELECT 1;\n";
    for(let i=0;i<2;i++){
      const ps=spawn(bin+'psql',[...args,'postgres']);
      const lines=createInterface({input:ps.stdout})[Symbol.asyncIterator]();
      const done=once(ps,'exit');
      clients.push({ps,lines,done});
      ps.stdin.write("BEGIN; SET LOCAL statement_timeout='10s';SELECT pg_backend_pid();\n");
      clients[i].pid=Number((await lines.next()).value);
    }
    const [a,b]=clients;
    a.ps.stdin.write(query);
    assert.equal((await a.lines.next()).value,'1');
    b.ps.stdin.end(query+'COMMIT;\n');
    const end=Date.now()+5000;
    while(run('SELECT '+a.pid+'=ANY(pg_blocking_pids('+b.pid+'))')!=='t'){
      assert.ok(Date.now()<end,'segunda reserva no esperó el bloqueo');
      await new Promise(resolve=>setTimeout(resolve,25));
    }
    a.ps.stdin.end('COMMIT;\n');
    assert.equal((await a.done)[0],0);
    assert.equal((await b.done)[0],3);
    assert.equal(run("SELECT count(*),(SELECT count(*) FROM admin_privado.access_audit WHERE detail->>'action'='first'),(SELECT count(*) FROM admin_privado.memberships) FROM admin_privado.invitations"),'1|1|0');
    console.log('007 dos sesiones PG bloqueadas entre sí, una primera reserva, un evento y cero membresías');
  }finally{
    for(const {ps} of clients)if(ps.exitCode===null)ps.kill();
    execFileSync(bin+'dropdb',[...flags,'--force',db]);
  }
}
