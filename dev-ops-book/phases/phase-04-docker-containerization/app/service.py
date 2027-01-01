#!/usr/bin/env python3
"""Small standard-library HTTP process used to teach container boundaries."""

from __future__ import annotations

import json
import logging
import os
import signal
import socket
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


SERVICE_PORTS = {
    "frontend": 3000,
    "gateway": 8080,
    "user": 8081,
    "event": 8082,
    "booking": 8083,
    "payment": 8084,
    "notification": 8085,
}
METRIC_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
LOGGER = logging.getLogger("ticketflow")
METRICS_LOCK = threading.Lock()
REQUEST_COUNTS: dict[tuple[str, str, int], int] = {}


class TicketFlowHTTPServer(ThreadingHTTPServer):
    request_queue_size = 64

    def get_request(self) -> tuple[socket.socket, object]:
        connection, address = super().get_request()
        connection.settimeout(10.0)
        return connection, address


def load_config(environment: dict[str, str]) -> tuple[str, int]:
    name = environment.get("SERVICE_NAME", "")
    if name not in SERVICE_PORTS:
        raise ValueError(f"SERVICE_NAME must be one of: {', '.join(SERVICE_PORTS)}")

    raw_port = environment.get("PORT", "")
    try:
        port = int(raw_port)
    except ValueError as error:
        raise ValueError("PORT must be an integer") from error
    if port != SERVICE_PORTS[name]:
        raise ValueError(f"{name} must listen on port {SERVICE_PORTS[name]}")
    return name, port


def make_handler(service_name: str) -> type[BaseHTTPRequestHandler]:
    class TicketFlowHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"
        server_version = "TicketFlow"
        sys_version = ""

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/metrics":
                self._send_metrics()
            elif path in {"/health/live", "/health/ready"}:
                self._send_json(200, {"status": "ok"})
            elif path == "/":
                self._send_json(200, {"service": service_name, "status": "ok"})
            else:
                self._send_json(404, {"error": "not_found"})

        def send_response(self, code: int, message: str | None = None) -> None:
            super().send_response(code, message)
            if urlsplit(self.path).path != "/metrics":
                method = self.command if self.command in METRIC_METHODS else "OTHER"
                key = (service_name, method, code)
                with METRICS_LOCK:
                    REQUEST_COUNTS[key] = REQUEST_COUNTS.get(key, 0) + 1

        def log_message(self, format_string: str, *args: object) -> None:
            path = urlsplit(self.path).path
            LOGGER.info(
                "remote=%s method=%s path=%s",
                self.client_address[0],
                self.command,
                path,
            )

        def _send_json(self, status: int, payload: dict[str, str]) -> None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
            if self.headers.get("X-Forwarded-Proto", "").lower() == "https":
                self.send_header("Strict-Transport-Security", "max-age=31536000")
            self.end_headers()
            self.wfile.write(body)

        def _send_metrics(self) -> None:
            with METRICS_LOCK:
                counts = sorted(
                    (key, value)
                    for key, value in REQUEST_COUNTS.items()
                    if key[0] == service_name
                )
            samples = [
                "# HELP ticketflow_http_requests_total HTTP requests handled by this service.",
                "# TYPE ticketflow_http_requests_total counter",
            ]
            samples.extend(
                f'ticketflow_http_requests_total{{service="{name}",method="{method}",status="{status}"}} {count}'
                for (name, method, status), count in counts
            )
            body = ("\n".join(samples) + "\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    return TicketFlowHandler


def run_healthcheck(port: int) -> int:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/health/live",
        headers={"Connection": "close"},
    )
    try:
        with urllib.request.urlopen(request, timeout=1.0) as response:
            if response.status == 200:
                return 0
    except (OSError, urllib.error.URLError):
        pass
    print(f"health check failed for 127.0.0.1:{port}", file=sys.stderr)
    return 1


def create_server(
    service_name: str,
    port: int,
    host: str = "0.0.0.0",
) -> TicketFlowHTTPServer:
    return TicketFlowHTTPServer((host, port), make_handler(service_name))


def serve(service_name: str, port: int) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = create_server(service_name, port)
    stop_requested = threading.Event()
    signal.signal(signal.SIGTERM, lambda _signum, _frame: stop_requested.set())
    signal.signal(signal.SIGINT, lambda _signum, _frame: stop_requested.set())
    thread = threading.Thread(target=server.serve_forever, name="http-server")
    thread.start()
    LOGGER.info("service=%s listening on port=%d", service_name, port)
    try:
        stop_requested.wait()
    finally:
        server.shutdown()
        thread.join(timeout=10)
        server.server_close()
        if thread.is_alive():
            raise RuntimeError("HTTP server did not stop within 10 seconds")
    LOGGER.info("service=%s stopped", service_name)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        service_name, port = load_config(dict(os.environ))
    except ValueError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if args == ["healthcheck"]:
        return run_healthcheck(port)
    if args:
        print(f"unsupported argument: {args[0]}", file=sys.stderr)
        return 2

    try:
        serve(service_name, port)
    except OSError as error:
        print(f"server error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
