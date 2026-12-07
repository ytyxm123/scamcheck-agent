"""Built-in registration, administrator policy and per-case grants.

Unit fixtures are not discovery/benchmark results. Cloud acceptance separately
executes real tools/list, official OCR and a no-network security MCP tool.
"""
import asyncio
import json
import tempfile
from io import StringIO
from unittest.mock import AsyncMock, patch
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient
from web.models.mcp import McpServer, McpTool
from web.models.scamcheck import InvestigationCase, Artifact
from web.scamcheck import mcp_registry as registry
from web.scamcheck.mcp_bridge import call, security_connection


class BuiltinMCPRegistryTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        override=override_settings(SCAMCHECK_PRIVATE_ROOT=self.temp.name);override.enable();self.addCleanup(override.disable)
        self.security,self.ocr=registry.bootstrap()
        for name in registry.SECURITY_TOOLS:
            McpTool.objects.create(server=self.security,name=name,input_schema={'type':'object'})
        McpTool.objects.create(server=self.ocr,name='ocr',input_schema={'type':'object'})
        self.staff=User.objects.create_user('registry-admin',is_staff=True)
        self.normal=User.objects.create_user('registry-normal')
        self.case=InvestigationCase.objects.create(owner=self.normal)
        self.client=APIClient();self.client.force_authenticate(self.staff)

    def test_bootstrap_retains_switches_health_and_existing_tool_state(self):
        self.security.enabled=False;self.security.failure_count=3;self.security.save()
        self.security.tools.filter(name='dns_lookup').update(enabled=False)
        registry.bootstrap()
        self.security.refresh_from_db()
        self.assertFalse(self.security.enabled);self.assertEqual(self.security.failure_count,3)
        self.assertFalse(self.security.tools.get(name='dns_lookup').enabled)
        self.assertEqual(McpServer.objects.count(),2);self.assertEqual(McpTool.objects.count(),6)

    def test_register_only_command_does_not_invent_discovered_schemas(self):
        McpTool.objects.all().delete()
        call_command('initialize_scamcheck_mcp',register_only=True,stdout=StringIO())
        self.assertEqual(McpServer.objects.count(),2);self.assertEqual(McpTool.objects.count(),0)

    def test_admin_lists_builtins_and_tools_without_secret_values(self):
        self.security.env['TOKEN']='private-test-value';self.security.save()
        servers=self.client.get('/api/mcp/servers/').json()['servers']
        tools=self.client.get('/api/mcp/tools/').json()['tools']
        self.assertEqual(len(servers),2);self.assertEqual(len(tools),6)
        self.assertTrue(all(s['managed'] for s in servers))
        self.assertNotIn('private-test-value',json.dumps(servers))

    def test_normal_user_cannot_read_or_toggle_registry(self):
        self.client.force_authenticate(self.normal)
        self.assertEqual(self.client.get('/api/mcp/servers/').status_code,403)
        self.assertEqual(self.client.get('/api/mcp/tools/').status_code,403)
        self.assertEqual(self.client.post(f'/api/mcp/servers/{self.security.pk}/toggle/').status_code,403)

    def test_builtin_cannot_be_deleted_renamed_or_have_grants_replaced(self):
        url=f'/api/mcp/servers/{self.security.pk}/'
        self.assertEqual(self.client.delete(url).status_code,400)
        for data in [{'name':'changed'},{'env':{'SCAMCHECK_ALLOWED_DOMAINS':'["other.org"]'}},{'command':'python3'}]:
            self.assertEqual(self.client.patch(url,data,format='json').status_code,400)
        self.assertEqual(self.client.patch(url,{'enabled':False,'failure_threshold':4},format='json').status_code,200)
        self.security.refresh_from_db();self.assertFalse(self.security.enabled)

    def test_reserved_name_cannot_be_created_or_claimed_by_another_server(self):
        r=self.client.post('/api/mcp/servers/',{'name':registry.SECURITY_SERVER,'transport':'stdio','command':'python'},format='json')
        self.assertEqual(r.status_code,400)
        other=McpServer.objects.create(name='custom',transport='stdio',command='python')
        r=self.client.patch(f'/api/mcp/servers/{other.pk}/',{'name':registry.OCR_SERVER},format='json')
        self.assertEqual(r.status_code,400)

    def test_disabled_tool_is_hidden_and_blocked_before_session_creation(self):
        tool=self.security.tools.get(name='domain_similarity_check')
        self.client.post(f'/api/mcp/tools/{tool.pk}/toggle/')
        self.assertNotIn(tool.name,registry.security_tool_names())
        with patch('web.scamcheck.mcp_bridge.session_call',new=AsyncMock()) as dispatch:
            result=call(self.case,['example.org'],tool.name,{'domain':'example.org','claimed_brand':'example'})
        dispatch.assert_not_called();self.assertEqual(result['error'],'admin_disabled')

    def test_server_toggle_blocks_every_security_tool_and_reenable_restores_catalog(self):
        self.client.post(f'/api/mcp/servers/{self.security.pk}/toggle/')
        self.assertEqual(registry.security_tool_names(),set())
        with patch('web.scamcheck.mcp_bridge.session_call',new=AsyncMock()) as dispatch:
            result=call(self.case,['example.org'],'dns_lookup',{'domain':'example.org'})
        dispatch.assert_not_called();self.assertEqual(result['protocol_status'],'blocked_by_policy')
        self.client.post(f'/api/mcp/servers/{self.security.pk}/toggle/')
        self.assertEqual(registry.security_tool_names(),set(registry.SECURITY_TOOLS))

    def test_concurrent_disable_is_not_undone_by_late_success_or_failure(self):
        stale=McpServer.objects.get(pk=self.security.pk)
        McpServer.objects.filter(pk=stale.pk).update(enabled=False)
        registry.runtime_success(stale);registry.runtime_failure(stale,TimeoutError())
        self.security.refresh_from_db();self.assertFalse(self.security.enabled)
        self.assertEqual(self.security.failure_count,1)

    def test_transport_failures_trip_breaker_and_success_resets_it(self):
        for _ in range(3):registry.runtime_failure(self.security,TimeoutError())
        with self.assertRaises(registry.MCPDisabledError):registry.require_enabled(registry.SECURITY_SERVER,'dns_lookup')
        registry.runtime_success(self.security)
        self.assertIsNotNone(registry.require_enabled(registry.SECURITY_SERVER,'dns_lookup'))

    def test_case_grants_override_nothing_from_global_registry(self):
        self.security.env={'SCAMCHECK_ALLOWED_DOMAINS':'["other.org"]','SCAMCHECK_ARTIFACT_FILES':'{"other":"other.png"}'};self.security.save()
        connection=security_connection(self.case,['example.org'])
        self.assertEqual(json.loads(connection['env']['SCAMCHECK_ALLOWED_DOMAINS']),['example.org'])
        self.assertEqual(json.loads(connection['env']['SCAMCHECK_ARTIFACT_FILES']),{})

    def test_ocr_disable_cannot_fall_back_to_native_ocr(self):
        from web.scamcheck.parsing import parse_artifact
        from web.scamcheck.files import controlled_path
        self.ocr.tools.update(enabled=False)
        artifact=Artifact.objects.create(case=self.case,artifact_type='image',original_filename='unit.png',mime_type='image/png',storage_name='unit.png',file_hash='unit')
        controlled_path('unit.png').write_bytes(b'not-opened-by-disabled-parser')
        with patch('web.scamcheck.parsing.subprocess.run') as native,patch('web.scamcheck.mcp_bridge.session_call',new=AsyncMock()) as mcp:
            with self.assertRaises(registry.MCPDisabledError):parse_artifact(artifact)
        native.assert_not_called();mcp.assert_not_called()

    def test_ocr_discovery_uses_its_cold_import_budget(self):
        self.assertEqual(registry.discovery_timeout(self.ocr),180)


class BuiltinGenericLoaderIsolationTests(TransactionTestCase):
    def test_unscoped_generic_loader_does_not_load_case_scoped_builtins(self):
        registry.bootstrap()
        from web.mcp.client import load_runtime_tools
        with patch('web.mcp.client._fetch_one_server',new=AsyncMock()) as load:
            self.assertEqual(asyncio.run(load_runtime_tools()),[])
        load.assert_not_called()
