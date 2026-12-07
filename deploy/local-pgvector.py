"""Project-owned Windows PostgreSQL cluster; never changes an existing service."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/'.run/pgvector'


def write_private(path,text):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf8') as f:f.write(text)


def run(command):
    # A Windows postgres child can inherit stdout. A pipe would keep
    # communicate() waiting after pg_ctl exits; a temporary file cannot.
    with tempfile.TemporaryFile() as output:
        result=subprocess.run([str(x) for x in command],creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0,
                              stdout=output,stderr=subprocess.STDOUT,timeout=120)
        output.seek(0)
        details=output.read().decode('utf8',errors='replace')
    if result.returncode:
        raise RuntimeError('PostgreSQL command failed: '+details[-1000:])
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['init','start','status','stop'])
    parser.add_argument('--bin');parser.add_argument('--port',type=int,default=55432);args=parser.parse_args()
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700);config=STATE/'local-cluster.json'
    if args.action=='init' and not config.exists():
        if args.bin:binary=Path(args.bin)
        else:
            folders=sorted((Path(os.environ.get('ProgramFiles','C:/Program Files'))/'PostgreSQL').glob('*'),reverse=True)
            binary=next((p/'bin' for p in folders if (p/'bin/initdb.exe').is_file() and (p/'share/extension/vector.control').is_file()),None)
        if binary is None or not (binary/'initdb.exe').exists():raise RuntimeError('PostgreSQL with pgvector is required; pass --bin')
        data=STATE/'data';pwfile=STATE/'admin-password.txt';dsnfile=STATE/'admin-dsn.txt'
        if pwfile.exists():password=pwfile.read_text(encoding='utf8').strip()
        else:password=secrets.token_urlsafe(30);write_private(pwfile,password+'\n')
        if not (data/'PG_VERSION').exists():
            run([binary/'initdb.exe','-D',data,'--username=info_verifier_admin','--auth=scram-sha-256',
                 '--encoding=UTF8','--locale=C','--pwfile='+str(pwfile)])
            with (data/'postgresql.conf').open('a',encoding='utf8') as f:
                f.write("\nlisten_addresses = '127.0.0.1'\nport = "+str(args.port)+"\nshared_buffers = '64MB'\nmax_connections = 20\nwork_mem = '2MB'\nmaintenance_work_mem = '32MB'\n")
        if not dsnfile.exists():write_private(dsnfile,f'postgresql://info_verifier_admin:{password}@127.0.0.1:{args.port}/postgres\n')
        config.write_text(json.dumps({'bin':str(binary),'data':str(data),'port':args.port,'admin_dsn_file':str(dsnfile)},indent=2),encoding='utf8')
    if not config.exists():raise RuntimeError('Run init first')
    meta=json.loads(config.read_text());binary=Path(meta['bin']);data=Path(meta['data'])
    status=subprocess.run([str(binary/'pg_ctl.exe'),'-D',str(data),'status'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    if args.action in ['init','start'] and status.returncode:
        run([binary/'pg_ctl.exe','-D',data,'-l',STATE/'postgres.log','-w','start'])
    if args.action=='stop' and not status.returncode:run([binary/'pg_ctl.exe','-D',data,'-w','stop','-m','fast'])
    if args.action=='init':
        run([sys.executable,ROOT/'deploy/configure-pgvector.py','--admin-dsn-file',meta['admin_dsn_file'],'--port',meta['port']])
    print(json.dumps({'cluster':'project-owned','action':args.action,'port':meta['port'],'existing_windows_service_modified':False}))


if __name__=='__main__':main()
