-- Solo datos ficticios. Las proporciones son controles de prueba, nunca reglas de importación.
INSERT INTO pg_temp.sm_institutions
SELECT md5('i'||n)::uuid,'Institución de prueba '||n,'institucion-'||n,false FROM generate_series(1,29) n;
INSERT INTO pg_temp.sm_categories
SELECT md5('k'||n)::uuid,'Área de prueba '||n,false FROM generate_series(1,21) n;
INSERT INTO pg_temp.sm_courses
SELECT md5('c'||n)::uuid,md5('i'||(1+n%12))::uuid,md5('k'||(1+n%13))::uuid,'Programa de prueba '||n,
       'programa-'||n,'https://catalogo.invalid/'||n,CASE n%3 WHEN 1 THEN 120.50 WHEN 2 THEN 0 END,
       CASE n%3 WHEN 1 THEN 'precio' WHEN 2 THEN 'gratis' ELSE 'consultar' END,
       'Virtual','12 horas',E'Descripción de ensayo\nLínea '||n,'Temario '||n,'Público '||n,
       'Requisitos '||n,'Constancia '||n,'Beneficios '||n,'Objetivos '||n,
       CASE WHEN n BETWEEN 55 AND 57 OR n BETWEEN 105 AND 116 OR n IN (180,181) THEN DATE '2025-02-01' END,
       'Inicio sin confirmar','Curso','https://catalogo.invalid/folleto/'||n,
       CASE WHEN n%2=0 THEN 2134.56 END,'Inicial',CASE WHEN n%3=1 THEN 3.25 END,n,n+1,
       '2025-01-01Z','2025-01-02Z',n>104,n<=54 OR n>177,
       CASE WHEN n=352 THEN 'published' WHEN n IN (178,179) THEN 'draft' ELSE 'pending_review' END,NULL
FROM generate_series(1,352) n;
