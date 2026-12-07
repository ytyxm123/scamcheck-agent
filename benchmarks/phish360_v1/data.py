"""Offline dataset adapter. Never fetches a URL from a dataset row."""
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path,PurePosixPath
import random
import re
from urllib.parse import urlsplit,urljoin
import zipfile

import requests

ARCHIVE='https://web.cs.hacettepe.edu.tr/~selman/phish360-dataset/data/phish360.zip'
LABELS={'phish':'phishing','legit':'legitimate','legitimate':'legitimate'}
SEED=20261207


def sha(data):return hashlib.sha256(data).hexdigest()


def dump(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2,default=str)


class RemoteArchive(io.RawIOBase):
    """Read only the author's ZIP byte ranges; cache immutable original bytes.

    A full-archive SHA cannot be claimed for a ranged download. Each cached
    range and extracted member has its own SHA; ETag/size pin the source.
    """
    def __init__(self,cache):
        self.cache=Path(cache);self.cache.mkdir(parents=True,exist_ok=True)
        self.session=requests.Session();self.pos=0;self.block_size=1024*1024
        r=self.session.get(ARCHIVE,headers={'Range':'bytes=0-3','Accept-Encoding':'identity'},timeout=(20,60))
        r.raise_for_status()
        if r.status_code!=206 or not r.headers.get('Content-Range'):raise ValueError('Server must support HTTP byte ranges')
        self.size=int(r.headers['Content-Range'].split('/')[-1]);self.etag=r.headers.get('ETag')
        self.metadata={'url':ARCHIVE,'bytes':self.size,'etag':self.etag,'last_modified':r.headers.get('Last-Modified'),
                       'download_mode':'HTTP Range, selected original members','full_archive_sha256':'NOT_AVAILABLE (not downloaded in full)'}
        self.requests=[]

    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        self.pos=offset if whence==0 else self.pos+offset if whence==1 else self.size+offset
        if self.pos<0:raise ValueError('negative seek')
        return self.pos

    def read(self,n=-1):
        n=self.size-self.pos if n<0 else min(n,self.size-self.pos)
        if n<=0:return b''
        data=[];end=self.pos+n
        while self.pos<end:
            start=self.pos//self.block_size*self.block_size
            stop=min(start+self.block_size,self.size)-1
            key=sha(f'{ARCHIVE}|{self.etag}|{start}|{stop}'.encode())
            path=self.cache/(key+'.bin')
            if path.exists():blob=path.read_bytes()
            else:
                r=self.session.get(ARCHIVE,headers={'Range':f'bytes={start}-{stop}','If-Range':self.etag,'Accept-Encoding':'identity'},timeout=(20,90))
                r.raise_for_status()
                if r.status_code!=206 or r.headers.get('ETag')!=self.etag or len(r.content)!=stop-start+1:
                    raise ValueError('Archive version or range mismatch')
                blob=r.content;path.write_bytes(blob)
            self.requests.append({'start':start,'end':stop,'sha256':sha(blob),'cache':path.name})
            offset=self.pos-start;take=min(end-self.pos,len(blob)-offset)
            data.append(blob[offset:offset+take]);self.pos+=take
        return b''.join(data)


class OfflineHTML(HTMLParser):
    def __init__(self,url):
        super().__init__(convert_charrefs=True)
        self.url=url;self.suppressed=0;self.parts=[];self.forms=[];self.inputs=[];self.links=[];self.title=[];self.in_title=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag in ('script','style','noscript','template'):self.suppressed+=1
        if self.suppressed:return
        if tag=='title':self.in_title=True
        if tag=='form' and len(self.forms)<12:
            action=attrs.get('action','')
            self.forms.append({'action_raw':action[:1000],'action_resolved':urljoin(self.url,action)[:1000],
                               'method':attrs.get('method','get').lower()[:16]})
        if tag=='input' and len(self.inputs)<50:
            # Never include input values/cookies or execute event attributes.
            self.inputs.append({'type':attrs.get('type','text')[:40],'name':attrs.get('name','')[:80],
                                'placeholder':attrs.get('placeholder','')[:100]})
        if tag=='a' and len(self.links)<100:
            try:
                p=urlsplit(urljoin(self.url,attrs.get('href','')))
                if p.scheme in ('http','https') and p.hostname:self.links.append(p.hostname)
            except ValueError:pass
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript','template') and self.suppressed:self.suppressed-=1
        if tag=='title':self.in_title=False
    def handle_data(self,text):
        if self.suppressed:return
        text=re.sub(r'\s+',' ',text).strip()
        if text:self.parts.append(text)
        if self.in_title:self.title.append(text)
    def result(self):
        return {'parser':'stdlib HTMLParser; no rendering/execution/fetch','title':' '.join(self.title)[:500],
                'visible_text':' '.join(self.parts)[:7000],'forms':self.forms,'inputs':self.inputs,
                'linked_hosts':list(dict.fromkeys(self.links))[:20]}


