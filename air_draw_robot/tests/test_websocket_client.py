"""
tests/test_websocket_client.py
================================
Tests for ESP32WebSocketClient — validates message queueing,
valid/invalid shape filtering, and connection state.

Uses asyncio + mock websocket so no real network needed.
"""

import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from src.communication.websocket_client import ESP32WebSocketClient, VALID_SHAPES
from config.settings import Settings


@pytest.fixture
def cfg():
    return Settings()


@pytest.fixture
def client(cfg):
    return ESP32WebSocketClient(cfg)


class TestQueueBehavior:
    def test_send_valid_shapes(self, client):
        async def run():
            for shape in VALID_SHAPES:
                await client.send(shape)
            return client._queue.qsize()
        count = asyncio.get_event_loop().run_until_complete(run())
        assert count == len(VALID_SHAPES)

    def test_send_invalid_shape_ignored(self, client):
        async def run():
            await client.send("hexagon")
            await client.send("star")
            return client._queue.qsize()
        count = asyncio.get_event_loop().run_until_complete(run())
        assert count == 0

    def test_send_empty_string_ignored(self, client):
        async def run():
            await client.send("")
            return client._queue.qsize()
        count = asyncio.get_event_loop().run_until_complete(run())
        assert count == 0


class TestValidShapes:
    def test_valid_shapes_set(self):
        assert VALID_SHAPES == {"square", "circle", "triangle", "moon"}

    def test_no_extra_formatting(self):
        # Ensure shape strings have no whitespace or formatting
        for s in VALID_SHAPES:
            assert s == s.strip()
            assert s == s.lower()


class TestConnectionState:
    def test_initial_not_connected(self, client):
        assert client.connected is False

    def test_url_format(self, cfg):
        client = ESP32WebSocketClient(cfg)
        assert client.url == "ws://192.168.4.1:81"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
