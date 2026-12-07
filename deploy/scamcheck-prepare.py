"""Server-side preparation. Config arrives on stdin, never in argv/logs."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
DOMAIN='app8156.acapp.acwing.com.cn'


def config():
    incoming=json.load(sys.stdin)
    allowed={'API_KEY','API_BASE','MEMORY_API_KEY','MEMORY_API_BASE','MEMORY_EMBEDDING_API_KEY','MEMORY_EMBEDDING_API_BASE','MEMORY_EMBEDDING_MODEL','MEMORY_EMBEDDING_DIMENSIONS'}
    values={k:v for k,v in incoming.items() if k in allowed and v}
    values.update({'CHAT_MODEL':'qwen4-max','MEMORY_MODEL':'qwen4-max','SCAMCHECK_SECRET_KEY':secrets.token_urlsafe(48),
        'DJANGO_DEBUG':'false','DJANGO_ALLOWED_HOSTS':DOMAIN+',47.102.255.47,localhost,127.0.0.1',
        'DJANGO_CSRF_TRUSTED_ORIGINS':'https://'+DOMAIN,'DJANGO_TRUST_PROXY':'true','DJANGO_SSL_REDIRECT':'false',
        'ALLOW_REGISTRATION':'false','CORS_ALLOWED_ORIGINS':'https://'+DOMAIN,'DJANGO_MEDIA_URL':'/media/',
        'DJANGO_MEDIA_ROOT':'/var/www/scamcheck/media','ENABLE_TTS':'false','SCAMCHECK_NETWORK_MODE':'live',
        'HF_HOME':'/home/acs/.cache/scamcheck/huggingface','HF_HUB_OFFLINE':'1','XDG_CACHE_HOME':'/home/acs/.cache/scamcheck',
        'TIKTOKEN_CACHE_DIR':'/home/acs/.cache/scamcheck/tiktoken','OMP_NUM_THREADS':'2','TOKENIZERS_PARALLELISM':'false',
        'SCAMCHECK_PARSE_TIMEOUT':'240','PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK':'True'})
    path=ROOT/'backend/.env'
    if path.exists():
        print('Private server configuration already exists; retained without exposing values.')
        return
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'w',encoding='utf8') as f:
        for key,value in values.items():f.write(key+'='+json.dumps(value,ensure_ascii=False)+'\n')
    print('Private production config written (0600); model=qwen4-max; keys omitted.')


def initialize():
    os.chdir(ROOT/'backend');sys.path.insert(0,str(ROOT/'backend'))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import transaction
    from django.contrib.auth.models import User,Group,Permission
    from web.models.user import UserProfile
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backups=Path('/home/acs/scamcheck-backups')/('database-'+stamp);backups.mkdir(mode=0o700)
    old=Path('/home/acs/AIFriends/backend/db.sqlite3')
    db=ROOT/'backend/db.sqlite3'
    for source,name in [(old,'aifriends.sqlite3'),(db,'scamcheck-before.sqlite3')]:
        if source.exists():
            with sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True) as src,sqlite3.connect(backups/name) as dest:src.backup(dest)
            os.chmod(backups/name,0o600)
    call_command('migrate',interactive=False,verbosity=0)
    imported=0
    if old.exists() and not User.objects.exists():
        with sqlite3.connect('file:'+str(old)+'?mode=ro',uri=True) as source,transaction.atomic():
            source.row_factory=sqlite3.Row
            fields={f.attname for f in User._meta.fields}
            for row in source.execute('select * from auth_user'):
                values={k:row[k] for k in row.keys() if k in fields}
                for key in ['last_login','date_joined']:
                    if values.get(key):values[key]=datetime.fromisoformat(values[key]).replace(tzinfo=timezone.utc)
                User.objects.create(**values);imported+=1
            tables={r[0] for r in source.execute("select name from sqlite_master where type='table'")}
            if 'web_userprofile' in tables:
                fields={f.attname for f in UserProfile._meta.fields}
                for row in source.execute('select * from web_userprofile'):
                    values={k:row[k] for k in row.keys() if k in fields}
                    for key in ['create_time','update_time']:
                        if values.get(key):values[key]=datetime.fromisoformat(values[key]).replace(tzinfo=timezone.utc)
                    UserProfile.objects.create(**values)
            for user in User.objects.all():UserProfile.objects.get_or_create(user=user)
            def permission(app,model,code):return Permission.objects.filter(content_type__app_label=app,content_type__model=model,codename=code).first()
            for group in source.execute('select * from auth_group'):
                g=Group.objects.create(id=group['id'],name=group['name'])
                query='select p.codename,c.app_label,c.model from auth_group_permissions gp join auth_permission p on p.id=gp.permission_id join django_content_type c on c.id=p.content_type_id where gp.group_id=?'
                for row in source.execute(query,(group['id'],)):
                    p=permission(row['app_label'],row['model'],row['codename'])
                    if p:g.permissions.add(p)
            for row in source.execute('select user_id,group_id from auth_user_groups'):User.objects.get(pk=row['user_id']).groups.add(row['group_id'])
            query='select up.user_id,p.codename,c.app_label,c.model from auth_user_user_permissions up join auth_permission p on p.id=up.permission_id join django_content_type c on c.id=p.content_type_id'
            for row in source.execute(query):
                p=permission(row['app_label'],row['model'],row['codename'])
                if p:User.objects.get(pk=row['user_id']).user_permissions.add(p)
        os.chmod(db,0o600)
    old_photos=Path('/var/www/aifriends/media/user/photo')
    if old_photos.exists():shutil.copytree(old_photos,ROOT/'backend/media/user/photo',dirs_exist_ok=True)
    creds=Path.home()/'.config/scamcheck'
    creds.mkdir(parents=True,exist_ok=True,mode=0o700)
    call_command('bootstrap_admin',username='scamcheck-demo',regular_user=True,credentials_file=str(creds/'demo-credentials.txt'))
    call_command('collectstatic',interactive=False,verbosity=0)
    call_command('initialize_scamcheck_mcp')
    from django.conf import settings
    if settings.DEBUG:raise RuntimeError('DEBUG must be false')
    if not User.objects.filter(is_superuser=True,is_active=True).exists():raise RuntimeError('No administrator was preserved')
    record={'backup':str(backups),'imported_accounts':imported,'accounts':User.objects.count(),'admin_available':True,
            'local_chat_data_uploaded':False,'old_service_modified':False,'debug':settings.DEBUG,'model':settings.AGENT_MEMORY['MODEL']}
    (ROOT/'deploy/initialization-result.json').write_text(json.dumps(record,indent=2),encoding='utf8')
    print(json.dumps(record))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['config','initialize']);args=parser.parse_args()
    (config if args.action=='config' else initialize)()
