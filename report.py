"""Durum raporu: hesap + pozisyonlar + sinyaller + yapilan islemler."""
import urllib.parse

import requests


def build_report(report):
    acc = report["account"]
    lines = [
        f"   BES BOT DURUM RAPORU — {report['time']}",
        f"   Hesap: {acc['equity']:.2f} USDT | Kullanilabilir: {acc['available']:.2f} | "
        f"Acik PnL: {acc['unrealized_pnl']:+.2f} USDT",
        "",
        "   Sinyaller:",
    ]
    for s in report["symbols"]:
        if "error" in s:
            lines.append(f" {s['symbol']}: HATA - {s['error']}")
            continue
        emoji = {"long": "🟢", "short": "🔴", "hold": "⚪"}[s["signal"]]
        lines.append(
            f" {emoji} {s['symbol']}: {s['signal'].upper()} (skor {s['score']:+}) "
            f"@ {s['price']} | RSI {s['rsi']} | {s['notes']}"
        )
        for a in s.get("actions", []):
            lines.append(f" → {a}")
    return "\n".join(lines)


def send_telegram(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    response = requests.post(url, data={"chat_id": chat_id, "text": text}, timeout=15)
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API hatasi: {result.get('description', 'bilinmeyen hata')}")
