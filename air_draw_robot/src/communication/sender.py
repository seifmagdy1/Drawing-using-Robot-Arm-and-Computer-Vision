"""
src/communication/sender.py
============================
Standalone one-shot WebSocket sender for the ESP32 robot arm.

Use this when you want to send a single trajectory and wait for the arm
to finish before continuing.  For a persistent connection with a live GUI
loop, use RobotWebSocketClient (websocket_client.py) instead.

Protocol
--------
  Python connects
  ESP32  → "ready"
  Python → {"cmd":"draw","wpts":[[shoulder,elbow,pen],...]}
  ESP32  → "busy"   (if already running a sequence)
           "done"   (after the last waypoint is executed)
           "error:X" (parse failure)

  Python → "home"   (plain text — arm returns to home position)
  ESP32  → "done"

Example — square
----------------
    from src.kinematics.ik_engine   import square, translate_and_scale, build_trajectory
    from src.communication.sender   import send_trajectory, send_home

    pts  = square(6.0)
    pts  = translate_and_scale(pts, 0.0, 14.0)
    traj = build_trajectory(pts, L1=12.0, L2=12.0, max_step_cm=0.5, debug=False)

    send_trajectory("ws://192.168.4.1:81", traj)
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import List, Tuple

log = logging.getLogger(__name__)

# (shoulder_deg, elbow_deg, pen_state)   pen: 1=down, 0=up
Waypoint = Tuple[float, float, int]

_DEFAULT_URL     = "ws://192.168.4.1:81"
_CONNECT_TIMEOUT = 10.0    # seconds to wait for "ready" signal
_DRAW_TIMEOUT    = 120.0   # seconds to wait for "done" (long sequence safety)


# ══════════════════════════════════════════════════════════════════════════════
# Async core
# ══════════════════════════════════════════════════════════════════════════════

async def _async_send_trajectory(
    url:          str,
    waypoints:    List[Waypoint],
    draw_timeout: float,
) -> str:
    """Connect, send trajectory JSON, wait for 'done'. Returns ESP32 response."""
    try:
        import websockets
    except ImportError as exc:
        raise ImportError("pip install websockets") from exc

    msg = json.dumps({
        "cmd":  "draw",
        "wpts": [[round(s, 2), round(e, 2), p] for s, e, p in waypoints],
    })
    log.info("Connecting to ESP32 at %s …", url)
    async with websockets.connect(url, ping_interval=None, open_timeout=_CONNECT_TIMEOUT) as ws:

        # Wait for "ready" handshake
        ready = await asyncio.wait_for(ws.recv(), timeout=_CONNECT_TIMEOUT)
        if ready != "ready":
            log.warning("Unexpected ESP32 greeting: %s", ready)
        else:
            log.info("ESP32 ready")

        # Send trajectory
        await ws.send(msg)
        log.info("Sent %d waypoints (%d bytes)", len(waypoints), len(msg.encode()))

        # Wait for execution to finish
        response = await asyncio.wait_for(ws.recv(), timeout=draw_timeout)
        log.info("ESP32 response: %s", response)
        return response


async def _async_send_command(url: str, cmd: str) -> str:
    """Send a plain-text command (e.g. 'home') and wait for 'done'."""
    try:
        import websockets
    except ImportError as exc:
        raise ImportError("pip install websockets") from exc

    async with websockets.connect(url, ping_interval=None, open_timeout=_CONNECT_TIMEOUT) as ws:
        await asyncio.wait_for(ws.recv(), timeout=_CONNECT_TIMEOUT)  # "ready"
        await ws.send(cmd)
        response = await asyncio.wait_for(ws.recv(), timeout=30.0)
        log.info("ESP32 response: %s", response)
        return response


# ══════════════════════════════════════════════════════════════════════════════
# Synchronous public API
# ══════════════════════════════════════════════════════════════════════════════

def send_trajectory(
    url:          str            = _DEFAULT_URL,
    waypoints:    List[Waypoint] = (),
    draw_timeout: float          = _DRAW_TIMEOUT,
) -> str:
    """
    Send a pre-computed servo trajectory to the ESP32 and block until done.

    Parameters
    ----------
    url          : WebSocket URL of the ESP32 (default ws://192.168.4.1:81)
    waypoints    : list of (shoulder_deg, elbow_deg, pen_state) tuples
    draw_timeout : max seconds to wait for 'done' before raising TimeoutError

    Returns
    -------
    ESP32 response string ("done", "busy", or "error:X")
    """
    if not waypoints:
        raise ValueError("waypoints list is empty")
    return asyncio.run(_async_send_trajectory(url, list(waypoints), draw_timeout))


def send_home(url: str = _DEFAULT_URL) -> str:
    """Move arm to home position and wait for completion."""
    return asyncio.run(_async_send_command(url, "home"))


# ══════════════════════════════════════════════════════════════════════════════
# Full pipeline example — run this file directly
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    from src.kinematics.ik_engine import square, circle, triangle
    from src.kinematics.ik_engine import translate_and_scale, build_trajectory

    ESP32_URL = "ws://192.168.4.1:81"

    # ── Choose shape from command line: python sender.py [square|circle|triangle]
    shape_name = sys.argv[1] if len(sys.argv) > 1 else "square"

    L1, L2   = 12.0, 12.0
    CENTRE_X = 0.0
    CENTRE_Y = 14.0          # 14 cm forward from shoulder

    print(f"\n{'='*52}")
    print(f"  Shape  : {shape_name.upper()}")
    print(f"  Centre : ({CENTRE_X}, {CENTRE_Y}) cm")
    print(f"  Arm    : L1={L1} cm  L2={L2} cm")
    print(f"{'='*52}\n")

    # 1. Generate shape path (centred at origin)
    if shape_name == "square":
        pts = square(6.0, n_per_side=20)
    elif shape_name == "circle":
        from src.kinematics.ik_engine import circle
        pts = circle(3.0, n_steps=72)
    elif shape_name == "triangle":
        from src.kinematics.ik_engine import triangle
        pts = triangle(6.0, n_per_side=20)
    else:
        print(f"Unknown shape '{shape_name}'. Choose: square | circle | triangle")
        sys.exit(1)

    # 2. Place shape in workspace
    pts = translate_and_scale(pts, CENTRE_X, CENTRE_Y)

    # 3. IK → trajectory
    traj = build_trajectory(pts, L1=L1, L2=L2, max_step_cm=0.5, debug=True)
    if not traj:
        print("ERROR: no valid waypoints computed — check workspace centre / arm reach")
        sys.exit(1)

    print(f"\nTrajectory summary:")
    print(f"  Total waypoints : {len(traj)}")
    print(f"  Draw waypoints  : {sum(1 for _,_,p in traj if p==1)}")
    print(f"  Pen transitions : {sum(1 for i in range(1,len(traj)) if traj[i][2]!=traj[i-1][2])}")
    print(f"\nFirst 3 waypoints:")
    for t1, t2, pen in traj[:3]:
        print(f"  shoulder={t1:7.2f}°  elbow={t2:7.2f}°  pen={'DOWN' if pen else 'UP  '}")
    print(f"  …")

    # 4. Send to ESP32
    print(f"\nSending to {ESP32_URL} …")
    try:
        result = send_trajectory(ESP32_URL, traj)
        print(f"\nResult: {result}")
    except TimeoutError:
        print("ERROR: timed out waiting for ESP32 response")
    except OSError as exc:
        print(f"ERROR: cannot connect to ESP32 — {exc}")
        print("  Check: is RobotArm WiFi connected?  Is ESP32 powered?")
