"""Register real built-ins and discover schemas using MCP tools/list, no LLM."""
import asyncio
from django.core.management.base import BaseCommand
from web.mcp.client import sync_server_tools
from web.scamcheck.mcp_registry import bootstrap


class Command(BaseCommand):
    help = 'Register ScamCheck Security and PaddleOCR; discover their real MCP schemas.'

    def add_arguments(self, parser):
        parser.add_argument('--register-only', action='store_true')

    def handle(self, *args, **options):
        for server in bootstrap():
            if options['register_only']:
                self.stdout.write(f'{server.name}: registered (schemas not synchronized)')
            else:
                summary = asyncio.run(sync_server_tools(server))
                self.stdout.write(f'{server.name}: {summary["total"]} real MCP tools synchronized')
