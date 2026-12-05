"""The CI network guard (conftest.py) really blocks outside connections."""
import os
import socket

import pytest


@pytest.mark.skipif(os.environ.get("YLD_BLOCK_NETWORK") != "1", reason="guard active only with YLD_BLOCK_NETWORK=1")
def test_outside_connections_are_blocked():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match="blocked"):
            s.connect(("192.0.2.1", 443))            # TEST-NET-1, never routed
    finally:
        s.close()
