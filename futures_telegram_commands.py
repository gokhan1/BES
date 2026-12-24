"""Futures botu Telegram komut kanali: /bakiye /pnl /analiz /durum /yardim.

railway_futures.py bu modulu arka plan thread'i olarak calistirir.
Uzun poll ile komutlari dinler; bakiye, PnL, analiz ve tam durum raporunu
Telegram'a dondurur. Ayni token'i baska bir getUpdates tuketicisi ile
ayni anda kullanmayin (Telegram 409 Conflict dondurur).
"""

import os
import sys
import time
import traceback
from datetime import datetime, timezone

from bitget_client import BitgetClient
from main import GRANULARITY, GRANULARITY_MS, PRODUCT_TYPE, SYMBOLS
from report import build_report, get_telegram_updates, send_telegram, set_telegram_commands
from strategy import analyze, completed_candles

FUTURES_COMMANDS = [
    {"command": "bakiye", "description": "Bakiye ve kullanilabilir USDT"},
    {"command": "pnl", "description": "Acik ve bugun kapanan pozisyon PnL"},
    {"command": "analiz", "description": "Guncel sinyal ve gosterge analizi"},
    {"command": "durum", "description": "Tam bot durum raporu"},
    {"command": "yardim", "description": "Komut listesi"},
]

HELP_TEXT = (
    "BES Futures komutlari:\n"
    "/bakiye - UTA ozsermaye, kullanilabilir USDT, coin varliklari\n"
    "/pnl - acik pozisyonlarin PnL'i ve bugun kapananlar\n"
    "/analiz - guncel sinyaller ve gostergeler\n"
    "/durum - tam bot durum raporu\n"
    "/yardim - bu liste"
)

OFFSET_FILE = os.getenv("BES_FUTURES_TG_OFFSET_FILE", "bes_futures_tg_offset.txt")


def _client():
    return BitgetClient(
        api_key=os.getenv("BITGET_API_KEY", ""),
        secret=os.getenv("BITGET_SECRET", ""),
        passphrase=os.getenv("BITGET_PASSPHRASE", ""),
        dry_run=os.getenv("BES_DRY_RUN", "1") == "1",
    )


def _utc_now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def build_bakiye_text(client):
    account = client.account_summary(PRODUCT_TYPE)
    lines = [
        f"BES BAKIYE — {_utc_now_text()}",
        f"UTA ozsermaye: {account['equity']:.2f} USDT",
        f"Kullanilabilir USDT: {account['available']:.2f} USDT",
        f"Marjin ozsermayesi: {account.get('effective_equity_usd', 0):.2f} USD",
    ]
    assets = sorted(
        account.get("assets") or [],
        key=lambda asset: float(asset.get("usd_value", 0) or 0),
        reverse=True,
    )
    if assets:
        lines.append("Coin varliklari:")
        for asset in assets[:8]:
            lines.append(
                f" {str(asset['coin']).upper()}: {float(asset['balance']):.10g} "
                f"≈ {float(asset['usd_value']):.2f} USD"
            )
    else:
        lines.append("Listelenen coin varligi yok.")
    return "\n".join(lines)


def build_pnl_text(client):
    now = datetime.now(timezone.utc)
    lines = [f"BES PNL — {_utc_now_text()}"]
    try:
        positions = client.get_positions(PRODUCT_TYPE)
    except Exception as e:
        positions = []
        lines.append(f"Acik pozisyonlar okunamadi: {e}")
    if positions:
        lines.append("Acik pozisyonlar:")
        for position in positions:
            lines.append(
                f" {'🟢' if position['side'] == 'long' else '🔴'} "
                f"{position['symbol']} {position['side'].upper()} @ {position['entry']:g} | "
                f"PnL {position['unrealized_pnl']:+.2f} USDT "
                f"(ROI {float(position.get('profit_rate') or 0) * 100:+.2f}%)"
            )
        open_pnl = sum(float(p.get("unrealized_pnl", 0) or 0) for p in positions)
        lines.append(f"Acik PnL toplami: {open_pnl:+.2f} USDT")
    else:
        lines.append("Acik futures pozisyonu yok.")
    try:
        closed = client.get_today_closed_positions(PRODUCT_TYPE, now)
    except Exception as e:
        closed = []
        lines.append(f"Bugun kapananlar okunamadi: {e}")
    if closed:
        lines.append("Bugun kapanan islemler:")
        for item in closed:
            pnl = float(item.get("net_pnl") or 0)
            result = "kar" if pnl >= 0 else "zarar"
            lines.append(
                f" {item.get('symbol', '')} {(item.get('side') or '').upper()} "
                f"{float(item.get('open_price') or 0):g} → "
                f"{float(item.get('close_price') or 0):g} | {pnl:+.2f} USDT {result}"
            )
        net = sum(float(item.get("net_pnl") or 0) for item in closed)
        lines.append(f"Bugun kapananlar net: {net:+.2f} USDT ({len(closed)} islem)")
    else:
        lines.append("Bugun kapanan futures islemi yok.")
    return "\n".join(lines)


