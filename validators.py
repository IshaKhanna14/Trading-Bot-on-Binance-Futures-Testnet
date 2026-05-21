"""
validators.py — Input validation for order parameters.
Raises ValueError with a descriptive message on bad input.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET", "STOP"}


class ValidationError(ValueError):
    """Raised when order input fails validation."""


def validate_symbol(symbol: str) -> str:
    """
    Symbols must be non-empty uppercase strings, e.g. 'BTCUSDT'.
    Returns the normalised symbol.
    """
    if not symbol or not isinstance(symbol, str):
        raise ValidationError("Symbol must be a non-empty string.")
    normalised = symbol.strip().upper()
    if len(normalised) < 3:
        raise ValidationError(f"Symbol '{normalised}' is too short.")
    return normalised


def validate_side(side: str) -> str:
    """Accept 'BUY' or 'SELL' (case-insensitive)."""
    normalised = side.strip().upper()
    if normalised not in VALID_SIDES:
        raise ValidationError(
            f"Side must be one of {sorted(VALID_SIDES)}, got '{side}'."
        )
    return normalised


def validate_order_type(order_type: str) -> str:
    """Accept supported order types (case-insensitive)."""
    normalised = order_type.strip().upper()
    if normalised not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Order type must be one of {sorted(VALID_ORDER_TYPES)}, got '{order_type}'."
        )
    return normalised


def validate_quantity(quantity: str | float) -> Decimal:
    """
    Quantity must be a positive number.
    Returns a Decimal for precise arithmetic.
    """
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValidationError(f"Quantity '{quantity}' is not a valid number.")
    if qty <= 0:
        raise ValidationError(f"Quantity must be > 0, got {qty}.")
    return qty


def validate_price(price: str | float | None, order_type: str) -> Optional[Decimal]:
    """
    - LIMIT / STOP orders require a positive price.
    - MARKET / STOP_MARKET orders must NOT supply a price.
    Returns a Decimal or None.
    """
    order_type = order_type.strip().upper()

    if order_type in ("LIMIT", "STOP"):
        if price is None:
            raise ValidationError(f"A price is required for {order_type} orders.")
        try:
            p = Decimal(str(price))
        except InvalidOperation:
            raise ValidationError(f"Price '{price}' is not a valid number.")
        if p <= 0:
            raise ValidationError(f"Price must be > 0, got {p}.")
        return p

    # MARKET / STOP_MARKET
    if price is not None:
        raise ValidationError(
            f"Price must NOT be provided for {order_type} orders."
        )
    return None


def validate_stop_price(stop_price: str | float | None, order_type: str) -> Optional[Decimal]:
    """Stop price is required for STOP and STOP_MARKET orders."""
    order_type = order_type.strip().upper()
    if order_type in ("STOP", "STOP_MARKET"):
        if stop_price is None:
            raise ValidationError(f"A stop_price is required for {order_type} orders.")
        try:
            sp = Decimal(str(stop_price))
        except InvalidOperation:
            raise ValidationError(f"stop_price '{stop_price}' is not a valid number.")
        if sp <= 0:
            raise ValidationError(f"stop_price must be > 0, got {sp}.")
        return sp
    return None


def validate_all(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: str | float | None = None,
    stop_price: str | float | None = None,
) -> dict:
    """
    Run all validators and return a clean params dict ready for the API.
    """
    clean_symbol = validate_symbol(symbol)
    clean_side = validate_side(side)
    clean_type = validate_order_type(order_type)
    clean_qty = validate_quantity(quantity)
    clean_price = validate_price(price, clean_type)
    clean_stop = validate_stop_price(stop_price, clean_type)

    params: dict = {
        "symbol": clean_symbol,
        "side": clean_side,
        "type": clean_type,
        "quantity": clean_qty,
    }
    if clean_price is not None:
        params["price"] = clean_price
    if clean_stop is not None:
        params["stopPrice"] = clean_stop

    return params
