"""
src/communication/websocket_client.py
======================================
Thread-safe async WebSocket client for the ESP32 robot arm.

Busy-safe design
----------------
  - robot_busy flag blocks a second trajectory before the first finishes.
  - A background receive loop listens for "done" from the ESP32 to clear
    the flag (rather than relying on a timer guess).
  - Safety timeout (BUSY_TIMEOUT seconds) resets the flag if ESP32 goes
    silent — prevents a permanent lock after a crash or dropped connection.
  - Duplicate shape filter: consecutive sends of the same shape are skipped
    so a repeated fist/SPACE gesture never double-queues.

Public API
----------
  send_trajectory(waypoints, shape="") → bool
      Returns True if queued, False if skipped (busy / duplicate).
  send_command(cmd)
      Plain-text command, e.g. "home".  Always queued (not busy-gated).
  robot_busy  → bool property
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from typing import List, Optional, Tuple

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

log = logging.getLogger(__name__)

Waypoint     = Tuple[float, float, int]
BUSY_TIMEOUT = 60.0   # seconds: 83 waypoints × 360ms ≈ 30s, so 60s gives safe margin


class RobotWebSocketClient:

    def __init__(self, url: str, reconnect_delay: float = 1.0, max_delay: float = 30.0):
        self.url          = url
        self._max_backoff = max_delay
        self._init_delay  = reconnect_delay

        self._thread:  Optional[threading.Thread]          = None
        self._loop:    Optional[asyncio.AbstractEventLoop] = None
        self._queue:   Optional[asyncio.Queue]             = None
        self._ready    = threading.Event()

        self._connected:       bool  = False
        self._robot_busy:      bool  = False
        self._busy_since:      Optional[float] = None
        self._last_sent_shape: str   = ""

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def stop(self) -> None:
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._loop.stop)

    # ── Public API ─────────────────────────────────────────────────────────────

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def robot_busy(self) -> bool:
        return self._robot_busy

    def send_command(self, cmd: str) -> None:
        """Queue a plain-text command (e.g. 'home'). Not busy-gated."""
        self._enqueue(cmd)

    def send_shape(self, shape: str, **dims) -> bool:
        """
        Queue a shape command with dimensions.

        Examples:
            send_shape("square", size=1.5)
            send_shape("circle", r=0.5, cx=2.5, cy=0.75)
            send_shape("triangle", size=2.0)
            send_shape("moon", r=1.5)

        Returns True if queued, False if robot is busy or duplicate.
        """
        if self._robot_busy:
            log.info("SKIP: robot busy")
            return False

        if shape and shape == self._last_sent_shape:
            log.info("SKIP: duplicate shape '%s'", shape)
            return False

        msg = json.dumps({"shape": shape, **dims})

        self._robot_busy      = True
        self._busy_since      = time.monotonic()
        self._last_sent_shape = shape
        self._enqueue(msg)

        log.info("SENT: %s  dims=%s", shape, dims)
        return True

    def send_trajectory(self, waypoints: List[Waypoint], shape: str = "") -> bool:
        """
        Queue a JSON trajectory.

        Returns True  → trajectory queued, robot_busy set.
        Returns False → skipped because robot is busy or shape is a duplicate.
        """
        if self._robot_busy:
            log.info("SKIP: robot busy")
            return False

        if shape and shape == self._last_sent_shape:
            log.info("SKIP: duplicate shape '%s'", shape)
            return False

        msg = json.dumps({
            "cmd":  "draw",
            "wpts": [[round(s, 2), round(e, 2), p] for s, e, p in waypoints],
        })

        self._robot_busy      = True
        self._busy_since      = time.monotonic()
        self._last_sent_shape = shape
        self._enqueue(msg)

        log.info("SENT: %s  (%d waypoints)", shape or "trajectory", len(waypoints))
        return True

    # ── Internal ──────────────────────────────────────────────────────────────

    def _enqueue(self, msg: str) -> None:
        if self._loop and self._queue and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._queue.put_nowait, msg)

    def _run_loop(self) -> None:
        self._loop  = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._queue = asyncio.Queue()
        self._ready.set()
        self._loop.run_until_complete(self._connect_loop())

    async def _connect_loop(self) -> None:
        delay = self._init_delay
        while True:
            try:
                log.info("Connecting to ESP32 at %s …", self.url)
                async with websockets.connect(
                    self.url,
                    ping_interval=10,
                    ping_timeout=5,
                    close_timeout=3,
                ) as ws:
                    self._connected = True
                    delay = self._init_delay
                    log.info("Connected to ESP32")
                    await self._session(ws)

            except (OSError, WebSocketException, ConnectionClosed) as exc:
                self._connected = False
                log.warning("ESP32 disconnected (%s) — retry in %.1fs", exc, delay)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._connected = False
                log.error("WebSocket error: %s", exc)

            await asyncio.sleep(delay)
            delay = min(delay * 2, self._max_backoff)

    async def _session(self, ws) -> None:
        """Run send and receive concurrently; exit when either raises."""
        send_task = asyncio.ensure_future(self._send_loop(ws))
        recv_task = asyncio.ensure_future(self._recv_loop(ws))
        try:
            done_set, pending = await asyncio.wait(
                [send_task, recv_task],
                return_when=asyncio.FIRST_EXCEPTION,
            )
            for t in pending:
                t.cancel()
            for t in done_set:
                if not t.cancelled() and t.exception():
                    raise t.exception()
        except Exception:
            send_task.cancel()
            recv_task.cancel()
            raise

    async def _send_loop(self, ws) -> None:
        """Drain the outbound queue; check safety timeout while idle."""
        while True:
            try:
                msg = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                self._check_safety_timeout()
                continue

            await ws.send(msg)
            preview = msg if len(msg) < 120 else msg[:117] + "…"
            log.debug("→ ESP32: %s", preview)
            self._queue.task_done()

    async def _recv_loop(self, ws) -> None:
        """Listen for ESP32 responses and update robot_busy accordingly."""
        async for raw in ws:
            msg = raw.strip() if isinstance(raw, str) else raw.decode().strip()

            if msg == "done":
                self._robot_busy      = False
                self._busy_since      = None
                self._last_sent_shape = ""
                log.info("DONE received")

            elif msg == "busy":
                log.warning("ESP32 busy — trajectory may have been lost")

            elif msg == "ready":
                log.info("ESP32 ready")

            else:
                log.debug("ESP32: %s", msg)

    def _check_safety_timeout(self) -> None:
        """Reset robot_busy if ESP32 has been silent too long."""
        if self._robot_busy and self._busy_since is not None:
            elapsed = time.monotonic() - self._busy_since
            if elapsed > BUSY_TIMEOUT:
                log.warning(
                    "Safety timeout: no 'done' in %.0fs — resetting robot_busy", elapsed
                )
                self._robot_busy      = False
                self._busy_since      = None
                self._last_sent_shape = ""
