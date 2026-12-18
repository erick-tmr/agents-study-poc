import asyncio
from collections.abc import Coroutine

from asgiref.sync import sync_to_async
from django.db import connections


async def _closing_connections[T](coroutine: Coroutine[object, object, T]) -> T:
    try:
        return await coroutine
    finally:
        await sync_to_async(connections.close_all)()


def run_closing_connections[T](coroutine: Coroutine[object, object, T]) -> T:
    return asyncio.run(_closing_connections(coroutine))
