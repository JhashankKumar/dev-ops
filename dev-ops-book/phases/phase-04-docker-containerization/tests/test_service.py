from __future__ import annotations

import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.service import create_server, load_config


class ServiceConfigTests(unittest.TestCase):
    def test_loads_canonical_service_config(self) -> None:
        self.assertEqual(
            load_config({"SERVICE_NAME": "gateway", "PORT": "8080"}),
            ("gateway", 8080),
        )

    def test_rejects_noncanonical_port(self) -> None:
        with self.assertRaisesRegex(ValueError, "must listen on port"):
            load_config({"SERVICE_NAME": "gateway", "PORT": "8081"})

    def test_rejects_unknown_service(self) -> None:
        with self.assertRaisesRegex(ValueError, "SERVICE_NAME"):
            load_config({"SERVICE_NAME": "admin", "PORT": "9999"})


class ServiceHTTPTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server("frontend", 0, "127.0.0.1")
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()
        self.assertFalse(self.thread.is_alive())

    def test_root_identifies_service(self) -> None:
        with urlopen(f"{self.base_url}/") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(
                json.load(response),
                {"service": "frontend", "status": "ok"},
            )

    def test_metrics_route_exposes_prometheus_counter(self) -> None:
        with urlopen(f"{self.base_url}/") as response:
            self.assertEqual(response.status, 200)

        with urlopen(f"{self.base_url}/metrics") as response:
            body = response.read().decode("utf-8")
            self.assertEqual(
                response.headers["Content-Type"],
                "text/plain; version=0.0.4; charset=utf-8",
            )
            self.assertIn("# TYPE ticketflow_http_requests_total counter", body)
            self.assertRegex(
                body,
                r'ticketflow_http_requests_total\{service="frontend",method="GET",status="200"\} [1-9]\d*',
            )

    def test_metrics_collapse_unrecognized_methods(self) -> None:
        request = Request(f"{self.base_url}/", method="CUSTOM-VERB-999")
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 501)

        with urlopen(f"{self.base_url}/metrics") as response:
            body = response.read().decode("utf-8")
        self.assertIn('method="OTHER",status="501"', body)
        self.assertNotIn('method="CUSTOM-VERB-999"', body)

    def test_health_route_returns_json_and_no_store(self) -> None:
        with urlopen(f"{self.base_url}/health/ready") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(
                response.headers["Referrer-Policy"],
                "strict-origin-when-cross-origin",
            )
            self.assertEqual(
                response.headers["Content-Security-Policy"],
                "default-src 'self'; frame-ancestors 'none'",
            )
            self.assertEqual(json.load(response), {"status": "ok"})

    def test_hsts_is_set_for_https_forwarded_by_the_edge(self) -> None:
        request = Request(
            f"{self.base_url}/health/ready",
            headers={"X-Forwarded-Proto": "https"},
        )
        with urlopen(request) as response:
            self.assertEqual(
                response.headers["Strict-Transport-Security"],
                "max-age=31536000",
            )

    def test_unknown_route_returns_not_found(self) -> None:
        with self.assertRaises(HTTPError) as error:
            urlopen(f"{self.base_url}/unknown")
        self.assertEqual(error.exception.code, 404)
        self.assertEqual(
            json.load(error.exception),
            {"error": "not_found"},
        )


if __name__ == "__main__":
    unittest.main()
