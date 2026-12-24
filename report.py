"""Bitget hesap ve işlem durumunu Telegram mesajına dönüştür."""
import json

import requests
from datetime import datetime, timezone

TELEGRAM_MAX_MESSAGE_LENGTH = 4000

# Gerçek emir hareketi üreten aksiyonlar (rapor/anlık bildirim için).
TRADE_ACTION_PREFIXES = (
    "LONG acildi",
    "SHORT acildi",
    "LONG kapatildi",
    "SHORT kapatildi",
)


def _telegram_message_chunks(text):
    remaining = text
    chunks = []
    while len(remaining) > TELEGRAM_MAX_MESSAGE_LENGTH:
        split_at = remaining.rfind("\n", 0, TELEGRAM_MAX_MESSAGE_LENGTH)
        if split_at <= 0:
            split_at = TELEGRAM_MAX_MESSAGE_LENGTH
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].lstrip("\n")
    if remaining or not chunks:
        chunks.append(remaining)
    return chunks


def parse_spot_avg_costs(raw):
    """Parse optional JSON mapping of coin symbols to average USD cost per coin."""
    if not raw:
        return {}
    try:
        values = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("BES_SPOT_AVG_COSTS JSON formatında olmalı.") from exc
    if not isinstance(values, dict):
        raise ValueError("BES_SPOT_AVG_COSTS bir coin-fiyat nesnesi olmalı.")

    costs = {}
    for coin, value in values.items():
        try:
            cost = float(value)
        except (TypeError, ValueError):
            continue
        if cost > 0:
            costs[str(coin).upper()] = cost
    return costs


def _quantity(value):
    return f"{float(value):.10g}"


def trade_action_lines(symbols):
    """Bu turdaki gerçek emir hareketlerini satır listesi olarak döndürür."""
    lines = []
    for symbol_report in symbols or []:
        for action in symbol_report.get("actions", []):
            if str(action).startswith(TRADE_ACTION_PREFIXES):
                lines.append(f" {symbol_report.get('symbol', '')}: {action}")
    return lines


def build_report(report):
    account = report["account"]
    positions = report.get("positions") or []
    positions_pnl = sum(float(position.get("unrealized_pnl", 0) or 0) for position in positions)
    if report.get("positions_error"):
        futures_pnl_line = "Açık futures PnL toplamı: alınamadı"
    else:
        futures_pnl_line = f"Açık futures PnL toplamı: {positions_pnl:+.2f} USDT"
    lines = [
        f"BES BOT DURUM RAPORU — {report['time']}",
        f"Futures emir modu: {'DRY-RUN (emir gönderilmedi)' if report.get('dry_run', True) else 'CANLI'}",
        f"UTA özsermaye: {account['equity']:.2f} USDT | "
        f"USDT Spot kullanılabilir: {account['available']:.2f} USDT | "
        f"Marjin özsermayesi: {account.get('effective_equity_usd', 0):.2f} USD",
        f"UTA açık PnL: {account['unrealized_pnl']:+.2f} USDT | {futures_pnl_line}",
    ]

    realized = report.get("realized_pnl_today")
    if realized is not None:
        lines.append(
            f"Bugün kapanan futures net PnL: {realized['net_pnl']:+.2f} USDT "
            f"({realized['closed_positions']} pozisyon; ücret/funding dahil)"
        )
    elif report.get("realized_pnl_error"):
        lines.append(f"Bugünkü gerçekleşmiş futures PnL alınamadı: {report['realized_pnl_error']}")

    if report.get("positions_error"):
        lines.append(f"Açık futures pozisyonları alınamadı: {report['positions_error']}")
    elif positions:
        lines.append("Açık futures pozisyonları:")
        for position in positions:
            mark_price = float(position.get("mark_price", 0) or 0)
            mark_text = f" | mark {mark_price:g}" if mark_price else ""
            profit_rate = float(position.get("profit_rate", 0) or 0)
            roi_text = f" | ROI {profit_rate * 100:+.2f}%" if profit_rate else ""
            lines.append(
                f" {position['symbol']} {position['side'].upper()} "
                f"{_quantity(position['size'])} @ {position['entry']:g}"
                f"{mark_text} | PnL {position['unrealized_pnl']:+.2f} USDT{roi_text}"
            )
    else:
        lines.append("Açık futures pozisyonu yok.")

    if report.get("spot_cost_error"):
        lines.append(f"Spot maliyet ayarı okunamadı: {report['spot_cost_error']}")
    assets = account.get("assets") or []
    costs = report.get("spot_avg_costs") or {}
    if assets:
        total_usd = sum(float(asset.get("usd_value", 0) or 0) for asset in assets)
        lines.append(f"Spot/UTA coin varlıkları: yaklaşık {total_usd:.2f} USD")
        ordered_assets = sorted(
            assets, key=lambda asset: float(asset.get("usd_value", 0) or 0), reverse=True
        )
        for asset in ordered_assets[:8]:
            coin = str(asset["coin"]).upper()
            balance = float(asset.get("balance", 0) or 0)
            usd_value = float(asset.get("usd_value", 0) or 0)
            detail = f" {coin}: {_quantity(balance)} ≈ {usd_value:.2f} USD"
            average_cost = costs.get(coin)
            if average_cost is not None:
                pnl = usd_value - balance * float(average_cost)
                detail += f" | Spot PnL {pnl:+.2f} USD"
            else:
                detail += " | Spot PnL için maliyet girilmedi"
            lines.append(detail)
        if len(ordered_assets) > 8:
            lines.append(f" Diğer {len(ordered_assets) - 8} coin rapor sınırı nedeniyle gösterilmedi.")
    else:
        lines.append("Spot/UTA coin bakiyesi: API yanıtında listelenen varlık yok.")

    lines.extend(["", "Sinyaller:"])
    for symbol_report in report["symbols"]:
        if "error" in symbol_report:
            lines.append(f" {symbol_report['symbol']}: HATA - {symbol_report['error']}")
            continue
        emoji = {"long": "🟢", "short": "🔴", "hold": "⚪"}[symbol_report["signal"]]
        lines.append(
            f" {emoji} {symbol_report['symbol']}: {symbol_report['signal'].upper()} "
            f"(skor {symbol_report['score']:+}) @ {symbol_report['price']} | "
            f"RSI {symbol_report['rsi']} | {symbol_report['notes']}"
        )
        for action in symbol_report.get("actions", []):
            lines.append(f" → {action}")
    return "\n".join(lines)


