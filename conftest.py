"""Repository-wide test guard: with YLD_BLOCK_NETWORK=1 (set in CI) any socket connection to a non-local address
raises, so a test that reaches the internet fails instead of passing on a lucky network."""
import os
import socket

LOCAL = {"127.0.0.1", "::1", "localhost"}

if os.environ.get("YLD_BLOCK_NETWORK") == "1":
    _connect = socket.socket.connect

    def _guarded(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6) and str(address[0]) not in LOCAL:
            raise RuntimeError(f"network access during tests is blocked (YLD_BLOCK_NETWORK=1): {address!r}")
        return _connect(self, address)

    socket.socket.connect = _guarded
