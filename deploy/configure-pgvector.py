"""Provision this application's dedicated vector database; no API keys printed.

Linux: run as root with --unix-peer after installing PostgreSQL + pgvector.
Windows/dev: provide a private --admin-dsn-file for a separate local cluster.
"""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
from urllib.parse import quote,urlparse,unquote

ROOT=Path(__file__).resolve().parents[1]
ROLE='info_verifier_vector';DATABASE='scamcheck_vectors'


def main():
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--unix-peer',action='store_true')
    group.add_argument('--admin-dsn-file')
    parser.add_argument('--port',type=int,default=5432)
    args=parser.parse_args()
    if not 1024<=args.port<=65535:raise ValueError('Invalid port')
    from dotenv import dotenv_values
    env=ROOT/'backend/.env'
    if not env.exists():raise RuntimeError('Configure backend/.env first')
    old=env.read_text(encoding='utf-8-sig');values=dotenv_values(env)
    existing=values.get('SCAMCHECK_PGVECTOR_DSN') or ''
    if existing and 'replace-with-' not in existing:
        parsed=urlparse(existing)
        if parsed.hostname!='127.0.0.1' or (parsed.port or 5432)!=args.port or parsed.path!='/'+DATABASE or parsed.username!=ROLE:
            raise RuntimeError('Existing vector configuration targets another database; retained unchanged')
        password=unquote(parsed.password or '')
    else:password=secrets.token_urlsafe(30)
    # Tokens and fixed identifiers are generated here, never interpolated from
    # arbitrary SQL input. Passwords go over stdin / DB parameters, not argv.
    assert all(c.isalnum() or c in '-_' for c in password)
    sql=f"""DO $$ BEGIN
IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{ROLE}') THEN
CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 8;
END IF; END $$;
ALTER ROLE {ROLE} PASSWORD '{password}';
"""
    if args.unix_peer:
        def psql(database,text):
            r=subprocess.run(['runuser','-u','postgres','--','psql','-X','-q','-v','ON_ERROR_STOP=1','-d',database],
                             input=text,text=True,capture_output=True,timeout=30)
            if r.returncode:raise RuntimeError('PostgreSQL administration failed; details omitted to protect credentials')
            return r.stdout
        psql('postgres',sql)
        psql('postgres',f"SELECT 'CREATE DATABASE {DATABASE} OWNER {ROLE}' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='{DATABASE}') \\gexec\n")
        psql(DATABASE,'CREATE EXTENSION IF NOT EXISTS vector;')
    else:
        import psycopg
        from psycopg import sql as statement
        dsn=Path(args.admin_dsn_file).read_text(encoding='utf8').strip()
        with psycopg.connect(dsn,autocommit=True) as admin:
            admin.execute(sql)
            exists=admin.execute('SELECT 1 FROM pg_database WHERE datname=%s',(DATABASE,)).fetchone()
            if not exists:admin.execute(statement.SQL('CREATE DATABASE {} OWNER {}').format(statement.Identifier(DATABASE),statement.Identifier(ROLE)))
        from psycopg.conninfo import conninfo_to_dict,make_conninfo
        fields=conninfo_to_dict(dsn);fields['dbname']=DATABASE
        with psycopg.connect(make_conninfo(**fields),autocommit=True) as admin:admin.execute('CREATE EXTENSION IF NOT EXISTS vector')
    dsn=f'postgresql://{ROLE}:{quote(password,safe="")}@127.0.0.1:{args.port}/{DATABASE}'
    updates={'SCAMCHECK_PGVECTOR_DSN':dsn,'SCAMCHECK_PGVECTOR_COLLECTION':'anti_fraud'}
    # Keep an existing per-environment collection name on repeat provisioning.
    if values.get('SCAMCHECK_PGVECTOR_COLLECTION'):updates['SCAMCHECK_PGVECTOR_COLLECTION']=values['SCAMCHECK_PGVECTOR_COLLECTION']
    lines=[line for line in old.splitlines() if not any(line.startswith(k+'=') for k in updates)]
    text='\n'.join(lines)+'\n'+''.join(k+'='+json.dumps(v,ensure_ascii=False)+'\n' for k,v in updates.items())
    backup=ROOT/'.run/pgvector';backup.mkdir(parents=True,exist_ok=True,mode=0o700)
    saved=backup/('env-before-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.txt')
    fd=os.open(saved,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf8') as f:f.write(old)
    previous=env.stat()
    fd,tmp=tempfile.mkstemp(dir=env.parent,prefix='.vector-env-')
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:f.write(text)
        os.chmod(tmp,0o600)
        if hasattr(os,'chown'):os.chown(tmp,previous.st_uid,previous.st_gid)
        os.replace(tmp,env)
    finally:
        if Path(tmp).exists():Path(tmp).unlink()
    print(json.dumps({'database':DATABASE,'role':ROLE,'host':'127.0.0.1','port':args.port,
                      'extension':'vector','credentials_printed':False,'business_database_changed':False}))


if __name__=='__main__':main()
