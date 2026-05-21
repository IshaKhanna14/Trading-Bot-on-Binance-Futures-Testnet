"""
client.py — Low-level Binance Futures Testnet REST client.

Responsibilities
----------------
* Build and sign every request with HMAC-SHA256.
* Send HTTP requests via a persistent requests.Session.
* Log every outbound request and inbound response at DEBUG level.
* Raise BinanceAPIError on non-2xx responses with structured details.
* Raise NetworkError on connection / timeout failures.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from .logging_config import get_logger

logger = get_logger("client")

BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TIMEOUT = 10  # seconds


class BinanceAPIError(Exception):
    """Raised when Binance returns a non-2xx HTTP response or error payload."""

    def __init__(self, code: int, message: str, http_status: int = 0):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(f"[HTTP {http_status}] Binance error {code}: {message}")


class NetworkError(Exception):
    """Raised on connection failures, timeouts, etc."""


class BinanceClient:
    """
    Thin wrapper around the Binance Futures Testnet REST API.

    Parameters
    ----------
    api_key : str
        Your testnet API key.
    api_secret : str
        Your testnet API secret.
    base_url : str
        Override the base URL (useful for mocking in tests).
    timeout : int
        HTTP request timeout in seconds.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret must be non-empty strings.")
        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"X-MBX-APIKEY": self._api_key})
        logger.debug("BinanceClient initialised (base_url=%s)", self._base_url)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def get_server_time(self) -> int:
        """Return Binance server time in milliseconds (unsigned request)."""
        data = self._request("GET", "/fapi/v1/time", signed=False)
        return data["serverTime"]

    def get_exchange_info(self) -> dict:
        """Fetch exchange info (symbol filters, precision, etc.)."""
        return self._request("GET", "/fapi/v1/exchangeInfo", signed=False)

    def get_account(self) -> dict:
        """Return futures account details (requires signed request)."""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(self, params: Dict[str, Any]) -> dict:
        """
        POST a new futures order.

        Expected keys in *params*:
            symbol, side, type, quantity
            price       (LIMIT / STOP only)
            stopPrice   (STOP / STOP_MARKET only)
            timeInForce (added automatically for LIMIT orders if absent)
        """
        # LIMIT orders need timeInForce; default to GTC
        if params.get("type") in ("LIMIT", "STOP") and "timeInForce" not in params:
            params = {**params, "timeInForce": "GTC"}

        # Convert Decimal → str for serialisation
        serialisable = {
            k: str(v) if hasattr(v, "__round__") else v
            for k, v in params.items()
        }

        return self._request("POST", "/fapi/v1/order", signed=True, data=serialisable)

    def get_order(self, symbol: str, order_id: int) -> dict:
        """Query a single order by symbol + orderId."""
        return self._request(
            "GET",
            "/fapi/v1/order",
            signed=True,
            params={"symbol": symbol, "orderId": order_id},
        )

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        """Cancel an open order."""
        return self._request(
            "DELETE",
            "/fapi/v1/order",
            signed=True,
            data={"symbol": symbol, "orderId": order_id},
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _sign(self, query_string: str) -> str:
        return hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _request(
        self,
        method: str,
        path: str,
        signed: bool = False,
        params: Optional[Dict] = None,
        data: Optional[Dict] = None,
    ) -> Any:
        """
        Core request dispatcher.

        * Appends `timestamp` + `signature` when *signed=True*.
        * Logs the full URL and payload at DEBUG level.
        * Raises BinanceAPIError or NetworkError on failure.
        """
        url = f"{self._base_url}{path}"
        params = dict(params or {})
        data = dict(data or {})

        if signed:
            ts = int(time.time() * 1000)
            # Signature covers both query-string AND body params together
            combined: Dict[str, Any] = {**params, **data, "timestamp": ts}
            qs = urlencode(combined)
            sig = self._sign(qs)
            # Attach timestamp + signature to the appropriate bucket
            if method in ("GET", "DELETE"):
                params.update({"timestamp": ts, "signature": sig})
            else:
                data.update({"timestamp": ts, "signature": sig})

        logger.debug(
            "→ %s %s | params=%s | body=%s",
            method,
            url,
            _redact(params),
            _redact(data),
        )

        try:
            resp = self._session.request(
                method,
                url,
                params=params or None,
                data=data or None,
                timeout=self._timeout,
            )
        except requests.exceptions.Timeout as exc:
            logger.error("Request timed out: %s %s", method, url)
            raise NetworkError(f"Request timed out after {self._timeout}s: {exc}") from exc
        except requests.exceptions.ConnectionError as exc:
            logger.error("Connection error: %s %s | %s", method, url, exc)
            raise NetworkError(f"Connection error: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("Unexpected network error: %s", exc)
            raise NetworkError(f"Unexpected network error: {exc}") from exc

        logger.debug(
            "← HTTP %s | %s %s | body=%s",
            resp.status_code,
            method,
            url,
            resp.text[:500],
        )

        # Attempt JSON decode
        try:
            payload = resp.json()
        except ValueError:
            payload = {"msg": resp.text}

        # Binance error payload has {"code": <negative int>, "msg": "..."}
        if not resp.ok:
            code = payload.get("code", resp.status_code)
            msg = payload.get("msg", resp.reason)
            logger.error("Binance API error %s: %s (HTTP %s)", code, msg, resp.status_code)
            raise BinanceAPIError(code=code, message=msg, http_status=resp.status_code)

        return payload


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _redact(d: dict) -> dict:
    """Return a copy of *d* with sensitive fields masked."""
    sensitive = {"signature", "apiSecret"}
    return {k: ("***" if k in sensitive else v) for k, v in d.items()}
