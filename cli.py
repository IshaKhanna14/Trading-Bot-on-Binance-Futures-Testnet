#!/usr/bin/env python3
"""
cli.py — Command-line entry point for the Binance Futures Testnet trading bot.

Usage examples
--------------
# Market BUY
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

# Limit SELL
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 100000

# Stop-Market BUY (bonus order type)
python cli.py --symbol BTCUSDT --side BUY --type STOP_MARKET --quantity 0.001 --stop-price 58000

# Stop-Limit SELL (bonus order type)
python cli.py --symbol ETHUSDT --side SELL --type STOP --quantity 0.01 --price 2800 --stop-price 2850

Environment variables (preferred over flags for secrets)
--------------------------------------------------------
BINANCE_API_KEY      your testnet API key
BINANCE_API_SECRET   your testnet API secret
"""

from __future__ import annotations

import argparse
import os
import sys

from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.logging_config import setup_logging, get_logger
from bot.orders import OrderManager
from bot.validators import validate_all, ValidationError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_credentials(args: argparse.Namespace) -> tuple[str, str]:
    """
    Return (api_key, api_secret).
    CLI flags take precedence; falls back to environment variables.
    """
    api_key = args.api_key or os.getenv("BINANCE_API_KEY", "")
    api_secret = args.api_secret or os.getenv("BINANCE_API_SECRET", "")
    if not api_key or not api_secret:
        print(
            "❌  API credentials missing.\n"
            "    Set BINANCE_API_KEY / BINANCE_API_SECRET or use --api-key / --api-secret.",
            file=sys.stderr,
        )
        sys.exit(1)
    return api_key, api_secret


def _print_separator(char: str = "─", width: int = 60) -> None:
    print(char * width)


def _print_request_summary(args: argparse.Namespace) -> None:
    _print_separator()
    print("  ORDER REQUEST SUMMARY")
    _print_separator()
    print(f"  Symbol     : {args.symbol.upper()}")
    print(f"  Side       : {args.side.upper()}")
    print(f"  Type       : {args.type.upper()}")
    print(f"  Quantity   : {args.quantity}")
    if args.price is not None:
        print(f"  Price      : {args.price}")
    if args.stop_price is not None:
        print(f"  Stop Price : {args.stop_price}")
    _print_separator()


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description=(
            "Binance Futures Testnet Trading Bot\n"
            "Supports MARKET, LIMIT, STOP_MARKET, and STOP (stop-limit) orders."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    # --- Order parameters ---
    order_group = parser.add_argument_group("Order parameters")
    order_group.add_argument(
        "-s", "--symbol",
        required=True,
        help="Trading pair symbol, e.g. BTCUSDT",
    )
    order_group.add_argument(
        "--side",
        required=True,
        choices=["BUY", "SELL", "buy", "sell"],
        help="Order side: BUY or SELL",
    )
    order_group.add_argument(
        "--type",
        required=True,
        dest="type",
        choices=["MARKET", "LIMIT", "STOP_MARKET", "STOP",
                 "market", "limit", "stop_market", "stop"],
        help="Order type: MARKET | LIMIT | STOP_MARKET | STOP",
    )
    order_group.add_argument(
        "-q", "--quantity",
        required=True,
        type=str,
        help="Order quantity (base asset amount, e.g. 0.001 for BTC)",
    )
    order_group.add_argument(
        "-p", "--price",
        type=str,
        default=None,
        help="Limit price (required for LIMIT and STOP orders)",
    )
    order_group.add_argument(
        "--stop-price",
        type=str,
        default=None,
        dest="stop_price",
        help="Stop trigger price (required for STOP_MARKET and STOP orders)",
    )

    # --- Auth ---
    auth_group = parser.add_argument_group(
        "Authentication (prefer environment variables)"
    )
    auth_group.add_argument(
        "--api-key",
        default=None,
        help="Binance testnet API key (or set BINANCE_API_KEY env var)",
    )
    auth_group.add_argument(
        "--api-secret",
        default=None,
        help="Binance testnet API secret (or set BINANCE_API_SECRET env var)",
    )

    # --- Misc ---
    parser.add_argument(
        "--log-level",
        default="DEBUG",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: DEBUG → logs/trading_bot.log)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate inputs and print the request summary without sending to Binance",
    )

    return parser


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # Boot logging
    setup_logging(args.log_level)
    logger = get_logger("cli")

    logger.info("=== Trading Bot started ===")
    logger.debug("CLI args: %s", vars(args))

    # --- Validate inputs first (gives user early feedback) ---
    try:
        clean_params = validate_all(
            symbol=args.symbol,
            side=args.side,
            order_type=args.type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
        )
    except ValidationError as exc:
        print(f"\n❌  Input validation failed: {exc}", file=sys.stderr)
        logger.error("Validation failed: %s", exc)
        sys.exit(2)

    # --- Print request summary ---
    _print_request_summary(args)

    if args.dry_run:
        print("\n⚠️   DRY RUN — no order sent to Binance.")
        print("    Validated params:", clean_params)
        logger.info("Dry-run mode: order NOT sent.")
        sys.exit(0)

    # --- Build client ---
    api_key, api_secret = _get_credentials(args)
    client = BinanceClient(api_key=api_key, api_secret=api_secret)

    # --- Verify connectivity ---
    try:
        server_time = client.get_server_time()
        logger.debug("Server time: %s", server_time)
    except NetworkError as exc:
        print(f"\n❌  Cannot reach Binance testnet: {exc}", file=sys.stderr)
        logger.error("Connectivity check failed: %s", exc)
        sys.exit(3)
    except BinanceAPIError as exc:
        print(f"\n❌  Binance API error during connectivity check: {exc}", file=sys.stderr)
        logger.error("API error during ping: %s", exc)
        sys.exit(3)

    # --- Place the order ---
    manager = OrderManager(client)
    result = manager.place_order_from_dict(clean_params)

    # --- Print result ---
    print()
    print("\n".join(result.summary_lines()))
    _print_separator()
    print()

    if result.success:
        logger.info("=== Trading Bot finished — ORDER PLACED ===")
        sys.exit(0)
    else:
        logger.warning("=== Trading Bot finished — ORDER FAILED ===")
        sys.exit(4)


if __name__ == "__main__":
    main()
