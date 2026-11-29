"""Site operations and display data."""

from datetime import datetime
from ipaddress import ip_address
from math import ceil
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.http_check import is_public_ip
from app.infrastructure.models import CheckResult, Site

ISTANBUL = ZoneInfo("Europe/Istanbul")
HISTORY_LIMIT = 100
LATEST_FIRST = (CheckResult.checked_at.desc(), CheckResult.id.desc())


def validate_site_settings(name: str, interval: int) -> tuple[str, int]:
    name = name.strip()
    if not name or len(name) > 120:
        raise ValueError("Site adı 1–120 karakter olmalıdır.")
    if interval not in {1, 5, 10, 15, 30, 60}:
        raise ValueError("Geçerli bir kontrol aralığı seçin.")
    return name, interval * 60


def validate_site_url(url: str) -> str:
    url = url.strip()
    url_error = "Geçerli bir http:// veya https:// URL'si girin."
    try:
        parsed = urlsplit(url)
        valid_host = bool(parsed.hostname) and parsed.port != 0
        host = (parsed.hostname or "").lower().rstrip(".")
        try:
            address = ip_address(host)
        except ValueError:
            valid_host = valid_host and host != "localhost" and not host.endswith(".local")
        else:
            valid_host = valid_host and is_public_ip(address)
    except ValueError:
        raise ValueError(url_error) from None
    if (len(url) > 2048 or parsed.scheme.lower() not in {"http", "https"}
            or not valid_host or parsed.username or parsed.password or any(c.isspace() for c in url)):
        raise ValueError(url_error)
    return url


class SiteService:
    def __init__(self, session: Session):
        self.session = session

    def list(self) -> list[dict]:
        latest_id = (select(CheckResult.id)
                     .where(CheckResult.site_id == Site.id)
                     .order_by(*LATEST_FIRST).limit(1)
                     .correlate(Site).scalar_subquery())
        statement = (select(Site, CheckResult)
                     .outerjoin(CheckResult, CheckResult.id == latest_id)
                     .order_by(Site.id))
        return [display_site(site, latest) for site, latest in self.session.execute(statement)]

    def get(self, site_id: int) -> Site | None:
        return self.session.get(Site, site_id)

    def detail(self, site: Site) -> dict:
        checks = list(self.session.scalars(
            select(CheckResult).where(CheckResult.site_id == site.id)
            .order_by(*LATEST_FIRST).limit(HISTORY_LIMIT)
        ))
        measured = sorted(check.response_ms for check in checks if check.response_ms is not None)
        succeeded = sum(check.is_up for check in checks)
        return {
            **display_site(site, checks[0] if checks else None),
            "success_count": succeeded,
            "failure_count": len(checks) - succeeded,
            "uptime": round(100 * succeeded / len(checks), 1) if checks else None,
            "average_ms": round(sum(measured) / len(measured)) if measured else None,
            "min_ms": measured[0] if measured else None,
            "max_ms": measured[-1] if measured else None,
            "p95_ms": measured[ceil(0.95 * len(measured)) - 1] if measured else None,
            "history": [{"time": local_time(check.checked_at), "up": check.is_up,
                         "code": check.status_code, "response_ms": check.response_ms,
                         "error": check.error} for check in checks],
        }

    def create(self, name: str, url: str, interval: int) -> Site:
        name, seconds = validate_site_settings(name, interval)
        site = Site(name=name, url=validate_site_url(url), check_interval_seconds=seconds)
        self.session.add(site)
        self.session.commit()
        self.session.refresh(site)
        return site

    def update(self, site: Site, name: str, interval: int, *, url: str | None = None) -> None:
        if url is not None and url.strip() != site.url:
            raise ValueError("Site URL’si değiştirilemez. Farklı bir adres için yeni site ekleyin.")
        site.name, site.check_interval_seconds = validate_site_settings(name, interval)
        self.session.commit()

    def delete(self, site: Site) -> None:
        self.session.delete(site)
        self.session.commit()


def local_time(value: datetime) -> str:
    return value.astimezone(ISTANBUL).strftime("%d.%m.%Y %H:%M")


def display_site(site: Site, latest: CheckResult | None = None) -> dict:
    return {
        "id": site.id, "name": site.name, "url": site.url,
        "interval": site.check_interval_seconds // 60,
        "up": latest.is_up if latest else None,
        "code": latest.status_code if latest else None,
        "error": latest.error if latest else None,
        "response_ms": latest.response_ms if latest else None,
        "last_check": local_time(latest.checked_at) if latest else None,
    }
