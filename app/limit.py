"""
Loop protection between the agent and the server.

An agent that does not get the answer that it expects can send the same call again and again.
The limits count the accepted calls of all clients of this process in the last 60 seconds.
"""

import json
import math
import time
from collections import deque
from mcp.server.fastmcp.exceptions import ToolError

WINDOW = 60.0


class CallLimiter:
    def __init__(self, total: int, repeat: int, clock=time.monotonic) -> None:
        self.total = total      # calls per window, 0 = no limit
        self.repeat = repeat    # identical calls per window, 0 = no limit
        self.clock = clock
        self.calls: deque[tuple[float, str]] = deque()

    def check(self, name: str, arguments: dict) -> None:
        """Record one call, or raise ToolError. A refused call is not recorded."""
        if not self.total and not self.repeat:
            return
        now = self.clock()
        while self.calls and now - self.calls[0][0] >= WINDOW:
            self.calls.popleft()

        key = json.dumps([name, arguments], sort_keys=True, default=str)
        same = [t for t, k in self.calls if k == key]
        if self.repeat and len(same) >= self.repeat:
            raise ToolError(
                f"Loop protection: {name} was called {len(same)} times with the same arguments in one minute. "
                f"Do not send it again. Read the earlier result, or tell the user. "
                f"Next try in {math.ceil(WINDOW - (now - same[0]))} seconds. Nothing changed."
            )
        if self.total and len(self.calls) >= self.total:
            raise ToolError(
                f"Rate limit: {self.total} tool calls in one minute. "
                f"Next try in {math.ceil(WINDOW - (now - self.calls[0][0]))} seconds. Nothing changed."
            )
        self.calls.append((now, key))
