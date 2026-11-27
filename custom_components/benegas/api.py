"""Minimaler Client für mijn.benegas.be (Login + Auslesen der Tankdaten)."""

from __future__ import annotations

import asyncio
import json
import logging
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote

import aiohttp
from yarl import URL

from .const import BASE_URL, LOGIN_URL, PROCESSING_DELAY, PROCESSING_RETRIES, USER_AGENT

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=30)


class BenegasError(Exception):
    """Allgemeiner Fehler."""


class BenegasAuthError(BenegasError):
    """Login fehlgeschlagen."""


class BenegasParseError(BenegasError):
    """<switch-location> nicht im HTML gefunden. Enthält die empfangenen Seiten."""

    def __init__(self, msg: str, pages: list[tuple[str, int, str, str]] | None = None) -> None:
        super().__init__(msg)
        self.pages = pages or []


def dump_pages(path: str, pages: list[tuple[str, int, str, str]]) -> None:
    """Empfangene Seiten in eine Datei schreiben (blockierend -> Executor)."""
    with open(path, "w", encoding="utf-8") as fh:
        for step, status, url, body in pages:
            fh.write(f"<!-- ===== {step} | HTTP {status} | {url} ===== -->\n{body}\n\n")


class _LocationParser(HTMLParser):
    """Sucht <switch-location :location-data="..."> (Entities werden automatisch dekodiert)."""

    def __init__(self) -> None:
        super().__init__()
        self.location_data: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.location_data is not None or tag != "switch-location":
            return
        for name, value in attrs:
            if name == ":location-data" and value:
                self.location_data = value
                return


def _debug(step: str, resp: aiohttp.ClientResponse, body: str) -> None:
    _LOGGER.debug(
        "%s: HTTP %s, URL=%s, Redirects=%s, Content-Type=%s, switch-location=%s, Body[:1500]=%s",
        step,
        resp.status,
        resp.url,
        [str(h.url) for h in resp.history],
        resp.headers.get("Content-Type"),
        "switch-location" in body,
        body[:1500],
    )


def _parse_location(html: str) -> dict[str, Any] | None:
    parser = _LocationParser()
    parser.feed(html)
    if not parser.location_data:
        return None
    try:
        data = json.loads(parser.location_data)
    except ValueError as err:
        _LOGGER.debug("location-data kein gültiges JSON: %s / %s", err, parser.location_data[:500])
        return None
    return data if isinstance(data, dict) else None


def _path(url: str) -> str:
    return URL(url).path.rstrip("/")


def _is_login(url: str) -> bool:
    return _path(url).endswith("/login")


def _is_processing(url: str) -> bool:
    return _path(url).endswith("/verwerken")


class BenegasClient:
    """Holt die Tankdaten. Nutzt vorhandene Session-Cookies, loggt nur bei Bedarf neu ein."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._headers = {"User-Agent": USER_AGENT}

    def _xsrf_token(self) -> str | None:
        cookie = self._session.cookie_jar.filter_cookies(URL(BASE_URL)).get("XSRF-TOKEN")
        return unquote(cookie.value) if cookie else None

    async def _get(self, step: str, url: str, pages: list) -> tuple[str, str]:
        async with self._session.get(url, headers=self._headers, timeout=_TIMEOUT) as resp:
            resp.raise_for_status()
            html = await resp.text()
            _debug(step, resp, html)
            pages.append((step, resp.status, str(resp.url), html))
            return str(resp.url), html

    async def _dashboard(self, pages: list) -> tuple[str, dict[str, Any] | None]:
        """Dashboard laden; wartet, solange Benegas auf /verwerken umleitet."""
        url, html = await self._get("Dashboard-GET", f"{BASE_URL}/", pages)
        for attempt in range(PROCESSING_RETRIES):
            if not _is_processing(url):
                break
            _LOGGER.debug("Benegas verarbeitet noch, Versuch %s/%s", attempt + 1, PROCESSING_RETRIES)
            await asyncio.sleep(PROCESSING_DELAY)
            url, html = await self._get(f"Dashboard-Retry-{attempt + 1}", f"{BASE_URL}/", pages)
        return url, _parse_location(html)

    async def _login(self, pages: list) -> None:
        self._session.cookie_jar.clear()
        await self._get("Login-GET", LOGIN_URL, pages)

        token = self._xsrf_token()
        if not token:
            raise BenegasError("XSRF-TOKEN Cookie nicht gefunden")

        headers = {
            **self._headers,
            "Accept": "application/json, text/plain, */*",
            "Origin": BASE_URL,
            "Referer": LOGIN_URL,
            "X-Requested-With": "XMLHttpRequest",
            "X-XSRF-TOKEN": token,
        }
        payload = {"email": self._email, "password": self._password, "remember": True}
        async with self._session.post(
            LOGIN_URL, json=payload, headers=headers, timeout=_TIMEOUT
        ) as resp:
            if resp.status in (401, 403, 419, 422):
                raise BenegasAuthError(f"Login abgelehnt (HTTP {resp.status})")
            resp.raise_for_status()
            body = await resp.text()
            _debug("Login-POST", resp, body)
            pages.append(("Login-POST", resp.status, str(resp.url), body))

        try:
            result = json.loads(body)
        except ValueError:
            result = {}
        if isinstance(result, dict) and result.get("two_factor"):
            raise BenegasError("2FA ist im Benegas-Konto aktiv – wird nicht unterstützt")

    async def async_fetch(self) -> dict[str, Any]:
        """Tankdaten (location-data) holen."""
        pages: list[tuple[str, int, str, str]] = []
        try:
            # 1) Bestehende Session (remember-Cookie) versuchen -> kein Login nötig
            url, data = await self._dashboard(pages)

            # 2) Nur wenn nicht eingeloggt: Login und erneut versuchen
            if data is None and _is_login(url):
                await self._login(pages)
                url, data = await self._dashboard(pages)
                if data is None and _is_login(url):
                    raise BenegasAuthError("Nach Login wieder auf /login umgeleitet")

        except aiohttp.ClientError as err:
            raise BenegasError(f"Verbindungsfehler: {err}") from err
        except TimeoutError as err:
            raise BenegasError("Timeout") from err

        if data is None:
            raise BenegasParseError(f"<switch-location> nicht gefunden (zuletzt {url})", pages)
        return data
