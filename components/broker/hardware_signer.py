"""Bounded pipe client for the session-scoped Secure Enclave helper."""

import json
import os
import queue
import selectors
import subprocess
import sys
import threading
import time
import uuid

from cryptography.hazmat.primitives.asymmetric import ec

from dpop import decode, thumbprint
from foundation import FoundationError, read_object
from lab_invoke import GATEWAY, ISSUER, MCP_RESOURCE, ProofClient
from oidc import ENDPOINTS

# Every address the broker asks the helper to sign for, and whether the proof carries a
# token's hash. The helper has its own copy compiled in; the two are compared at start.
SIGNS = {ENDPOINTS["token_endpoint"]: False, ISSUER + "/token": False, GATEWAY: True, MCP_RESOURCE: True}


class OtherAddresses(ValueError):
    """The helper was built for other addresses, or before it could say which."""


class HardwareProofClient(ProofClient):
    def __init__(self, executable):
        self.nonces = {}
        self.lock = threading.Lock()
        self.buffer = bytearray()
        self.process = subprocess.Popen([str(executable)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        close_fds=True, bufsize=0)
        if sys.platform == "win32":
            # Windows cannot wait on a pipe as `request` does below, so a thread reads the
            # helper's output and `request` waits on what it has read. At most eight pieces
            # are held: a helper that writes without being asked is not read any further.
            self.chunks = queue.Queue(maxsize=8)
            self.reader = threading.Thread(target=self.read_output, daemon=True)
            self.reader.start()
        try:
            response = self.request("public")
            self.jwk = response["jwk"]
            if set(self.jwk) != {"kty", "crv", "x", "y"} or self.jwk["kty"] != "EC" or self.jwk["crv"] != "P-256":
                raise ValueError("Invalid signer key")
            x, y = decode(self.jwk["x"]), decode(self.jwk["y"])
            if len(x) != 32 or len(y) != 32:
                raise ValueError("Invalid signer key")
            ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"),
                                         ec.SECP256R1()).public_key()
            self.jkt = thumbprint(self.jwk)
            try:
                built_for = self.request("addresses")["addresses"]
            except ValueError:
                # A helper built before 0.12.0 refuses the question and stops.
                built_for = None
            if built_for != SIGNS:
                raise OtherAddresses("Hardware signer built for other addresses")
        except BaseException:
            self.close()
            raise

    def request(self, operation, **fields):
        with self.lock:
            identity = str(uuid.uuid4()).upper()
            body = json.dumps({"id": identity, "op": operation, **fields},
                              sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
            if len(body) > 24576 or self.process.poll() is not None:
                raise ValueError("Hardware signer unavailable")
            try:
                self.process.stdin.write(body + b"\n")
                deadline = time.monotonic() + 5
                if sys.platform == "win32":
                    self.read_line_on_windows(deadline)
                else:
                    with selectors.DefaultSelector() as selector:
                        selector.register(self.process.stdout, selectors.EVENT_READ)
                        while b"\n" not in self.buffer:
                            if not selector.select(max(0, deadline - time.monotonic())):
                                raise ValueError("Hardware signer timeout")
                            chunk = os.read(self.process.stdout.fileno(), 4096)
                            if not chunk or len(self.buffer) + len(chunk) > 16384:
                                raise ValueError("Hardware signer unavailable")
                            self.buffer.extend(chunk)
                line, _, remainder = self.buffer.partition(b"\n")
                self.buffer = bytearray(remainder)
                result = read_object(line)
                answer = {"public": "jwk", "addresses": "addresses"}.get(operation, "proof")
                if set(result) != {"id", answer} or result["id"] != identity:
                    raise ValueError("Invalid signer response")
                return result
            except (OSError, ValueError, FoundationError):
                # FoundationError: the answer was not one JSON object.
                self.close()
                raise ValueError("Hardware signer unavailable") from None

    def read_output(self):
        """On Windows, in a thread: hand on what the helper writes, then an empty piece at its end."""
        try:
            while chunk := self.process.stdout.read(4096):
                self.chunks.put(chunk)
        except (OSError, ValueError):
            pass
        self.chunks.put(b"")

    def read_line_on_windows(self, deadline):
        while b"\n" not in self.buffer:
            try:
                chunk = self.chunks.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise ValueError("Hardware signer timeout") from None
            if not chunk or len(self.buffer) + len(chunk) > 16384:
                raise ValueError("Hardware signer unavailable")
            self.buffer.extend(chunk)

    def sign(self, endpoint, token=None):
        fields = {"endpoint": endpoint}
        if token is not None:
            fields["token"] = token
        if endpoint in self.nonces:
            fields["nonce"] = self.nonces[endpoint]
        proof = self.request("proof", **fields)["proof"]
        if not isinstance(proof, str) or len(proof) > 8192:
            self.close()
            raise ValueError("Invalid hardware proof")
        return proof

    def close(self):
        if sys.platform == "win32" and self.process.poll() is None:
            # A helper stopped by force on Windows cannot delete its key from the key store;
            # one whose input ends can. So it is given two seconds to end by itself first.
            try:
                self.process.stdin.close()
                self.process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if sys.platform == "win32":
            # The helper has ended, so the reading thread is at the end of its output or
            # will be once what it has read is taken from it. Closing the pipe under a
            # read would wait for that read.
            deadline = time.monotonic() + 2
            while self.reader.is_alive() and time.monotonic() < deadline:
                try:
                    self.chunks.get(timeout=0.05)
                except queue.Empty:
                    pass
        for pipe in (self.process.stdin, self.process.stdout):
            if pipe is not None:
                pipe.close()
