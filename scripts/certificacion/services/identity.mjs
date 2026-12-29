// Listado cerrado de operaciones de 007. Sin transporte ni entradas de red.
export const grants={
  enrol:['enrol(text,jsonb)'],
  panel:['panel_command(text,text)'],
  site:['live_edition(uuid)','contact(text,jsonb)','edition_cut(uuid,bytea)'],
  flow:['pair_context(uuid)','authorized_job(jsonb)','engine_for(uuid)','run_station(jsonb)'],
  approve:['admit_station(jsonb)','approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamp with time zone)'],
};
