"""Management records for built-in MCP servers; grants remain per case.

Built-ins have fixed launch configurations. They must never be loaded by the
generic, unscoped MCP loader. Existing unregistered installations retain their
previous behaviour until explicitly bootstrapped by the deployment command.
"""
import os
from pathlib import Path
import sys
from django.conf import settings
from django.db.models import F
from django.utils.timezone import now
from web.models.mcp import McpServer

SECURITY_SERVER = 'ScamCheck Security'
OCR_SERVER = 'PaddleOCR local'
BUILTIN_NAMES = (SECURITY_SERVER, OCR_SERVER)
SECURITY_TOOLS = frozenset({'dns_lookup', 'tls_certificate_inspect', 'rdap_lookup',
                           'domain_similarity_check', 'qr_payload_decode'})


class MCPDisabledError(RuntimeError):
    """An explicit administrator policy blocks this invocation."""


def definitions():
    base = settings.BASE_DIR.parent
    parser = base / ('.venv-parsing/Scripts/python.exe' if os.name == 'nt' else '.venv-parsing/bin/python')
    from .files import private_root
    return {
        SECURITY_SERVER: {
            'transport': 'stdio', 'command': sys.executable,
            'args': [str(base / 'backend/mcp_servers/scamcheck_security/server.py')],
            # Discovery gets no domain or file grants. Real calls add only the
            # current case's grants in mcp_bridge.security_connection.
            'env': {'PYTHONPATH': str(settings.BASE_DIR), 'SCAMCHECK_ALLOWED_DOMAINS': '[]',
                    'SCAMCHECK_ARTIFACT_FILES': '{}', 'SCAMCHECK_PRIVATE_ROOT': str(private_root()),
                    'SCAMCHECK_NETWORK_MODE': os.getenv('SCAMCHECK_NETWORK_MODE', 'live')},
        },
        OCR_SERVER: {
            'transport': 'stdio', 'command': str(parser),
            'args': [str(base / 'backend/document_processing/ocr_mcp_entry.py'),
                     '--model', 'PP-OCRv5', '--device', 'cpu',
                     '--pipeline_config', str(base / 'deploy/ocr-mobile.yaml')],
            'env': {'PADDLEOCR_MCP_PPOCR_SOURCE': 'local', 'PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK': 'True',
                    'FLAGS_use_mkldnn': '0', 'OMP_NUM_THREADS': '2'},
        },
    }


def bootstrap():
    """Create/repair platform paths without resetting enable switches or health."""
    servers = []
    for name, config in definitions().items():
        server, created = McpServer.objects.get_or_create(name=name, defaults=config)
        if not created:
            changed = [key for key, value in config.items() if getattr(server, key) != value]
            for key in changed:
                setattr(server, key, config[key])
            if changed:
                server.save(update_fields=changed + ['updated_at'])
        servers.append(server)
    return servers


def managed(server):
    return server.name in BUILTIN_NAMES


def discovery_timeout(server):
    return 180 if server.name == OCR_SERVER else None


def security_tool_names():
    server = McpServer.objects.filter(name=SECURITY_SERVER).first()
    if server is None:
        return set(SECURITY_TOOLS)
    if not server.enabled or server.circuit_open:
        return set()
    return set(server.tools.filter(enabled=True).values_list('name', flat=True)) & SECURITY_TOOLS


def require_enabled(server_name, tool=None):
    server = McpServer.objects.filter(name=server_name).first()
    if server is None:
        return None  # Compatibility before bootstrap; managed rows cannot be deleted via API.
    if not server.enabled or server.circuit_open:
        raise MCPDisabledError('MCP 服务已停用或熔断')
    if tool and not server.tools.filter(name=tool, enabled=True).exists():
        raise MCPDisabledError('MCP 工具未启用或尚未同步')
    return server


def runtime_success(server):
    if server is not None:
        # Do not save a stale full model and accidentally undo a concurrent
        # administrator toggle while a subprocess was executing.
        McpServer.objects.filter(pk=server.pk).update(
            status='healthy', failure_count=0, last_connected_at=now(), last_error='')


def runtime_failure(server, error):
    if server is not None:
        McpServer.objects.filter(pk=server.pk).update(
            status='unhealthy', failure_count=F('failure_count') + 1,
            last_error=type(error).__name__)
