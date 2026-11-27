"""Minimaler Client für mijn.benegas.be (Login + Auslesen der Tankdaten)."""

from __future__ import annotations

import json
import logging
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote

import aiohttp
from yarl import URL

from .const import BASE_URL, LOGIN_URL, USER_AGENT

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


class BenegasClient:
    """Holt die Tankdaten. Jede Abfrage macht einen frischen Login."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password

    def _xsrf_token(self) -> str | None:
        cookie = self._session.cookie_jar.filter_cookies(URL(BASE_URL)).get("XSRF-TOKEN")
        return unquote(cookie.value) if cookie else None

    async def async_fetch(self) -> dict[str, Any]:
        """Login durchführen und location-data zurückgeben."""
        self._session.cookie_jar.clear()
        pages: list[tuple[str, int, str, str]] = []
        base_headers = {"User-Agent": USER_AGENT}

        try:
            # 1) Loginseite laden -> XSRF-TOKEN Cookie
            async with self._session.get(LOGIN_URL, headers=base_headers, timeout=_TIMEOUT) as resp:
                resp.raise_for_status()
                await resp.read()

            token = self._xsrf_token()
            if not token:
                raise BenegasError("XSRF-TOKEN Cookie nicht gefunden")

            # 2) Login
            headers = {
                **base_headers,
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
                html = await resp.text()
                _debug("Login-POST", resp, html)
                pages.append(("Login-POST", resp.status, str(resp.url), html))

            data = _parse_location(html)

            # 3) Fallback: Dashboard direkt laden, falls der Login kein HTML lieferte
            if data is None:
                async with self._session.get(
                    f"{BASE_URL}/", headers=base_headers, timeout=_TIMEOUT
                ) as resp:
                    resp.raise_for_status()
                    html = await resp.text()
                    _debug("Dashboard-GET", resp, html)
                    pages.append(("Dashboard-GET", resp.status, str(resp.url), html))
                    if str(resp.url).rstrip("/").endswith("/login"):
                        raise BenegasAuthError("Nach Login wieder auf /login umgeleitet")
                    data = _parse_location(html)

        except aiohttp.ClientError as err:
            raise BenegasError(f"Verbindungsfehler: {err}") from err
        except TimeoutError as err:
            raise BenegasError("Timeout") from err

        if data is None:
            raise BenegasParseError("<switch-location> nicht gefunden", pages)
        return data
