"""
BES - Bitget long/short bot (BTC, ETH, SOL)

Her calistirmada: sinyal uret -> pozisyon yonet -> durum raporu ver.
send_report=False ile sadece islem varsa Telegram raporu gonderilir
(Railway dongu servisi icin).
"""
import os
import sys
from datetime import datetime, timezone
from bitget_client import BitgetClient
from strategy import analyze, completed_candles
from trader import manage_symbol
from report import build_report, parse_spot_avg_costs, send_telegram

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
PRODUCT_TYPE = "USDT-FUTURES"
GRANULARITY = "5m"
GRANULARITY_MS = 5 * 60 * 1000


def main(send_report=True):
    dry_run = os.getenv("BES_DRY_RUN", "1") == "1"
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
        "dry_run": dry_run,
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
            now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
            candles = completed_candles(candles, GRANULARITY_MS, now_ms)
            if len(candles) < 60:
                raise RuntimeError(f"yetersiz kapanmış mum verisi ({len(candles)})")
            analysis = analyze(symbol, candles)
            actions = manage_symbol(
                client, symbol, PRODUCT_TYPE, analysis, positions=positions
            )
            report["symbols"].append({**analysis, "actions": actions})
        except Exception as e:  # bir sembol hata alirsa digerleri devam etsin
            report["symbols"].append({"symbol": symbol, "error": str(e), "actions": []})

    text = build_report(report)
    print(text)
    actions_present = any(
        symbol_report.get("actions") for symbol_report in report["symbols"]
    )
    if tg_token and tg_chat and (send_report or actions_present):
        try:
            send_telegram(tg_token, tg_chat, text)
        except Exception as e:
            print(f"Telegram hatasi: {e}", file=sys.stderr)
    return actions_present


if __name__ == "__main__":
    main()
