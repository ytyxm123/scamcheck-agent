"""Read-only MCP server for the bundled tech interview reference notes."""

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from practice_references import search_references

server = FastMCP('aifriends-interview-references')


class Reference(BaseModel):
    id: str
    title: str
    excerpt: str
    example: str


class SearchResult(BaseModel):
    references: list[Reference]


@server.tool()
def search_interview_notes(query: Annotated[str, Field(min_length=1, max_length=300)]) -> SearchResult:
    """Search the bundled interview notes and return excerpts with source IDs."""
    return SearchResult(references=[Reference(**note) for note in search_references(query)])


if __name__ == '__main__':
    server.run(transport='stdio')
