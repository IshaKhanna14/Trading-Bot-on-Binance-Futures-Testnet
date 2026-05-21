"""
orders.py — High-level order management layer.

Wraps BinanceClient to provide clean place_* methods that:
  * accept validated params,
  * log order request summaries and response details,
  * return structured OrderResult objects.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, Optional

from .client import BinanceClient, BinanceAPIError, NetworkError
from .logging_config import get_logger
from .validators import validate_all, ValidationError

logger = get_logger("orders")


@dataclass
class OrderResult:
    """Structured representation of a submitted order response."""

    success: bool
    order_id: Optional[int] = None
    client_order_id: Optional[str] = None
    symbol: Optional[str] = None
    side: Optional[str] = None
    order_type: Optional[str] = None
    status: Optional[str] = None
    orig_qty: Optional[str] = None
    executed_qty: Optional[str] = None
    avg_price: Optional[str] = None
    price: Optional[str] = None
    time_in_force: Optional[str] = None
    error_code: Optional[int] = None
    error_message: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Convenience display helpers
    # ------------------------------------------------------------------

    def summary_lines(self) -> list[str]:
        lines: list[str] = []
        if self.success:
            lines += [
                "✅  Order placed successfully",
                f"   Order ID       : {self.order_id}",
                f"   Client OID     : {self.client_order_id}",
                f"   Symbol         : {self.symbol}",
                f"   Side           : {self.side}",
                f"   Type           : {self.order_type}",
                f"   Status         : {self.status}",
                f"   Orig Qty       : {self.orig_qty}",
                f"   Executed Qty   : {self.executed_qty}",
            ]
            if self.avg_price not in (None, "0", "0.00000000"):
                lines.append(f"   Avg Price      : {self.avg_price}")
            if self.price not in (None, "0", "0.00000000"):
                lines.append(f"   Limit Price    : {self.price}")
            if self.time_in_force:
                lines.append(f"   Time-In-Force  : {self.time_in_force}")
        else:
            lines += [
                "❌  Order failed",
                f"   Error Code     : {self.error_code}",
                f"   Error Message  : {self.error_message}",
            ]
        return lines

    def __str__(self) -> str:
        return "\n".join(self.summary_lines())


class OrderManager:
    """
    Orchestrates order placement: validate → log request → call API → log response.

    Parameters
    ----------
    client : BinanceClient
        The authenticated API client.
    """

    def __init__(self, client: BinanceClient):
        self._client = client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def place_market_order(
        self,
        symbol: str,
        side: str,
        quantity: str | float,
    ) -> OrderResult:
        """Place a MARKET order."""
        params = validate_all(symbol=symbol, side=side, order_type="MARKET", quantity=quantity)
        return self._submit(params)

    def place_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: str | float,
        price: str | float,
    ) -> OrderResult:
        """Place a LIMIT (GTC) order."""
        params = validate_all(
            symbol=symbol, side=side, order_type="LIMIT", quantity=quantity, price=price
        )
        return self._submit(params)

    def place_stop_market_order(
        self,
        symbol: str,
        side: str,
        quantity: str | float,
        stop_price: str | float,
    ) -> OrderResult:
        """Place a STOP_MARKET order (bonus order type)."""
        params = validate_all(
            symbol=symbol,
            side=side,
            order_type="STOP_MARKET",
            quantity=quantity,
            stop_price=stop_price,
        )
        return self._submit(params)

    def place_stop_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: str | float,
        price: str | float,
        stop_price: str | float,
    ) -> OrderResult:
        """Place a STOP (stop-limit) order (bonus order type)."""
        params = validate_all(
            symbol=symbol,
            side=side,
            order_type="STOP",
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )
        return self._submit(params)

    def place_order_from_dict(self, params: dict) -> OrderResult:
        """
        Generic entry-point: accepts a pre-validated params dict
        (as returned by validators.validate_all).
        """
        return self._submit(params)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _submit(self, params: dict) -> OrderResult:
        self._log_request(params)
        try:
            response = self._client.place_order(params)
            result = _parse_response(response)
            self._log_response(result)
            return result
        except ValidationError as exc:
            logger.error("Validation error: %s", exc)
            return OrderResult(success=False, error_code=-1, error_message=str(exc))
        except BinanceAPIError as exc:
            logger.error(
                "Binance API error placing order: code=%s msg=%s", exc.code, exc.message
            )
            return OrderResult(
                success=False, error_code=exc.code, error_message=exc.message
            )
        except NetworkError as exc:
            logger.error("Network error placing order: %s", exc)
            return OrderResult(success=False, error_code=-2, error_message=str(exc))

    def _log_request(self, params: dict) -> None:
        safe = {k: str(v) for k, v in params.items()}
        logger.info(
            "Submitting order | %s",
            " | ".join(f"{k}={v}" for k, v in safe.items()),
        )
        logger.debug("Full order request params: %s", json.dumps(safe, indent=2))

    def _log_response(self, result: OrderResult) -> None:
        if result.success:
            logger.info(
                "Order accepted | orderId=%s status=%s executedQty=%s",
                result.order_id,
                result.status,
                result.executed_qty,
            )
        else:
            logger.warning(
                "Order rejected | code=%s msg=%s",
                result.error_code,
                result.error_message,
            )
        logger.debug("Raw response: %s", json.dumps(result.raw, indent=2))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_response(raw: dict) -> OrderResult:
    """Map a raw Binance order response dict to an OrderResult."""
    return OrderResult(
        success=True,
        order_id=raw.get("orderId"),
        client_order_id=raw.get("clientOrderId"),
        symbol=raw.get("symbol"),
        side=raw.get("side"),
        order_type=raw.get("type"),
        status=raw.get("status"),
        orig_qty=raw.get("origQty"),
        executed_qty=raw.get("executedQty"),
        avg_price=raw.get("avgPrice"),
        price=raw.get("price"),
        time_in_force=raw.get("timeInForce"),
        raw=raw,
    )
