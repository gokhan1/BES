"""
BES - Bitget long/short bot (BTC, ETH, SOL)

Her calistirmada: sinyal uret -> pozisyon yonet -> durum raporu ver.
"""
import os
import sys
from datetime import datetime, timezone
from bitget_client import BitgetClient
from strategy import analyze
from trader import manage_symbol
from report import build_report, send_telegram

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
PRODUCT_TYPE = "usdt-futures"
GRANULARITY = "15m"


def main():
    dry_run = os.getenv("BES_DRY_RUN", "0") == "1"
    client = BitgetClient(
        api_key=os.getenv("BITGET_API_KEY", ""),
        secret=os.getenv("BITGET_SECRET", ""),
        passphrase=os.getenv("BITGET_PASSPHRASE", ""),
        dry_run=dry_run,
    )
    report = {
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "account": client.account_summary(PRODUCT_TYPE),
        "symbols": [],
    }
    for symbol in SYMBOLS:
        try:
            candles = client.get_candles(symbol, PRODUCT_TYPE, GRANULARITY, limit=250)
            if len(candles) < 210:
                raise RuntimeError(f"yetersiz mum verisi ({len(candles)})")
            analysis = analyze(symbol, candles)
            actions = manage_symbol(client, symbol, PRODUCT_TYPE, analysis)
            report["symbols"].append({**analysis, "actions": actions})
        except Exception as e:  # bir sembol hata alirsa digerleri devam etsin
            report["symbols"].append({"symbol": symbol, "error": str(e), "actions": []})

    text = build_report(report)
    print(text)
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN")
    tg_chat = os.getenv("TELEGRAM_CHAT_ID")
    if tg_token and tg_chat:
        try:
            send_telegram(tg_token, tg_chat, text)
        except Exception as e:
            print(f"Telegram hatasi: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
