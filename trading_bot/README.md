# Binance Futures Testnet Trading Bot

A clean, production-quality Python CLI application to place orders on the
**Binance Futures Testnet (USDT-M)**. Supports MARKET, LIMIT, STOP_MARKET,
and STOP (stop-limit) orders with full logging and error handling.

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py          # Binance REST client — signing, HTTP, error handling
│   ├── orders.py          # OrderManager — high-level order placement + OrderResult
│   ├── validators.py      # Input validation (raises ValidationError)
│   └── logging_config.py  # Rotating file + console logging setup
├── cli.py                 # argparse CLI entry point
├── logs/
│   └── trading_bot.log    # Auto-created at runtime
├── README.md
└── requirements.txt
```

---

## Setup

### 1. Prerequisites

- Python 3.9 or later
- pip

### 2. Install dependencies

```bash
cd trading_bot
pip install -r requirements.txt
```

### 3. Register on Binance Futures Testnet

1. Visit <https://testnet.binancefuture.com> and create an account.
2. Go to **API Management** → **Create API Key**.
3. Note your **API Key** and **Secret Key**.

### 4. Set credentials

**Option A — Environment variables (recommended):**

```bash
export BINANCE_API_KEY="your_key_here"
export BINANCE_API_SECRET="your_secret_here"
```

On Windows (PowerShell):

```powershell
$env:BINANCE_API_KEY = "your_key_here"
$env:BINANCE_API_SECRET = "your_secret_here"
```

**Option B — CLI flags** (not recommended for production):

```bash
python cli.py --api-key YOUR_KEY --api-secret YOUR_SECRET ...
```

---

## How to Run

### MARKET order (BUY)

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

Sample output:
```
────────────────────────────────────────────────────────────
  ORDER REQUEST SUMMARY
────────────────────────────────────────────────────────────
  Symbol     : BTCUSDT
  Side       : BUY
  Type       : MARKET
  Quantity   : 0.001
────────────────────────────────────────────────────────────

✅  Order placed successfully
   Order ID       : 4221952847
   Client OID     : web_EjKXfJjMEo8Y4aKqLzB9
   Symbol         : BTCUSDT
   Side           : BUY
   Type           : MARKET
   Status         : FILLED
   Orig Qty       : 0.001
   Executed Qty   : 0.001
   Avg Price      : 62341.50000
```

---

### LIMIT order (SELL)

```bash
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 65000
```

The order will have status `NEW` until the market price reaches 65000.

---

### STOP_MARKET order (bonus — BUY when price rises above stop)

```bash
python cli.py --symbol BTCUSDT --side BUY --type STOP_MARKET \
    --quantity 0.001 --stop-price 64000
```

---

### STOP (Stop-Limit) order (bonus — SELL with trigger + limit)

```bash
python cli.py --symbol ETHUSDT --side SELL --type STOP \
    --quantity 0.01 --price 2800 --stop-price 2850
```

---

### Dry-run (validate without sending)

```bash
python cli.py --symbol BTCUSDT --side BUY --type LIMIT \
    --quantity 0.001 --price 60000 --dry-run
```

---

## CLI Reference

| Flag | Required | Description |
|---|---|---|
| `--symbol` / `-s` | ✅ | Symbol, e.g. `BTCUSDT` |
| `--side` | ✅ | `BUY` or `SELL` |
| `--type` | ✅ | `MARKET`, `LIMIT`, `STOP_MARKET`, `STOP` |
| `--quantity` / `-q` | ✅ | Base asset quantity, e.g. `0.001` |
| `--price` / `-p` | LIMIT/STOP | Limit price |
| `--stop-price` | STOP/STOP_MARKET | Stop trigger price |
| `--api-key` | ✗ | Override `BINANCE_API_KEY` |
| `--api-secret` | ✗ | Override `BINANCE_API_SECRET` |
| `--log-level` | ✗ | `DEBUG` (default) / `INFO` / `WARNING` / `ERROR` |
| `--dry-run` | ✗ | Validate + print without sending to Binance |

---

## Logging

All logs are written to `logs/trading_bot.log` (rotating, max 5 MB × 3 files).

- **Console**: INFO and above
- **File**: DEBUG and above (full request/response bodies, signatures redacted)

---

## Assumptions

1. **Testnet only.** The base URL is hardcoded to `https://testnet.binancefuture.com`. Swap `BASE_URL` in `bot/client.py` and regenerate credentials for mainnet.
2. **LIMIT orders use GTC.** `timeInForce` defaults to `GTC` (Good-Till-Cancelled); override by passing `timeInForce` in the params dict via the `OrderManager` API.
3. **No leverage management.** Testnet accounts start with default leverage (20×). Adjust via the Binance UI or the `/fapi/v1/leverage` endpoint.
4. **Quantity precision.** The bot sends quantity as-is. If Binance returns a filter error (e.g. `LOT_SIZE`), reduce the precision or round to the symbol's `stepSize`.
5. **Python ≥ 3.9 required** (uses `list[str]` type hints in return annotations).

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| Invalid CLI input | `ValidationError` printed + exit code 2 |
| Network / timeout | `NetworkError` printed + exit code 3 |
| Binance API error | `BinanceAPIError` with code + message + exit code 4 |
| Missing credentials | Clear message + exit code 1 |

All errors are also logged to `logs/trading_bot.log`.
