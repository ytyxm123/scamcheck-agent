"""Independent official-SDK stdio MCP server, with per-case domain/file grants."""
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import ssl
import socket
from datetime import datetime, timezone
from difflib import SequenceMatcher
from mcp.server.fastmcp import FastMCP
from web.scamcheck.network import domain_name, public_addresses, public_json

mcp=FastMCP('ScamCheck Security')


def authorized(domain):
    domain=domain_name(domain)
    allowed={domain_name(d) for d in json.loads(os.getenv('SCAMCHECK_ALLOWED_DOMAINS','[]'))}
    if domain not in allowed:raise ValueError('域名未在当前调查材料中获得授权')
    return domain


def offline_block(domain):
    """Defense in depth if a client directly invokes a network MCP method."""
    if os.getenv('SCAMCHECK_NETWORK_MODE')=='offline':
        return {'domain':domain,'status':'unknown','error_type':'offline_policy'}
    return None


@mcp.tool()
def dns_lookup(domain:str)->dict:
    """Read public DNS A/AAAA/MX/NS/TXT for a case-authorized domain; DNS is not a safety verdict."""
    import dns.resolver
    domain=authorized(domain)
    blocked=offline_block(domain)
    if blocked:return blocked
    public_addresses(domain)
    resolver=dns.resolver.Resolver();resolver.timeout=2;resolver.lifetime=3
    results={}
    for kind in ['A','AAAA','MX','NS','TXT']:
        try:results[kind]={'status':'ok','records':[str(r)[:500] for r in resolver.resolve(domain,kind)][:10]}
        except Exception as exc:results[kind]={'status':'unknown','error':type(exc).__name__,'records':[]}
    return {'domain':domain,'records':results,'interpretation':'DNS记录不证明网站安全','checked_at':datetime.now(timezone.utc).isoformat()}


@mcp.tool()
def tls_certificate_inspect(domain:str)->dict:
    """Inspect the public HTTPS certificate at port 443 only; never log in or submit forms."""
    from cryptography import x509
    domain=authorized(domain)
    blocked=offline_block(domain)
    if blocked:return blocked
    address=public_addresses(domain)[0]
    try:
        with socket.create_connection((address,443),timeout=5) as raw:
            with ssl.create_default_context().wrap_socket(raw,server_hostname=domain) as conn:
                cert=x509.load_der_x509_certificate(conn.getpeercert(binary_form=True))
    except (OSError,ssl.SSLError) as exc:
        return {'domain':domain,'status':'unknown','handshake':'failed','error_type':type(exc).__name__,
                'expired':None,'domain_matches':None,'interpretation':'TLS核验未完成，不能推断安全或恶意。'}
    return {'domain':domain,'issuer':cert.issuer.rfc4514_string(),
            'not_before':cert.not_valid_before_utc.isoformat(),'not_after':cert.not_valid_after_utc.isoformat(),
            'expired':cert.not_valid_after_utc<datetime.now(timezone.utc),'domain_matches':True,
            'handshake':'verified','interpretation':'有效证书只证明本次TLS握手通过，不证明业务真实或安全'}


@mcp.tool()
def rdap_lookup(domain:str)->dict:
    """Query public RDAP, retaining missing/rate-limited information as unknown."""
    domain=authorized(domain)
    blocked=offline_block(domain)
    if blocked:return blocked
    result=public_json('https://rdap.org/domain/'+domain)
    if not result['available']:return {'domain':domain,**result,'status':'unknown'}
    data=result['data']
    registrars=[]
    for entity in data.get('entities',[]):
        if 'registrar' in entity.get('roles',[]):
            registrars.append({'handle':entity.get('handle'),'name':next((x[3] for x in (entity.get('vcardArray') or [None,[]])[1] if x[0]=='fn'),None)})
    return {'domain':domain,'available':True,'status':'observed','registrars':registrars,
            'registered_at':next((e.get('eventDate') for e in data.get('events',[]) if e.get('eventAction')=='registration'),None),
            'expires_at':next((e.get('eventDate') for e in data.get('events',[]) if e.get('eventAction')=='expiration'),None),
            'events':data.get('events',[]),'domain_status':data.get('status',[]),
            'interpretation':'注册时间和注册商是线索，不能单独判定诈骗'}


@mcp.tool()
def domain_similarity_check(domain:str,claimed_brand:str)->dict:
    """Return spelling/punycode cues only. No inference of an official brand domain."""
    domain=authorized(domain)
    brand=''.join(c for c in claimed_brand.lower() if c.isalnum())[:80]
    labels=domain.split('.')
    score=max((SequenceMatcher(None,brand,label).ratio() for label in labels),default=0) if brand else None
    return {'domain':domain,'claimed_brand':claimed_brand[:80],'max_label_similarity':score,
            'punycode':any(p.startswith('xn--') for p in labels),'many_subdomains':len(labels)>3,
            'brand_only_in_subdomain':bool(brand and any(brand in p for p in labels[:-2]) and brand not in labels[-2]),
            'verification_status':'clue_only','malicious':None,
            'interpretation':'相似性不是域名归属或恶意判定；缺少官方域名对照时无法确认冒充'}


@mcp.tool()
def qr_payload_decode(artifact_id:str)->dict:
    """Decode only explicitly granted case images; never open/execute a QR payload."""
    from PIL import Image
    import zxingcpp
    mapping=json.loads(os.getenv('SCAMCHECK_ARTIFACT_FILES','{}'))
    if artifact_id not in mapping:raise ValueError('当前调查没有此文件访问权限')
    root=Path(os.environ['SCAMCHECK_PRIVATE_ROOT']).resolve()
    path=(root/mapping[artifact_id]).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in ['.png','.jpg','.jpeg','.webp']:
        raise ValueError('非法图片路径')
    with Image.open(path) as im:
        if im.width*im.height>25_000_000:raise ValueError('图片尺寸超限')
        codes=zxingcpp.read_barcodes(im)
    return {'artifact_id':artifact_id,'status':'decoded' if codes else 'no_code',
            'payloads':[{'text':x.text[:4000],'format':str(x.format),'content_type':'url' if x.text.startswith(('http://','https://')) else 'text'} for x in codes],
            'opened':False}


if __name__=='__main__':
    mcp.run(transport='stdio')
