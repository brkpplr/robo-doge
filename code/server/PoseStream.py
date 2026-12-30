"""Read-only HTTP pose stream on a dedicated port (not 5001 or 8001).

Clients may come and go. Closing a connection does not send CMD_RELAX,
touch Control, or write servos. Multiple readers are allowed.
This module must not import Control, Server, IMU, Servo, or PCA9685.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

POSE_STREAM_PORT = 5002
FORBIDDEN_PORTS = {5001, 8001}


class PoseStream:
    def __init__(self, host="0.0.0.0", port=POSE_STREAM_PORT):
        port = int(port)
        if port in FORBIDDEN_PORTS:
            raise ValueError(
                "Pose stream must not bind TCP 5001 or 8001; use %s"
                % POSE_STREAM_PORT
            )
        self.host = host
        self.port = port
        self.running = False
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._latest = None
        self._version = 0
        self._httpd = None
        self._thread = None
        self.disconnect_count = 0

    def publish(self, snapshot):
        with self._cond:
            self._latest = snapshot
            self._version += 1
            self._cond.notify_all()

    def latest(self):
        with self._lock:
            return self._latest

    def wait_for_version(self, last_version, timeout=1.0):
        with self._cond:
            if self._version != last_version:
                return self._version, self._latest
            self._cond.wait(timeout)
            return self._version, self._latest

    def start(self):
        if self.running:
            return
        stream = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):
                return

            def _cors(self):
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Robo-Doge-Pose", "read-only")

            def do_OPTIONS(self):
                self.send_response(204)
                self._cors()
                self.end_headers()

            def do_GET(self):
                path = urlparse(self.path).path
                if path in ("/pose.json", "/pose"):
                    self._send_json()
                elif path == "/stream":
                    self._send_sse()
                elif path == "/health":
                    self._send_health()
                else:
                    self.send_response(404)
                    self._cors()
                    self.end_headers()

            def _send_health(self):
                body = json.dumps(
                    {
                        "ok": True,
                        "read_only": True,
                        "port": stream.port,
                        "clients_may_disconnect": True,
                    }
                ).encode("utf-8")
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_json(self):
                snapshot = stream.latest()
                if snapshot is None:
                    self.send_response(204)
                    self._cors()
                    self.end_headers()
                    return
                body = json.dumps(snapshot).encode("utf-8")
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_sse(self):
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                last_version = -1
                try:
                    while stream.running:
                        version, snapshot = stream.wait_for_version(
                            last_version, timeout=1.0
                        )
                        if not stream.running:
                            break
                        if snapshot is None or version == last_version:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                            continue
                        last_version = version
                        payload = json.dumps(snapshot)
                        self.wfile.write(
                            ("event: pose\ndata: %s\n\n" % payload).encode("utf-8")
                        )
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    with stream._lock:
                        stream.disconnect_count += 1

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self._httpd.daemon_threads = True
        self.running = True
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, daemon=True
        )
        self._thread.start()

    def stop(self):
        self.running = False
        with self._cond:
            self._cond.notify_all()
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
