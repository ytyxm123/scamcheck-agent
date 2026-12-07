"""FAULT INJECTION ONLY: actual stdio MCP, synthetic responses, no external DNS/TLS/RDAP."""
import os
from pathlib import Path
from mcp.server.fastmcp import FastMCP
mcp=FastMCP('phase7-fault-injection')

def result(domain):
    mode=os.environ['PHASE7_FAULT']
    if mode=='disconnect':os._exit(37)
    if mode=='recover':
        marker=Path(os.environ['PHASE7_MARKER'])
        if not marker.exists():marker.write_text('first connection terminated');os._exit(38)
        return {'domain':domain,'records':{},'synthetic_fault_recovery':True}
    if mode=='malformed':return ['invalid structured result']
    if mode=='rdap_429':return {'domain':domain,'status':'unknown','http_status':429,'available':False}
    return {'domain':domain,'status':'unknown','error_type':{'dns_timeout':'LifetimeTimeout','dns_failure':'NXDOMAIN','tls_fail':'SSLError'}[mode]}

@mcp.tool()
def dns_lookup(domain:str):return result(domain)
@mcp.tool()
def tls_certificate_inspect(domain:str):return result(domain)
@mcp.tool()
def rdap_lookup(domain:str):return result(domain)
if __name__=='__main__':mcp.run(transport='stdio')
