"""Strict public-host validation and DNS-pinned TLS/HTTP (no proxy rebinding)."""
import ipaddress
import socket
import ssl
import http.client
from urllib.parse import urlsplit, urljoin


def domain_name(value):
    value=value.strip().rstrip('.')
    if '://' in value:
        parsed=urlsplit(value)
        if parsed.scheme not in ('http','https') or parsed.username or parsed.password or parsed.port not in (None,80,443):
            raise ValueError('只允许HTTP/HTTPS公开网址')
        value=parsed.hostname or ''
    if not value or any(c in value for c in '/\\@:#? \t\n'):
        raise ValueError('无效域名')
    value=value.encode('idna').decode('ascii').lower()
    if len(value)>253 or value=='localhost' or value.endswith(('.localhost','.local','.internal')):
        raise ValueError('不允许本地或内部域名')
    try:
        address=ipaddress.ip_address(value)
        if not address.is_global:raise ValueError('不允许非公网地址')
    except ValueError as exc:
        if '不允许' in str(exc):raise
    if not all(part and len(part)<=63 and all(c.isalnum() or c=='-' for c in part) for part in value.split('.')):
        raise ValueError('无效域名')
    return value


def public_addresses(host):
    host=domain_name(host)
    values=sorted({r[4][0] for r in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
    if not values or any(not ipaddress.ip_address(v).is_global for v in values):
        raise ValueError('目标含非公网地址，已拒绝')
    return values


class PinnedHTTPS(http.client.HTTPSConnection):
    def connect(self):
        address=public_addresses(self.host)[0]
        raw=socket.create_connection((address,self.port or 443),timeout=self.timeout)
        self.sock=self._context.wrap_socket(raw,server_hostname=self.host)


def public_json(url, max_bytes=512*1024, redirects=2):
    """HTTPS public RDAP only. Validate every redirect and pin each connection."""
    import json
    for _ in range(redirects+1):
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.username or parsed.password or parsed.port not in (None,443):
            raise ValueError('只允许标准HTTPS公开服务')
        domain_name(parsed.hostname or '')
        conn=PinnedHTTPS(parsed.hostname,timeout=6)
        try:
            conn.request('GET',parsed.path+('?' + parsed.query if parsed.query else ''),headers={'User-Agent':'ScamCheck/0.1 RDAP lookup','Accept':'application/rdap+json'})
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):
                url=urljoin(url,response.getheader('Location',''))
                continue
            if response.status!=200: return {'available':False,'http_status':response.status}
            body=response.read(max_bytes+1)
            if len(body)>max_bytes:raise ValueError('响应超过大小限制')
            return {'available':True,'data':json.loads(body)}
        finally:conn.close()
    raise ValueError('重定向次数超过限制')