def build_position_report(report):
    """Sade, islem odakli rapor: acik pozisyonlar ve bugun kapananlar."""
    positions = report.get("positions") or []
    closed = report.get("closed_today") or []
    mode = "DRY-RUN (emir gönderilmedi)" if report.get("dry_run", True) else "CANLI"
    lines = [
        f"BES POZISYON RAPORU — {report['time']}",
        f"Mod: {mode}",
    ]

    if report.get("positions_error"):
        lines.append(f"Açık pozisyonlar okunamadı: {report['positions_error']}")
    if report.get("closed_error"):
        lines.append(f"Bugünün kapanan işlemleri okunamadı: {report['closed_error']}")

    open_lines = []
    for position in positions:
        entry = float(position.get("entry") or 0)
        mark = float(position.get("mark_price") or 0)
        pnl = float(position.get("unrealized_pnl") or 0)
        rate = float(position.get("profit_rate") or 0)
        emoji = "🟢" if position["side"] == "long" else "🔴"
        verb = "alındı" if position["side"] == "long" else "satıldı (short)"
        mark_text = f" | şu an {mark:g}" if mark else ""
        rate_text = f", %{rate * 100:+.2f}" if rate else ""
        open_lines.append(
            f" {emoji} {position['symbol']}: {entry:g} USDT'den {verb}"
            f"{mark_text} | henüz kapatılmadı, anlık {pnl:+.2f} USDT{rate_text}"
        )

    closed_lines = []
    for item in sorted(closed, key=lambda entry: entry.get("close_time") or 0):
        side = (item.get("side") or "").lower()
        emoji = "🟢" if side == "long" else "🔴"
        open_price = float(item.get("open_price") or 0)
        close_price = float(item.get("close_price") or 0)
        pnl = float(item.get("net_pnl") or 0)
        result = "kar" if pnl >= 0 else "zarar"
        time_text = ""
        close_time = item.get("close_time")
        if close_time:
            time_text = " " + datetime.fromtimestamp(
                close_time / 1000, timezone.utc
            ).strftime("%H:%M UTC")
        open_text = f"{open_price:g}" if open_price else "?"
        close_text = f"{close_price:g}" if close_price else "?"
        closed_lines.append(
            f" {emoji} {item.get('symbol', '')}: {open_text} → {close_text} | "
            f"{pnl:+.2f} USDT {result}{time_text}"
        )

    if open_lines:
        lines.append("Açık pozisyonlar:")
        lines.extend(open_lines)
    else:
        lines.append("Açık futures pozisyonu yok.")

    if closed_lines:
        lines.append("Bugün kapanan işlemler:")
        lines.extend(closed_lines)
        net = sum(float(item.get("net_pnl") or 0) for item in closed)
        lines.append(f"Bugün kapananlar net: {net:+.2f} USDT ({len(closed)} işlem)")

    action_lines = trade_action_lines(report.get("symbols"))
    if action_lines:
        lines.append("Bu turda bot hareketi:")
        lines.extend(action_lines)

    if not closed_lines and not action_lines:
        lines.append("Bugün kapanan işlem yok.")
    return "\n".join(lines)


def send_telegram(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for chunk in _telegram_message_chunks(text):
        response = requests.post(
            url,
            data={"chat_id": chat_id, "text": chunk},
            timeout=15,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError(
                f"Telegram API hatasi: {result.get('description', 'bilinmeyen hata')}"
            )


def get_telegram_updates(token, offset=None, timeout=0):
    params = {
        "timeout": timeout,
        "allowed_updates": json.dumps(["message"]),
    }
    if offset is not None:
        params["offset"] = offset
    response = requests.get(
        f"https://api.telegram.org/bot{token}/getUpdates",
        params=params,
        timeout=timeout + 15,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram API hatasi: {result.get('description', 'bilinmeyen hata')}"
        )
    updates = result.get("result")
    if not isinstance(updates, list):
        raise RuntimeError("Telegram API getUpdates yaniti bir liste degil.")
    return updates


SPOT_COMMANDS = [
    {"command": "help", "description": "Komutlari listeler"},
    {"command": "status", "description": "Bot durumunu gosterir"},
    {"command": "balance", "description": "Bakiye bilgisini gosterir"},
    {"command": "positions", "description": "Spot pozisyonlarini gosterir"},
    {"command": "pause", "description": "Yeni alımları durdurur"},
    {"command": "resume", "description": "Yeni alımları yeniden baslatir"},
]


def set_telegram_commands(token, commands=None):
    if commands is None:
        commands = SPOT_COMMANDS
    response = requests.post(
        f"https://api.telegram.org/bot{token}/setMyCommands",
        json={"commands": commands, "scope": {"type": "all_private_chats"}},
        timeout=15,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram API hatasi: {result.get('description', 'bilinmeyen hata')}"
        )
