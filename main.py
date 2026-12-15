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
from report import build_report, parse_spot_avg_costs, send_telegram

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
PRODUCT_TYPE = "USDT-FUTURES"
GRANULARITY = "15m"


def main():
    dry_run = os.getenv("BES_DRY_RUN", "0") == "1"
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN")
    tg_chat = os.getenv("TELEGRAM_CHAT_ID")
    client = BitgetClient(
        api_key=os.getenv("BITGET_API_KEY", ""),
        secret=os.getenv("BITGET_SECRET", ""),
        passphrase=os.getenv("BITGET_PASSPHRASE", ""),
        dry_run=dry_run,
    )
    try:
        account = client.account_summary(PRODUCT_TYPE)
    except Exception as e:
        error_text = (
            "BES BOT BAŞLANGIÇ HATASI\n"
            f"Bitget hesap doğrulaması başarısız: {e}\n"
            "BITGET_API_KEY, BITGET_SECRET ve BITGET_PASSPHRASE değerlerini "
            "aynı etkin Bitget API kaydından kontrol et."
        )
        print(error_text, file=sys.stderr)
        if tg_token and tg_chat:
            try:
                send_telegram(tg_token, tg_chat, error_text)
            except Exception as telegram_error:
                print(f"Telegram hatasi: {telegram_error}", file=sys.stderr)
        raise

    report = {
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "account": account,
        "symbols": [],
    }
    try:
        positions = client.get_positions(PRODUCT_TYPE)
        report["positions"] = positions
    except Exception as e:
        # Rapor hatası botun sembol bazlı güvenli hata yakalamasını engellemesin.
        positions = None
        report["positions_error"] = str(e)
    try:
        report["realized_pnl_today"] = client.get_today_realized_pnl(PRODUCT_TYPE)
    except Exception as e:
        report["realized_pnl_error"] = str(e)
    try:
        report["spot_avg_costs"] = parse_spot_avg_costs(
            os.getenv("BES_SPOT_AVG_COSTS", "")
        )
    except ValueError as e:
        report["spot_avg_costs"] = {}
        report["spot_cost_error"] = str(e)

    for symbol in SYMBOLS:
        try:
            candles = client.get_candles(symbol, PRODUCT_TYPE, GRANULARITY, limit=250)
            if len(candles) < 210:
                raise RuntimeError(f"yetersiz mum verisi ({len(candles)})")
            analysis = analyze(symbol, candles)
            actions = manage_symbol(
                client, symbol, PRODUCT_TYPE, analysis, positions=positions
            )
            report["symbols"].append({**analysis, "actions": actions})
        except Exception as e:  # bir sembol hata alirsa digerleri devam etsin
            report["symbols"].append({"symbol": symbol, "error": str(e), "actions": []})

    text = build_report(report)
    print(text)
    if tg_token and tg_chat:
        try:
            send_telegram(tg_token, tg_chat, text)
        except Exception as e:
            print(f"Telegram hatasi: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
