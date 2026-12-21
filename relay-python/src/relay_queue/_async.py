import asyncio
from functools import partial
from typing import Any

from relay_queue._sync import Relay


class _AsyncResourceProxy:
    """Awaitable facade over a synchronous resource client.

    Network I/O runs in a worker thread through ``asyncio.to_thread`` so the
    event loop is never blocked. A native httpx.AsyncClient transport can
    replace this without changing the public resource API.
    """

    def __init__(self, target: Any) -> None:
        self._target = target

    def __getattr__(self, name: str) -> Any:
        attribute = getattr(self._target, name)
        if not callable(attribute):
            return attribute

        async def call(*args: Any, **kwargs: Any) -> Any:
            return await asyncio.to_thread(partial(attribute, *args, **kwargs))

        return call


class AsyncRelay:
    def __init__(self, api_key: str | None = None, **options: Any) -> None:
        self._relay = Relay(api_key, **options)
        self.jobs = _AsyncResourceProxy(self._relay.jobs)
        self.queues = _AsyncResourceProxy(self._relay.queues)
        self.workers = _AsyncResourceProxy(self._relay.workers)
        self.schedules = _AsyncResourceProxy(self._relay.schedules)
        self.workflows = _AsyncResourceProxy(self._relay.workflows)
        self.workflow_executions = _AsyncResourceProxy(self._relay.workflow_executions)
        self.attempts = _AsyncResourceProxy(self._relay.attempts)
        self.dead_letters = _AsyncResourceProxy(self._relay.dead_letters)
        self.webhooks = _AsyncResourceProxy(self._relay.webhooks)
        self.api_keys = _AsyncResourceProxy(self._relay.api_keys)

    async def close(self) -> None:
        self._relay.close()

    async def __aenter__(self) -> "AsyncRelay":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()
