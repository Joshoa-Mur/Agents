"""Explicit MCP trust pinning and synchronous agent integration.

Reviewed initial contracts ship in mcp_pins.json. Explicitly approve later changes
with python -m project.mcp_client pin --accept. Runtime never creates/updates pins.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from contextvars import copy_context
import hashlib
import json
import math
import os
from pathlib import Path

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ALLOWLIST = frozenset({'knowledge_base'})
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PINS = ROOT / 'mcp_pins.json'


class MCPTrustError(RuntimeError):
    """An unapproved remote contract must not be executed."""


def _sync(coro_factory):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro_factory())
    context = copy_context()
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(context.run, lambda: asyncio.run(coro_factory())).result()


@asynccontextmanager
async def _session():
    from datetime import timedelta
    async with streamable_http_client(os.getenv('MCP_URL', 'http://127.0.0.1:8001/mcp')) as (read, write, _):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=120)) as session:
            await session.initialize()
            yield session


async def _contracts(session):
    result = await session.list_tools()
    if result.nextCursor or len(result.tools) != 1 or {t.name for t in result.tools} != ALLOWLIST:
        raise MCPTrustError('Remote tool set differs from the knowledge_base allowlist.')
    return [tool.model_dump(mode='json', by_alias=True, exclude_none=True) for tool in result.tools]


def _pin_path(path=None):
    return Path(path or os.getenv('MCP_PINS_PATH', str(DEFAULT_PINS)))


def contract_fingerprint(contracts):
    """Audit fingerprint; runtime still compares the full contract."""
    canonical = json.dumps(contracts, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def verify_contracts(contracts, path=None):
    try:
        pins = json.loads(_pin_path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise MCPTrustError('Missing/invalid MCP pins. Explicitly run the pin command first.') from error
    if pins != {'version': 1, 'tools': contracts} or not contracts:
        raise MCPTrustError('MCP contract drift or unapproved pins. Review and explicitly re-pin.')
    return contracts


def pin_remote_tools(*, accept=False, path=None):
    async def run():
        async with _session() as session:
            return await _contracts(session)
    contracts = _sync(run)
    if accept:
        # Only this explicit management operation writes trust state.
        target = _pin_path(path)
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps({'version': 1, 'tools': contracts}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(target)
    return contracts


def get_remote_tool_schemas():
    """Verified full MCP contracts, including outputSchema and annotations."""
    async def run():
        async with _session() as session:
            return verify_contracts(await _contracts(session))
    return _sync(run)


def get_agent_tool_schemas():
    return [{'type': 'function', 'function': {'name': t['name'],
            'description': t['description'], 'parameters': t['inputSchema']}}
            for t in get_remote_tool_schemas()]


def schema_token_tax(schemas=None, model='gpt-4o-mini'):
    """Exact tokenizer count for serialized schemas; framing overhead is excluded."""
    import tiktoken
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        encoding = tiktoken.get_encoding('cl100k_base')
    payload = json.dumps(schemas if schemas is not None else get_agent_tool_schemas(), ensure_ascii=False, separators=(',', ':'))
    return len(encoding.encode(payload))


def call_knowledge_base(args) -> str:
    from project.budget import CURRENT_BUDGET
    from project.embeddings import EMBED_MODEL
    from project.skills.knowledge_base import KnowledgeBaseArgs
    from project.usage import ledger
    arguments = KnowledgeBaseArgs.model_validate(args.model_dump() if hasattr(args, 'model_dump') else args).model_dump()
    budget = CURRENT_BUDGET.get()
    if budget is None:
        raise RuntimeError('Remote knowledge search requires an active task_budget.')

    async def run():
        async with _session() as session:
            verify_contracts(await _contracts(session))
            reserved = budget.reserve({'model': EMBED_MODEL, 'input': [arguments['query']]})
            settled = False
            try:
                result = await session.call_tool('knowledge_base', arguments)
                if result.isError or not result.structuredContent:
                    raise RuntimeError('Remote knowledge search failed or omitted usage.')
                from project.mcp_server import KnowledgeResult
                payload = KnowledgeResult.model_validate(result.structuredContent)
                costs = []
                for row in payload.usage:
                    if row.get('tag') != 'embedding' or row.get('model') != EMBED_MODEL:
                        raise RuntimeError('Unexpected remote usage model.')
                    cost = row.get('cost')
                    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost < 0:
                        raise RuntimeError('Remote embedding cost is unknown; reservation retained.')
                    costs.append(cost)
                    ledger.add('embedding', EMBED_MODEL, {'cost': cost, 'prompt_tokens': row.get('prompt', 0),
                               'completion_tokens': row.get('completion', 0), 'prompt_tokens_details': {
                                   'cached_tokens': row.get('cached_tokens', 0),
                                   'cache_write_tokens': row.get('cache_write_tokens', 0)}}, row.get('seconds', 0))
                # Error replies may follow an API timeout with no usage. Retain reservation.
                status = json.loads(payload.result).get('status')
                if status == 'error' and not costs:
                    raise RuntimeError('Remote search error with uncertain embedding usage.')
                budget.settle(reserved, {'cost': sum(costs)})
                settled = True
                return payload.result
            finally:
                if not settled:
                    budget.settle(reserved)
    return _sync(run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['pin', 'schemas', 'tax'])
    parser.add_argument('--accept', action='store_true', help='Explicitly trust and persist the discovered full contract.')
    args = parser.parse_args()
    result = pin_remote_tools(accept=args.accept) if args.command == 'pin' else (
        schema_token_tax() if args.command == 'tax' else get_remote_tool_schemas())
    if args.command in ('pin', 'schemas'):
        import sys
        print('MCP contract SHA256: ' + contract_fingerprint(result), file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