def build_analiz_text(client):
    lines = [f"BES ANALIZ — {_utc_now_text()}", "Sinyaller:"]
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    for symbol in SYMBOLS:
        try:
            candles = client.get_candles(symbol, PRODUCT_TYPE, GRANULARITY, limit=250)
            candles = completed_candles(candles, GRANULARITY_MS, now_ms)
            if len(candles) < 60:
                raise RuntimeError(f"yetersiz kapanmis mum verisi ({len(candles)})")
            a = analyze(symbol, candles)
            emoji = {"long": "🟢", "short": "🔴", "hold": "⚪"}[a["signal"]]
            lines.append(
                f" {emoji} {symbol}: {a['signal'].upper()} (skor {a['score']:+}) "
                f"@ {a['price']} | RSI {a['rsi']} | {a['notes']}"
            )
        except Exception as e:
            lines.append(f" {symbol}: HATA - {e}")
    return "\n".join(lines)


def build_durum_text(client):
    report = {
        "time": _utc_now_text(),
        "dry_run": os.getenv("BES_DRY_RUN", "1") == "1",
        "account": client.account_summary(PRODUCT_TYPE),
        "symbols": [],
    }
    try:
        report["positions"] = client.get_positions(PRODUCT_TYPE)
    except Exception as e:
        report["positions"] = []
        report["positions_error"] = str(e)
    try:
        closed = client.get_today_closed_positions(PRODUCT_TYPE)
        report["realized_pnl_today"] = {
            "net_pnl": sum(float(item["net_pnl"]) for item in closed),
            "closed_positions": len(closed),
        }
    except Exception as e:
        report["realized_pnl_error"] = str(e)
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    for symbol in SYMBOLS:
        try:
            candles = client.get_candles(symbol, PRODUCT_TYPE, GRANULARITY, limit=250)
            candles = completed_candles(candles, GRANULARITY_MS, now_ms)
            if len(candles) < 60:
                raise RuntimeError(f"yetersiz kapanmis mum verisi ({len(candles)})")
            a = analyze(symbol, candles)
            report["symbols"].append({**a, "actions": []})
        except Exception as e:
            report["symbols"].append({"symbol": symbol, "error": str(e), "actions": []})
    return build_report(report)


def build_command_reply(command, client):
    if command in {"/yardim", "/help", "/start"}:
        return HELP_TEXT
    if command == "/bakiye":
        return build_bakiye_text(client)
    if command == "/pnl":
        return build_pnl_text(client)
    if command == "/analiz":
        return build_analiz_text(client)
    if command == "/durum":
        return build_durum_text(client)
    return None


def _load_offset():
    try:
        with open(OFFSET_FILE, "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def _save_offset(offset):
    try:
        with open(OFFSET_FILE, "w", encoding="utf-8") as f:
            f.write(str(offset))
    except OSError:
        pass


def poll_forever():
    token = os.getenv("TELEGRAM_FUTURES_BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_FUTURES_CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("Futures Telegram komut servisi kapali: token/chat id eksik.", flush=True)
        return
    try:
        set_telegram_commands(token, FUTURES_COMMANDS)
    except Exception as e:
        print(f"Telegram komut menusu ayarlanamadi: {e}", file=sys.stderr, flush=True)
    print("Futures Telegram komut servisi basladi.", flush=True)
    client = _client()
    offset = _load_offset()
    while True:
        try:
            updates = get_telegram_updates(token, offset=offset, timeout=25)
        except Exception as e:
            print(f"Telegram getUpdates hatasi: {e}", file=sys.stderr, flush=True)
            time.sleep(5)
            continue
        for update in updates:
            try:
                offset = int(update["update_id"]) + 1
            except (KeyError, TypeError, ValueError):
                continue
            _save_offset(offset)
            message = update.get("message") or {}
            chat = message.get("chat") or {}
            if (
                str(chat.get("id") or "") != str(chat_id).strip()
                or chat.get("type") != "private"
            ):
                continue
            text = str(message.get("text") or "").strip()
            if not text.startswith("/"):
                continue
            command = text.split(maxsplit=1)[0].split("@", 1)[0].lower()
            try:
                reply = build_command_reply(command, client)
            except Exception:
                traceback.print_exc()
                reply = f"Komut islenirken hata olustu: {command}"
            if reply is None:
                reply = "Komut taninmadi.\n\n" + HELP_TEXT
            try:
                send_telegram(token, chat_id, reply)
            except Exception as e:
                print(f"Telegram yanit hatasi: {e}", file=sys.stderr, flush=True)
