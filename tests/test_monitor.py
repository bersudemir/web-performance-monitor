"""Network policy, scheduler reconciliation and persisted check results."""

import socket
import unittest
from unittest.mock import MagicMock, call, patch

import httpx
from sqlalchemy import select

from app.infrastructure.database import SessionLocal
from app.infrastructure.http_check import UnsafeAddress, check_url, public_addresses
from app.infrastructure.models import CheckResult, Site
from app.worker import SiteWorker, check_site


def dns_records(*addresses):
    return [(socket.AF_INET6 if ":" in address else socket.AF_INET,
             socket.SOCK_STREAM, 0, "", (address, 80)) for address in addresses]


class MonitorTests(unittest.TestCase):
    def test_nonpublic_dns_answers_are_blocked(self):
        answers = (
            ("127.0.0.1",), ("203.0.113.1",), ("8.8.8.8", "192.168.1.2"),
            ("169.254.1.1",), ("224.0.0.1",), ("100.64.0.1",), ("0.0.0.0",),
            ("::1",), ("::ffff:127.0.0.1",), ("fe80::1",), ("fec0::1",),
            ("ff02::1",), ("fc00::1",), ("::",),
        )
        for addresses in answers:
            with self.subTest(addresses=addresses), patch("socket.getaddrinfo", return_value=dns_records(*addresses)):
                with self.assertRaises(UnsafeAddress):
                    public_addresses("example.com", 80)

        with patch("socket.getaddrinfo", return_value=dns_records("8.8.8.8", "2606:4700::1111")):
            self.assertEqual(public_addresses("example.com", 80), ["8.8.8.8", "2606:4700::1111"])

    def test_redirect_rechecks_dns_and_never_dials_nonpublic_target(self):
        stream = MagicMock()
        stream.read.return_value = (
            b"HTTP/1.1 302 Found\r\nLocation: http://destination.example/\r\n"
            b"Content-Length: 0\r\n\r\n"
        )
        with (patch("socket.getaddrinfo", side_effect=[dns_records("8.8.8.8"), dns_records("127.0.0.1")]) as dns,
              patch("httpcore._backends.sync.SyncBackend.connect_tcp", return_value=stream) as dial):
            up, code, response_ms, error = check_url("http://example.com/")
        self.assertEqual((up, code, response_ms), (False, None, None))
        self.assertIn("UnsafeAddress", error)
        self.assertEqual(dns.call_args_list, [
            call("example.com", 80, type=socket.SOCK_STREAM),
            call("destination.example", 80, type=socket.SOCK_STREAM),
        ])
        dial.assert_called_once()
        self.assertEqual(dial.call_args.args[:2], ("8.8.8.8", 80))

    def test_http_status_and_network_errors(self):
        with patch("httpx.Client.stream") as stream:
            response_context = stream.return_value.__enter__
            for status, expected_up in ((200, True), (302, True), (404, False), (503, False)):
                with self.subTest(status=status):
                    response_context.return_value = httpx.Response(status)
                    up, code, response_ms, error = check_url("https://example.com")
                    self.assertEqual((up, code), (expected_up, status))
                    self.assertGreaterEqual(response_ms, 0)
                    if expected_up:
                        self.assertIsNone(error)
                    else:
                        self.assertIn(str(status), error)

            for exception in (httpx.ReadTimeout, httpx.ConnectError):
                with self.subTest(exception=exception.__name__):
                    response_context.side_effect = exception("test")
                    up, code, response_ms, error = check_url("https://example.com")
                    self.assertEqual((up, code, response_ms), (False, None, None))
                    self.assertIn(exception.__name__, error)

        for invalid_url in ("file:///tmp/example", "https://☃.example"):
            with self.subTest(invalid_url=invalid_url):
                self.assertEqual(check_url(invalid_url)[:3], (False, None, None))

    def test_worker_reconciles_jobs_and_persists_checks(self):
        scheduler = MagicMock()
        worker = SiteWorker(scheduler)
        with SessionLocal.begin() as session:
            site = Site(name="Worker test", url="https://example.com", check_interval_seconds=60)
            session.add(site)
            session.flush()
            site_id = site.id
        self.addCleanup(self.delete_site, site_id)

        worker.refresh()
        job = scheduler.add_job.call_args
        self.assertEqual(job.args, (check_site, "interval"))
        self.assertEqual(job.kwargs["id"], f"site-{site_id}")
        self.assertEqual(job.kwargs["seconds"], 60)
        self.assertEqual(job.kwargs["max_instances"], 1)
        with patch("app.worker.check_url", return_value=(False, None, None, "timeout")) as check:
            job.args[0](*job.kwargs["args"])
            check.assert_called_once_with("https://example.com")
        with SessionLocal.begin() as session:
            result = session.scalars(select(CheckResult).where(CheckResult.site_id == site_id)).one()
            self.assertEqual((result.is_up, result.status_code, result.response_ms, result.error),
                             (False, None, None, "timeout"))
            session.get(Site, site_id).check_interval_seconds = 120

        worker.refresh()
        self.assertEqual(scheduler.add_job.call_args.kwargs["seconds"], 120)
        self.delete_site(site_id)
        worker.refresh()
        scheduler.remove_job.assert_called_once_with(f"site-{site_id}")
        self.assertNotIn(site_id, worker.intervals)

    @staticmethod
    def delete_site(site_id):
        with SessionLocal.begin() as session:
            site = session.get(Site, site_id)
            if site is not None:
                session.delete(site)