def clean_html(raw,url):
    parser=OfflineHTML(url);parser.feed(raw);return parser.result()


def url_features(raw):
    value=raw.strip();p=urlsplit(value)
    if p.scheme not in ('http','https') or not p.hostname:raise ValueError('Not an HTTP(S) URL')
    return {'url':value,'scheme':p.scheme,'hostname':p.hostname,'url_length':len(value),
            'path_length':len(p.path),'has_userinfo':p.username is not None,'punycode':'xn--' in p.hostname,
            'query_parameter_count':len(p.query.split('&')) if p.query else 0,
            'observed_only':'Lexical features are not a phishing/safety verdict; no network access.'}


def path_parts(value):return PurePosixPath(value.replace('\\','/')).parts


def choose(metadata,count=10):
    if not 2<=count<=10 or count%2:raise ValueError('Pilot must be balanced and at most ten rows')
    rng=random.Random(SEED);selected=[]
    for label in ['phishing','legitimate']:
        candidates=sorted([r for r in metadata if r['label']==label and r['split']=='test'],key=lambda r:r['source_id'])
        if len(candidates)<count//2:raise ValueError('Insufficient original test samples')
        selected.extend(rng.sample(candidates,count//2))
    rng.shuffle(selected)
    return selected


def prepare(raw,output,count=10):
    import pyarrow.parquet as pq
    raw=Path(raw);output=Path(output)
    if (output/'manifest.json').exists():raise FileExistsError('Frozen selection already exists')
    rows=[];sources=[];label_counts={};split_counts={};all_urls=set();duplicate_urls=0
    for name in ['Phish360_phish.parquet','Phish360_legit.parquet']:
        path=raw/name;file=pq.ParquetFile(path)
        names=file.schema_arrow.names
        label_field='Class' if 'Class' in names else 'class'
        source={'name':name,'bytes':path.stat().st_size,'sha256':sha(path.read_bytes()),'rows':file.metadata.num_rows,'columns':names}
        sources.append(source)
        meta=file.read(columns=['folder_name','URL','image_path',label_field]).to_pylist()
        for idx,r in enumerate(meta):
            original_label=r[label_field]
            if original_label not in LABELS:raise ValueError('Unrecognized official label: '+str(original_label))
            parts=path_parts(r['image_path']);split=next((x for x in parts if x in ('trainval','test')),None)
            if split is None:raise ValueError('Missing original split')
            raw_url=r['URL'];features=url_features(raw_url)
            normalized=features['url']
            if normalized in all_urls:duplicate_urls+=1
            all_urls.add(normalized)
            row={'source_file':name,'source_row':idx,'source_id':str(r['folder_name']),
                 'image_path_original':r['image_path'],'url_raw':raw_url,'label_original':original_label,'label':LABELS[original_label],
                 'split':split,'url_features':features}
            row['sample_id']='s-'+sha((name+'|'+str(idx)+'|'+raw_url).encode())[:20]
            rows.append(row);label_counts[row['label']]=label_counts.get(row['label'],0)+1
            split_counts[split]=split_counts.get(split,0)+1
    selected=choose(rows,count)
    dump(output/'selection.json',{'seed':SEED,'rule':'5 per class uniformly sampled without replacement from original test split; sorted source IDs; shuffle fixed seed','rows':selected})
    import pyzipper
    remote=RemoteArchive(raw/'archive_ranges');archive=pyzipper.AESZipFile(remote)
    names=archive.namelist();available={n.replace('\\','/'):n for n in names}
    members={};unknown_images=[]
    for row in selected:
        suffix='/'.join(path_parts(row['image_path_original']))
        matches=[n for normalized,n in available.items() if normalized.endswith(suffix)]
        if len(matches)!=1:raise ValueError('Screenshot member not uniquely resolved: '+suffix)
        member=matches[0];prefix=member.rsplit('/SCREEN-SHOT/',1)[0]
        # No extractall, no traversal: fixed filenames under an opaque sample ID.
        target=output/'samples'/row['sample_id'];target.mkdir(parents=True,exist_ok=False)
        info=archive.getinfo(member)
        if info.file_size>20*1024*1024:raise ValueError('Screenshot exceeds upload limit')
        data=archive.read(member,pwd=b'phish360_trt')
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            dimensions=list(im.size);im.verify()
        (target/'screenshot.png').write_bytes(data)
        label_member=prefix+'/Label/label.txt'
        if label_member not in available:
            variants=[n for normalized,n in available.items() if normalized.lower()==label_member.lower()]
            if len(variants)!=1:raise ValueError('Original label member missing')
            label_member=variants[0]
        label_data=archive.read(label_member,pwd=b'phish360_trt')
        label_text=label_data.decode('utf-8-sig').strip().lower()
        if label_text and LABELS.get(label_text)!=row['label']:raise ValueError('Nonempty raw label and parquet label disagree')
        (target/'label.original.txt').write_bytes(label_data)
        members[row['sample_id']]={'screenshot_member':member,'screenshot_sha256':sha(data),'image_dimensions':dimensions,
                                 'original_label_member':label_member,'original_label_sha256':sha(label_data),
                                 'raw_label_status':'matched' if label_text else 'empty_in_archive; official parquet Class retained',
                                 'raw_label_text':label_text}
        url_member=next((n for n in names if n.lower()==(prefix+'/URL/url.txt').lower()),None)
        if url_member:
            original_url=archive.read(url_member,pwd=b'phish360_trt')
            (target/'url.archive.original.txt').write_bytes(original_url)
            matches=original_url.decode('utf-8-sig').strip()==row['url_raw'].strip()
            members[row['sample_id']].update(archive_url_sha256=sha(original_url),archive_url_matches_parquet=matches)
            if not matches:raise ValueError('Screenshot archive URL differs from parquet URL')
        print('selected',row['sample_id'],'image verified',flush=True)
    # Scan parquet rows, materializing full HTML for selected rows only.
    by_source={(r['source_file'],r['source_row']):r for r in selected}
    missing={'full_html':0,'BeautifulSoup_text':0}
    for source in sources:
        file=pq.ParquetFile(raw/source['name']);start=0
        for batch in file.iter_batches(batch_size=64,columns=['full_html','BeautifulSoup_text']):
            for offset,r in enumerate(batch.to_pylist()):
                for field in missing:
                    if not r[field]:missing[field]+=1
                row=by_source.get((source['name'],start+offset))
                if row is None:continue
                target=output/'samples'/row['sample_id'];html=r['full_html'] or '';bs=r['BeautifulSoup_text'] or ''
                (target/'html.original.txt').write_text(html,encoding='utf8')
                (target/'beautifulsoup.original.txt').write_text(bs,encoding='utf8')
                (target/'url.original.txt').write_text(row['url_raw'],encoding='utf8')
                clean=clean_html(html,row['url_features']['url'])
                packet={'url':row['url_features'],'html':clean,'provided_text_excerpt':bs[:2500]}
                dump(target/'clean.json',packet)
                members[row['sample_id']].update(html_sha256=sha(html.encode()),beautifulsoup_sha256=sha(bs.encode()),
                    clean_sha256=sha((target/'clean.json').read_bytes()),url_sha256=sha(row['url_raw'].encode()))
            start+=batch.num_rows
    audit={'dataset':'Phish360','rows':len(rows),'label_counts':label_counts,'split_counts':split_counts,
           'exact_stripped_url_duplicates':duplicate_urls,'missing_text_counts':missing,'parquet_sources':sources,
           'archive':remote.metadata,'archive_member_count':len(names),'range_hashes':remote.requests,
           'selection_sha256':sha((output/'selection.json').read_bytes()),'selected_count':len(selected),
           'selected_labels':{label:sum(r['label']==label for r in selected) for label in LABELS.values()},
           'members':members,'label_mapping':LABELS,'ground_truth_in_prompt':False,
           'license':{'code':'MIT (repository LICENSE)','data':'Free for academic purposes; cite CrossPhire; no blanket MIT data license claimed',
                      'raw_redistribution':'not performed','source_form':'https://docs.google.com/forms/d/e/1FAIpQLSciuCcXbXalfOB5X4DAEm6GUAMKVriImayq0Xjg5tLBbzZB4w/viewform',
                      'archive_link_origin':'Official download form public confirmation schema; no form submission or personal data transmitted'}}
    dump(output/'manifest.json',audit)
    print('PREPARED',len(selected),'samples; model calls 0',flush=True)
    return audit
