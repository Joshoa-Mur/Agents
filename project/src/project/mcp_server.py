"""Read-only rule retrieval over MCP. No database or execution tools are registered."""
import argparse
import json
from threading import Lock
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from project.skills.knowledge_base import KnowledgeBaseArgs, knowledge_base as local_search
from project.usage import ledger


class KnowledgeResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    result: str = Field(description='Original knowledge_base JSON text, including retrieval status and sources.')
    usage: list[dict] = Field(description='Embedding usage incurred by this request; empty on a cache hit.')


server = FastMCP(
    'olist-knowledge', host='0.0.0.0', port=8001, stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=['localhost:*', '127.0.0.1:*', 'mcp:*', 'mcp'],
        allowed_origins=['http://localhost:*', 'http://127.0.0.1:*', 'http://mcp:*'],
    ),
)
_search_lock = Lock()


@server.tool(
    description='Search public shop rules by semantic similarity. Returns candidate passages and sources, '
                'not a decision. Use only for policy questions, never customer data. '
                'No matches and infrastructure errors are distinct. No database access or mutations.',
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
)
def knowledge_base(
    query: Annotated[str, KnowledgeBaseArgs.model_fields['query']],
    section: Annotated[str | None, KnowledgeBaseArgs.model_fields['section']] = None,
    version: Annotated[str, KnowledgeBaseArgs.model_fields['version']] = 'v0',
    limit: Annotated[int, KnowledgeBaseArgs.model_fields['limit']] = 3,
) -> KnowledgeResult:
    args = KnowledgeBaseArgs(query=query, section=section, version=version, limit=limit)
    # Keep each request's usage isolated; the embeddings module records to one ledger.
    with _search_lock:
        ledger.calls.clear()
        try:
            result = local_search(args)
            return KnowledgeResult(result=result, usage=list(ledger.calls))
        finally:
            ledger.calls.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transport', choices=['stdio', 'streamable-http'], default='streamable-http')
    args = parser.parse_args()
    server.run(transport=args.transport)


if __name__ == '__main__':
    main()
