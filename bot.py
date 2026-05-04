import os
import time
import logging
from typing import Dict

import requests


# =====================
# CONFIG
# =====================

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

SYMBOLS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SONIC": "sonic",
    "AVAX": "avalanche-2",
}

VS_CURRENCY = "usd"

# 0.0025 = 0.25%
THRESHOLD = 0.0025

# Check every 30 seconds
POLL_INTERVAL = 30


# =====================
# LOGGING
# =====================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


# =====================
# VALIDATION
# =====================

def validate_config() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Missing BOT_TOKEN environment variable.")

    if not CHAT_ID:
        raise RuntimeError("Missing CHAT_ID environment variable.")


# =====================
# TELEGRAM
# =====================

def send_telegram(message: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
        },
        timeout=10,
    )

    response.raise_for_status()


# =====================
# PRICE FETCHING
# =====================

def get_prices() -> Dict[str, float]:
    ids = ",".join(SYMBOLS.values())

    url = "https://api.coingecko.com/api/v3/simple/price"

    params = {
        "ids": ids,
        "vs_currencies": VS_CURRENCY,
    }

    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()

    data = response.json()
    prices: Dict[str, float] = {}

    for symbol, coin_id in SYMBOLS.items():
        if coin_id not in data:
            logging.warning("Missing CoinGecko data for %s (%s)", symbol, coin_id)
            continue

        if VS_CURRENCY not in data[coin_id]:
            logging.warning("Missing %s price for %s", VS_CURRENCY.upper(), symbol)
            continue

        prices[symbol] = float(data[coin_id][VS_CURRENCY])

    return prices


# =====================
# FORMATTERS
# =====================

def format_price(price: float) -> str:
    if price >= 1000:
        return f"{price:,.2f}"

    if price >= 1:
        return f"{price:,.4f}"

    return f"{price:.6f}"


def format_alert(symbol: str, old_price: float, new_price: float, change: float) -> str:
    emoji = "🟢" if change > 0 else "🔴"
    sign = "+" if change > 0 else ""

    return (
        f"{emoji} {symbol}\n"
        f"{format_price(old_price)} --> {format_price(new_price)}\n"
        f"{sign}{change * 100:.2f}%"
    )


# =====================
# MAIN LOOP
# =====================

def main() -> None:
    validate_config()

    logging.info("Crypto alert bot starting...")
    logging.info("Tracking symbols: %s", ", ".join(SYMBOLS.keys()))
    logging.info("Threshold: %.2f%%", THRESHOLD * 100)
    logging.info("Poll interval: %s seconds", POLL_INTERVAL)

    last_prices: Dict[str, float] = {}

    while True:
        try:
            current_prices = get_prices()

            if not last_prices:
                last_prices.update(current_prices)
                logging.info("Initial prices loaded: %s", last_prices)
                send_telegram("✅ Crypto bot started")
                time.sleep(POLL_INTERVAL)
                continue

            for symbol, new_price in current_prices.items():
                old_price = last_prices.get(symbol)

                if old_price is None:
                    last_prices[symbol] = new_price
                    continue

                if old_price == 0:
                    logging.warning("Old price for %s is zero, skipping.", symbol)
                    last_prices[symbol] = new_price
                    continue

                change = (new_price - old_price) / old_price

                logging.info(
                    "%s: %s --> %s | %+0.4f%%",
                    symbol,
                    format_price(old_price),
                    format_price(new_price),
                    change * 100,
                )

                if abs(change) >= THRESHOLD:
                    message = format_alert(symbol, old_price, new_price, change)
                    send_telegram(message)
                    logging.info("Alert sent for %s", symbol)

                last_prices[symbol] = new_price

        except requests.exceptions.HTTPError as e:
            logging.exception("HTTP error: %s", e)

        except requests.exceptions.RequestException as e:
            logging.exception("Network/API error: %s", e)

        except Exception as e:
            logging.exception("Unexpected error: %s", e)

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
