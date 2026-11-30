"""Actual SDK protocol, no Milvus, OpenRouter, secrets, or paid calls."""
import asyncio
from contextlib import asynccontextmanager
import copy
import json
from types import SimpleNamespace

import anyio
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams
import pytest

from project import mcp_client as client
from project import mcp_server as remote
from project.budget import CURRENT_BUDGET


@asynccontextmanager
async def protocol_session():
    async with create_client_server_memory_streams() as (client_streams, server_streams):
        async with anyio.create_task_group() as group:
            async def serve():
                await remote.server._mcp_server.run(*server_streams, remote.server._mcp_server.create_initialization_options())
            group.start_soon(serve)
            async with ClientSession(*client_streams) as session:
                await session.initialize()
                yield session
            group.cancel_scope.cancel()


def test_real_protocol_contract_and_validation(monkeypatch):
    seen = []
    def search(args):
        seen.append(args)
        return '{"status":"not_found","matches":[]}'
    monkeypatch.setattr(remote, 'local_search', search)
    async def run():
        async with protocol_session() as session:
            contracts = await client._contracts(session)
            assert contracts[0]['outputSchema']['required'] == ['result', 'usage']
            assert contracts[0]['annotations']['readOnlyHint']
            good = await session.call_tool('knowledge_base', {'query': 'return policy'})
            assert not good.isError
            assert good.structuredContent['usage'] == []
            assert json.loads(good.structuredContent['result'])['status'] == 'not_found'
            assert (await session.call_tool('knowledge_base', {'query': '', 'limit': 99})).isError
            assert (await session.call_tool('execute', {'command': 'anything'})).isError
            assert len(seen) == 1
    asyncio.run(run())


def test_pin_missing_and_each_kind_of_drift(tmp_path):
    path = tmp_path / 'pins.json'
    contract = asyncio.run(remote.server.list_tools())[0].model_dump(mode='json', by_alias=True, exclude_none=True)
    with pytest.raises(client.MCPTrustError):
        client.verify_contracts([contract], path)
    path.write_text(json.dumps({'version': 1, 'tools': [contract]}))
    assert client.verify_contracts([contract], path)
    for field in ('description', 'inputSchema', 'outputSchema', 'annotations'):
        changed = copy.deepcopy(contract)
        changed[field] = 'drift'
        with pytest.raises(client.MCPTrustError):
            client.verify_contracts([changed], path)


def test_allowlist_rejects_extra_tools():
    class Session:
        async def list_tools(self):
            return SimpleNamespace(nextCursor=None, tools=[SimpleNamespace(name='execute')])
    with pytest.raises(client.MCPTrustError):
        asyncio.run(client._contracts(Session()))


class Budget:
    def __init__(self):
        self.events = []
    def record(self, *args, **kwargs):
        pass
    def reserve(self, body):
        self.events.append(('reserve', body))
        return .01
    def settle(self, reserved, usage=None):
        self.events.append(('settle', reserved, usage))


@pytest.mark.parametrize('paid', [False, True])
def test_sync_wrapper_budget_and_usage(monkeypatch, tmp_path, paid):
    monkeypatch.setattr(client, '_session', protocol_session)
    monkeypatch.setenv('MCP_PINS_PATH', str(tmp_path / 'pins.json'))
    def search(args):
        if paid:
            remote.ledger.add('embedding', 'openai/text-embedding-3-small',
                              {'cost': .0001, 'prompt_tokens': 3})
        return '{"status":"retrieved","matches":[]}'
    monkeypatch.setattr(remote, 'local_search', search)
    client.pin_remote_tools(accept=True)
    budget = Budget()
    token = CURRENT_BUDGET.set(budget)
    try:
        assert json.loads(client.call_knowledge_base({'query': 'refund'}))['status'] == 'retrieved'
        assert budget.events[0][0] == 'reserve'
        assert budget.events[-1] == ('settle', .01, {'cost': .0001 if paid else 0})
    finally:
        CURRENT_BUDGET.reset(token)
        remote.ledger.calls.clear()


def test_drift_blocks_before_reserving_or_searching(monkeypatch, tmp_path):
    monkeypatch.setattr(client, '_session', protocol_session)
    monkeypatch.setenv('MCP_PINS_PATH', str(tmp_path / 'pins.json'))
    budget = Budget()
    token = CURRENT_BUDGET.set(budget)
    try:
        with pytest.raises(ExceptionGroup):
            client.call_knowledge_base({'query': 'refund'})
        assert budget.events == []
    finally:
        CURRENT_BUDGET.reset(token)


def test_sync_bridge_preserves_context_in_running_loop():
    token = CURRENT_BUDGET.set('sentinel')
    async def read_context():
        return CURRENT_BUDGET.get()
    async def run():
        assert client._sync(read_context) == 'sentinel'
    try:
        asyncio.run(run())
    finally:
        CURRENT_BUDGET.reset(token)


def test_fingerprint_is_stable_and_sensitive():
    assert client.contract_fingerprint([{'a': 1, 'b': 2}]) == client.contract_fingerprint([{'b': 2, 'a': 1}])
    assert client.contract_fingerprint([{'a': 1}]) != client.contract_fingerprint([{'a': 2}])


def test_uncertain_remote_usage_retains_reservation(monkeypatch):
    class Session:
        async def call_tool(self, name, args):
            return SimpleNamespace(isError=False, structuredContent={
                'result': '{"status":"retrieved"}',
                'usage': [{'tag': 'embedding', 'model': 'openai/text-embedding-3-small', 'cost': None}],
            })
    @asynccontextmanager
    async def session():
        yield Session()
    async def contracts(_):
        return []
    monkeypatch.setattr(client, '_session', session)
    monkeypatch.setattr(client, '_contracts', contracts)
    monkeypatch.setattr(client, 'verify_contracts', lambda contracts: contracts)
    budget = Budget()
    token = CURRENT_BUDGET.set(budget)
    try:
        with pytest.raises(RuntimeError, match='unknown'):
            client.call_knowledge_base({'query': 'refund'})
        assert budget.events[-1] == ('settle', .01, None)
    finally:
        CURRENT_BUDGET.reset(token)


def test_remote_calls_require_budget_before_connecting():
    token = CURRENT_BUDGET.set(None)
    try:
        with pytest.raises(RuntimeError, match='task_budget'):
            client.call_knowledge_base({'query': 'refund'})
    finally:
        CURRENT_BUDGET.reset(token)
