"""LangGraph review Agent with read-only attempt and MCP reference tools."""

import asyncio
import json
import re
import sys
from pathlib import Path

from langchain_core.tools import tool
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field

from web.mcp.practice_references import search_references
from web.models.observability import Span
from web.observability.callbacks import TraceCallbackHandler
from web.views.friend.message.chat.graph import ChatGraph

REFERENCE_TOOL = 'search_interview_notes'
REFERENCE_SERVER = Path(__file__).resolve().parents[2] / 'mcp' / 'practice_reference_server.py'
SOURCE_MARK = re.compile(r'\[([A-Z][A-Z0-9-]*-\d{2})\]')


class ReferenceQuery(BaseModel):
    query: str = Field(min_length=1, max_length=300)


async def retrieve_via_mcp(query):
    server = StdioServerParameters(command=sys.executable, args=['-u', str(REFERENCE_SERVER)])
    async with asyncio.timeout(8):
        async with stdio_client(server) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                advertised = await session.list_tools()
                if not any(item.name == REFERENCE_TOOL for item in advertised.tools):
                    raise ValueError('Reference tool missing from MCP server')
                result = await session.call_tool(REFERENCE_TOOL, {'query': query})
    data = result.structuredContent
    if result.isError or not isinstance(data, dict) or not isinstance(data.get('references'), list):
        raise ValueError('Invalid MCP reference result')
    return data['references']


async def run_review_agent(messages, feedback, recorder):
    sources = {}

    @tool
    def get_review_feedback() -> str:
        """读取当前错题的原回答、评分点和漏答点。用于解释哪里没答好或为什么扣分。"""
        return json.dumps(feedback, ensure_ascii=False)

    @tool(args_schema=ReferenceQuery)
    async def search_interview_notes(query: str) -> str:
        """检索技术面试资料。用于解释原理、找依据或举例，搜索词应包含当前题的关键术语。"""
        transport = 'mcp'
        try:
            with recorder.span(Span.SpanType.MCP, 'reference_library.tools/call', {'query': query}) as span:
                references = await retrieve_via_mcp(query)
                recorder.end_span(span, output=json.dumps({
                    'source_ids': [reference['id'] for reference in references],
                }, ensure_ascii=False))
        except Exception as exc:
            transport = 'local'
            with recorder.span(Span.SpanType.RETRIEVAL, 'reference_library.local_fallback', {
                'reason': type(exc).__name__, 'query': query,
            }) as span:
                references = search_references(query)
                recorder.end_span(span, output=json.dumps({
                    'source_ids': [reference['id'] for reference in references],
                }, ensure_ascii=False))
        for reference in references:
            sources[reference['id']] = {**reference, 'transport': transport}
        return json.dumps({'references': references}, ensure_ascii=False)

    app = ChatGraph.create_app(extra_tools=[get_review_feedback, search_interview_notes], review=True)
    async with asyncio.timeout(48):
        state = await app.ainvoke(
            {'messages': messages}, config={'callbacks': [TraceCallbackHandler(recorder)]},
        )
    reply = state['messages'][-1].content
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError('Empty review Agent reply')

    reply = SOURCE_MARK.sub(lambda match: match[0] if match[1] in sources else '', reply)
    if not reply.strip():
        raise ValueError('Review Agent reply has no grounded text')
    return reply, list(sources.values())
