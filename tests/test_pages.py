"""Site pages and history backed by the isolated PostgreSQL database."""

import json
import re
import unittest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.infrastructure.database import SessionLocal
from app.infrastructure.models import CheckResult, Site
from app.main import app


class PageTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app, follow_redirects=False))

    def create_site(self):
        response = self.client.post("/sites/new", data={
            "name": "Test Portalı", "url": "https://example.com", "interval": "5",
        })
        self.assertEqual(response.status_code, 303)
        site_id = int(response.headers["location"].rsplit("/", 1)[-1])
        self.addCleanup(self.delete_site, site_id)
        return site_id

    @staticmethod
    def delete_site(site_id):
        with SessionLocal.begin() as session:
            session.execute(delete(Site).where(Site.id == site_id))

    def test_create_list_update_delete_and_cascade(self):
        site_id = self.create_site()
        detail_path = f"/sites/{site_id}"
        listing = self.client.get("/sites")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(site_id, [site["id"] for site in listing.context["sites"]])
        self.assertEqual(self.client.get("/sites/new").status_code, 200)

        response = self.client.post(f"{detail_path}/edit", data={"name": "Yeni Ad", "interval": "10"})
        self.assertEqual(response.status_code, 303)
        with SessionLocal.begin() as session:
            site = session.get(Site, site_id)
            self.assertEqual((site.name, site.url, site.check_interval_seconds),
                             ("Yeni Ad", "https://example.com", 600))
            session.add(CheckResult(site_id=site_id, is_up=True, status_code=200, response_ms=0))
            session.flush()
            check_id = session.scalar(select(CheckResult.id).where(CheckResult.site_id == site_id))

        self.assertEqual(self.client.post(f"{detail_path}/delete").status_code, 303)
        self.assertEqual(self.client.get(detail_path).status_code, 404)
        with SessionLocal() as session:
            self.assertIsNone(session.get(CheckResult, check_id))

    def test_invalid_url_and_interval_are_rejected(self):
        for url, interval in (
            ("ftp://example.com", "5"), ("https://", "5"), ("https://user:pass@example.com", "5"),
            ("http://[", "5"), ("http://224.0.0.1", "5"), ("https://example.com", "99"),
        ):
            with self.subTest(url=url, interval=interval):
                response = self.client.post("/sites/new", data={
                    "name": "Invalid input test", "url": url, "interval": interval,
                })
                self.assertEqual(response.status_code, 422)
                self.assertIn('role="alert"', response.text)
        with SessionLocal() as session:
            self.assertIsNone(session.scalar(select(Site).where(Site.name == "Invalid input test")))

    def test_site_url_cannot_be_changed(self):
        site_id = self.create_site()
        path = f"/sites/{site_id}/edit"
        form = self.client.get(path)
        self.assertEqual(form.status_code, 200)
        self.assertIn('value="https://example.com" readonly', form.text)
        self.assertNotIn('name="url"', form.text)

        response = self.client.post(path, data={
            "name": "Yeni Ad", "url": "https://example.org", "interval": "10",
        })
        self.assertEqual(response.status_code, 422)
        with SessionLocal() as session:
            site = session.get(Site, site_id)
            self.assertEqual((site.name, site.url, site.check_interval_seconds),
                             ("Test Portalı", "https://example.com", 300))

    def test_home_redirect_and_unmeasured_sites(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 307)
        self.assertEqual(home.headers["location"], "/dashboard")

        site_id = self.create_site()
        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.context["unknown_count"], 1)
        self.assertEqual((dashboard.context["up_count"], dashboard.context["down_count"]), (0, 0))
        self.assertIn('<span class="status status-unknown">', dashboard.text)

        detail = self.client.get(f"/sites/{site_id}")
        self.assertEqual(detail.context["site"]["history"], [])
        self.assertIsNone(detail.context["site"]["uptime"])
        self.assertNotIn('id="chart-data"', detail.text)

    def test_latest_check_and_statistics_use_the_last_100_records(self):
        site_id = self.create_site()
        now = datetime.now(timezone.utc)
        recent = [(True, 200, 100)] * 95 + [
            (True, 200, 0), (False, 503, 400), (True, 204, 100),
            (False, None, None), (True, 201, 200),
        ]
        with SessionLocal.begin() as session:
            for up, code, ms in recent:
                session.add(CheckResult(site_id=site_id, checked_at=now, is_up=up, status_code=code,
                                        response_ms=ms, error='<script>alert("x")</script>' if code is None else None))
            session.flush()
            # Older checks get higher IDs. At equal times, the higher ID wins.
            session.add_all([CheckResult(site_id=site_id, checked_at=now - timedelta(days=1),
                                         is_up=False, status_code=418, response_ms=8000) for _ in range(2)])

        for path in ("/dashboard", "/sites"):
            listing = self.client.get(path)
            site = next(site for site in listing.context["sites"] if site["id"] == site_id)
            self.assertEqual((site["up"], site["code"], site["response_ms"]), (True, 201, 200))
        detail = self.client.get(f"/sites/{site_id}")
        site = detail.context["site"]
        self.assertEqual(len(site["history"]), 100)
        self.assertEqual(site["history"][0]["code"], 201)
        self.assertNotIn(418, [item["code"] for item in site["history"]])
        self.assertEqual((site["success_count"], site["failure_count"], site["uptime"]), (98, 2, 98.0))
        self.assertEqual((site["average_ms"], site["min_ms"], site["max_ms"], site["p95_ms"]),
                         (103, 0, 400, 100))
        chart = json.loads(re.search(r'<script id="chart-data"[^>]*>(.*?)</script>', detail.text)[1])
        self.assertEqual(len(chart["labels"]), 100)
        self.assertEqual(len(chart["values"]), 100)
        self.assertEqual(chart["values"][-5:], [0, 400, 100, None, 200])
        self.assertIn("&lt;script&gt;", detail.text)
        self.assertNotIn('<script>alert("x")</script>', detail.text)
        with SessionLocal() as session:
            total = session.scalar(select(func.count()).select_from(CheckResult).where(CheckResult.site_id == site_id))
            self.assertEqual(total, 102)
