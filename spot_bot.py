"""
BES Spot Bot - yesil 15m mum girisi ve yuzde bazli iz suren stop.

Pozisyon durumu bes_spot_state.json dosyasinda tutulur.
"""

import json
import math
import os
import sys
from datetime import datetime, timezone

from bitget_client import BitgetClient
from report import get_telegram_updates, send_telegram, set_telegram_commands
from spot_strategy import analyze_spot
from spot_symbols import DEFAULT_SPOT_SYMBOLS_CSV


SYMBOLS = [
    s.strip().upper()
    for s in os.getenv("BES_SPOT_SYMBOLS", DEFAULT_SPOT_SYMBOLS_CSV).split(",")
    if s.strip()
]
STATE_FILE = os.getenv("BES_SPOT_STATE_FILE", "bes_spot_state.json")
MIN_TRADE_AMOUNT = float(os.getenv("BES_SPOT_TRADE_AMOUNT", "5"))
MIN_COIN_QUANTITY = 0.05
if MIN_TRADE_AMOUNT <= 0:
    raise ValueError("BES_SPOT_TRADE_AMOUNT must be greater than 0.")
TRAILING_STOP_PCT = float(os.getenv("BES_SPOT_TRAILING_STOP_PCT", "0.01"))
if not 0 < TRAILING_STOP_PCT < 1:
    raise ValueError("BES_SPOT_TRAILING_STOP_PCT must be between 0 and 1.")
GRANULARITY = "15m"
HIGH_CAPITAL_OPEN_ALLOCATION_PCT = 0.25
LOW_CAPITAL_THRESHOLD_USD = 50.0
BOT_CONTROL_KEY = "_bot_control"
TELEGRAM_UPDATE_ID_KEY = "_telegram_update_id"
COMMAND_HELP = (
    "BES Spot komutlari:\n"
    "/status - bot modu ve limit durumu\n"
    "/balance - UTA ozsermaye ve kullanilabilir USDT\n"
    "/positions - botun takip ettigi spot pozisyonlar\n"
    "/pause - yeni alimlari durdur (iz suren stoplar devam eder)\n"
    "/resume - yeni alimlari yeniden etkinlestir\n"
    "Komutlar botun sonraki kontrolunde islenir."
)


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)


def base_coin(symbol):
    return symbol[:-4] if symbol.endswith("USDT") else symbol


def floor_to_step(value, decimals):
    factor = 10 ** decimals
    return math.floor(value * factor + 1e-9) / factor


def available_base(assets, symbol):
    coin = base_coin(symbol)
    for asset in assets:
        if str(asset.get("coin", "")).upper() == coin:
            return float(asset.get("available", 0) or 0)
    return 0.0


def reconcile_position_quantity(position, available_balance, volume_place):
    baseline = float(position.get("base_balance_baseline", 0) or 0)
    remaining = max(0.0, float(available_balance) - baseline)
    return floor_to_step(
        min(float(position.get("qty", 0) or 0), remaining),
        volume_place,
    )


def update_trailing_stop(position, price, candle_high, trailing_pct):
    entry = float(position["cost"])
    highest = max(
        entry,
        float(position.get("highest_price", entry)),
        float(candle_high or price),
        float(price),
    )
    stop = max(
        float(position.get("stop_price", entry * (1 - trailing_pct))),
        highest * (1 - trailing_pct),
    )
    position["highest_price"] = highest
    position["stop_price"] = stop
    return stop


def account_capital_usd(account):
    assets_value = sum(
        float(asset.get("usd_value", 0) or 0)
        for asset in account.get("assets", [])
    )
    return max(
        float(account.get("equity", 0) or 0),
        float(account.get("effective_equity_usd", 0) or 0),
        assets_value,
    )


def tracked_position_value(state):
    return sum(
        float(position.get("qty", 0) or 0) * float(position.get("cost", 0) or 0)
        for position in tracked_positions(state).values()
    )


def tracked_positions(state):
    return {
        symbol: position
        for symbol, position in state.items()
        if isinstance(position, dict) and "qty" in position and "cost" in position
    }


def symbols_to_monitor(state, configured_symbols):
    positions = tracked_positions(state)
    return sorted(positions) if positions else list(configured_symbols)


def select_trade_amount(
    capital_usd,
    available_usdt,
    allocation_remaining,
    min_order_amount=0,
    price=0,
    symbol="",
    volume_place=12,
):
    capital_usd = float(capital_usd)
    if capital_usd > LOW_CAPITAL_THRESHOLD_USD and symbol in {"BTCUSDT", "ETHUSDT"}:
        return None

    target_amount = (
        capital_usd * HIGH_CAPITAL_OPEN_ALLOCATION_PCT
        if capital_usd > LOW_CAPITAL_THRESHOLD_USD
        else MIN_TRADE_AMOUNT
    )
    capacity = min(float(available_usdt), float(allocation_remaining))
    if (
        target_amount > capacity
        or target_amount < float(min_order_amount or 0)
        or price <= 0
    ):
        return None

    quantity = floor_to_step(target_amount / float(price), volume_place)
    if capital_usd < 500 and quantity < MIN_COIN_QUANTITY:
        return None
    return target_amount


def remaining_allocation_usd(account, state):
    allocation_limit = open_position_limit_usd(account)
    return max(0.0, allocation_limit - tracked_position_value(state))


def open_position_limit_usd(account):
    capital = account_capital_usd(account)
    if capital <= LOW_CAPITAL_THRESHOLD_USD:
        return capital
    return capital * HIGH_CAPITAL_OPEN_ALLOCATION_PCT


def open_position_limit_text(account):
    capital = account_capital_usd(account)
    if capital <= LOW_CAPITAL_THRESHOLD_USD:
        return f"{open_position_limit_usd(account):.2f} USDT (sermaye %{100:.0f})"
    return (
        f"{open_position_limit_usd(account):.2f} USDT "
        f"(sermaye %{HIGH_CAPITAL_OPEN_ALLOCATION_PCT * 100:.0f})"
    )


def trading_paused(state):
    return bool(state.get(BOT_CONTROL_KEY, {}).get("paused", False))


def normalize_chat_id(value):
    return str(value or "").strip()


def poll_telegram_commands(token, chat_id, state):
    try:
        previous_update_id = int(state.get(TELEGRAM_UPDATE_ID_KEY, -1))
    except (TypeError, ValueError):
        previous_update_id = -1
    offset = previous_update_id + 1 if previous_update_id >= 0 else None
    updates = get_telegram_updates(token, offset=offset)
    commands = []
    configured_chat_id = normalize_chat_id(chat_id)

    for update in updates:
        update_id = int(update["update_id"])
        state[TELEGRAM_UPDATE_ID_KEY] = max(
            update_id,
            int(state.get(TELEGRAM_UPDATE_ID_KEY, -1)),
        )
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        if (
            normalize_chat_id(chat.get("id")) != configured_chat_id
            or chat.get("type") != "private"
        ):
            continue

        text = str(message.get("text") or "").strip()
        if not text.startswith("/"):
            continue
        command = text.split(maxsplit=1)[0].split("@", 1)[0].lower()
        if command == "/pause":
            state.setdefault(BOT_CONTROL_KEY, {})["paused"] = True
        elif command == "/resume":
            state.setdefault(BOT_CONTROL_KEY, {})["paused"] = False
        commands.append(command)

    return commands


def build_command_reply(command, state, dry_run, account=None, account_error=None):
    if command == "/help":
        return COMMAND_HELP
    if command == "/pause":
        return "Yeni spot alimlari duraklatildi. Acik pozisyonlarin iz suren stoplari devam edecek."
    if command == "/resume":
        return "Yeni spot alimlari yeniden etkin. Emirler yalnizca sinyal ve risk limitleri uygunsa verilir."
    if command == "/status":
        mode = "DRY-RUN" if dry_run else "CANLI"
        paused = "duraklatildi" if trading_paused(state) else "aktif"
        lines = [
            f"Spot bot: {mode}",
            f"Yeni alimlar: {paused}",
            f"Taranan parite: {len(SYMBOLS)}",
        ]
        if account:
            capital = account_capital_usd(account)
            limit = open_position_limit_usd(account)
            allocated = tracked_position_value(state)
            lines.append(
                f"Acik pozisyon limiti: {open_position_limit_text(account)}; "
                f"kullanilan: {allocated:.2f} USDT"
            )
            lines.append(f"Kullanilabilir USDT: {account['available']:.2f}")
        elif account_error:
            lines.append(f"Hesap okunamadi: {account_error}")
        return "\n".join(lines)
    if command == "/balance":
        if not account:
            return f"Bakiye okunamadi: {account_error or 'hesap bilgisi yok'}"
        return (
            f"UTA ozsermaye: {account['equity']:.2f} USDT\n"
            f"Toplam sermaye: {account_capital_usd(account):.2f} USD\n"
            f"Kullanilabilir USDT: {account['available']:.2f}"
        )
    if command == "/positions":
        positions = [
            (symbol, position)
            for symbol, position in state.items()
            if isinstance(position, dict)
            and "qty" in position
            and "cost" in position
        ]
        if not positions:
            return "Bot tarafindan takip edilen acik spot pozisyon yok."
        lines = ["Botun takip ettigi spot pozisyonlar:"]
        for symbol, position in sorted(positions):
            qty = float(position["qty"])
            cost = float(position["cost"])
            lines.append(
                f"{symbol}: miktar {qty:.10g} | giris {cost:g} | "
                f"maliyet yaklasik {qty * cost:.2f} USDT"
            )
        return "\n".join(lines)
    return "Komut taninmadi.\n\n" + COMMAND_HELP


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
    state = load_state()
    positions = tracked_positions(state)
    symbols = symbols_to_monitor(state, SYMBOLS)
    telegram_poll_ok = False
    order_activity = False
    pending_commands = []
    lines = [
        f"BES SPOT RAPORU - {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Mod: {'DRY-RUN (simulasyon)' if dry_run else 'CANLI'} | "
        f"Yesil 15m mum girisi | min islem {MIN_TRADE_AMOUNT:g} USDT | "
        f"50 USDT ustu acik pozisyon limiti %{HIGH_CAPITAL_OPEN_ALLOCATION_PCT * 100:.0f} | "
        f"iz suren stop %{TRAILING_STOP_PCT * 100:.1f}",
    ]
    if positions:
        lines.append(
            f"Acik pozisyon takibi: {', '.join(symbols)}; yeni coin taramasi beklemede."
        )

    if tg_token and tg_chat:
        try:
            set_telegram_commands(tg_token)
        except Exception as e:
            lines.append(f"Telegram komut menusu ayarlanamadi: {e}")
        try:
            pending_commands = poll_telegram_commands(tg_token, tg_chat, state)
            telegram_poll_ok = True
        except Exception as e:
            lines.append(f"Telegram komutlari okunamadi: {e}")
    else:
        lines.append("Telegram komut kanali ayarlanmamis; yeni alimlar guvenlik icin kapali.")

    if trading_paused(state):
        lines.append("Yeni alimlar Telegram komutuyla duraklatilmis; iz suren stoplar devam eder.")

    account = None
    account_error = None
    capital = 0.0
    try:
        account = client.account_summary()
        usdt_available = account["available"]
        assets = account.get("assets") or []
        capital = account_capital_usd(account)
        allocation_limit = open_position_limit_usd(account)
        allocated = tracked_position_value(state)
        allocation_remaining = remaining_allocation_usd(account, state)
        lines.append(
            f"Sermaye: {capital:.2f} USDT | Acik pozisyon limiti: "
            f"{open_position_limit_text(account)} | "
            f"Kullanilan: {allocated:.2f} USDT"
        )
        lines.append(f"Kullanilabilir USDT: {usdt_available:.2f}")
    except Exception as e:
        usdt_available = 0.0
        assets = []
        account_error = str(e)
        allocation_limit = 0.0
        allocation_remaining = 0.0
        lines.append(f"Hesap okunamadi: {e}")

    position_opened = False
    for symbol in symbols:
        try:
            contract = client.get_contracts(symbol, "SPOT")
            pos = positions.get(symbol)

            if pos:
                if account is None:
                    lines.append(
                        f" {symbol}: hesap bakiyesi okunamadigi icin pozisyon "
                        "takibi degistirilmedi"
                    )
                    continue
                available_qty = available_base(assets, symbol)
                qty = reconcile_position_quantity(
                    pos, available_qty, contract["volume_place"]
                )
                if qty <= 0:
                    state.pop(symbol, None)
                    positions.pop(symbol, None)
                    lines.append(
                        f" {symbol}: borsada takip edilen coin kalmamis; "
                        "pozisyon kaydi temizlendi"
                    )
                    continue
                if qty < float(pos.get("qty", 0)):
                    pos["qty"] = qty

                ticker = client.get_ticker(symbol, "SPOT")
                price = ticker["last"]
                candles = client.get_candles(symbol, "SPOT", GRANULARITY, limit=1)
                if not candles:
                    raise RuntimeError("mum verisi yok")
                current_candle = candles[-1]
                opened_candle_ts = pos.get("opened_candle_ts")
                if opened_candle_ts is None:
                    pos["opened_candle_ts"] = current_candle["ts"]
                    candle_high = price
                elif opened_candle_ts == current_candle["ts"]:
                    candle_high = price
                else:
                    candle_high = current_candle["high"]
                stop_price = update_trailing_stop(
                    pos, price, candle_high, TRAILING_STOP_PCT
                )
                cost = float(pos.get("cost", 0))
                pnl_pct = price / cost - 1 if cost > 0 else 0.0
                if price <= stop_price:
                    qty = floor_to_step(qty, contract["volume_place"])
                    min_qty = contract["min_trade_num"]
                    if contract.get("min_order_amount", 0) > 0:
                        min_qty = max(
                            min_qty,
                            contract["min_order_amount"] / price,
                        )
                    if qty < min_qty or qty <= 0:
                        lines.append(
                            f" {symbol}: IZ SUREN STOP sinyali ama satilacak miktar minimum "
                            f"islem boyutunun altinda ({qty:g}) - elle kontrol et"
                        )
                    else:
                        client.place_spot_order(symbol, "sell", qty)
                        order_activity = True
                        remaining_qty = max(
                            0.0,
                            floor_to_step(
                                float(pos.get("qty", 0)) - qty,
                                contract["volume_place"],
                            ),
                        )
                        if remaining_qty > 0:
                            state[symbol]["qty"] = remaining_qty
                        else:
                            state.pop(symbol, None)
                        allocation_remaining = min(
                            allocation_limit,
                            allocation_remaining + qty * cost,
                        )
                        lines.append(
                            f" {symbol}: SAT (IZ SUREN STOP {pnl_pct * 100:+.2f}%) "
                            f"{qty:g} @ {price:g} | stop {stop_price:g}"
                        )
                else:
                    lines.append(
                        f" {symbol}: TUT ({pnl_pct * 100:+.2f}%) @ {price:g} | "
                        f"tepe {pos['highest_price']:g} | iz suren stop {stop_price:g}"
                    )
            else:
                candles = client.get_candles(symbol, "SPOT", GRANULARITY, limit=250)
                if not candles:
                    raise RuntimeError("mum verisi yok")
                sig = analyze_spot(candles)
                price = sig["price"]
                if sig["buy"] and trading_paused(state):
                    lines.append(f" {symbol}: AL sinyali var ama alimlar duraklatilmis")
                elif sig["buy"] and not telegram_poll_ok:
                    lines.append(
                        f" {symbol}: AL sinyali var ama Telegram komut kanali "
                        "dogrulanamadigi icin yeni emir gonderilmedi"
                    )
                elif sig["buy"]:
                    min_amount = contract.get("min_order_amount", 0)
                    trade_amount = select_trade_amount(
                        capital,
                        usdt_available,
                        allocation_remaining,
                        min_amount,
                        price,
                        symbol,
                        contract["volume_place"],
                    )
                    if trade_amount is None:
                        lines.append(
                            f" {symbol}: AL sinyali var ama miktar/limit kosullari uygun degil "
                            f"(kullanilabilir {usdt_available:.2f} USDT, "
                            f"acik pozisyon limiti kalani {allocation_remaining:.2f} USDT, "
                            f"minimum emir {min_amount:g} USDT, "
                            f"miktar {MIN_COIN_QUANTITY:g} coin)"
                        )
                    else:
                        client.place_spot_order(symbol, "buy", trade_amount)
                        order_activity = True
                        usdt_available -= trade_amount
                        allocation_remaining -= trade_amount
                        est_qty = floor_to_step(
                            trade_amount / price,
                            contract["volume_place"],
                        )
                        state[symbol] = {
                            "qty": est_qty,
                            "cost": price,
                            "base_balance_baseline": available_base(assets, symbol),
                            "highest_price": price,
                            "stop_price": price * (1 - TRAILING_STOP_PCT),
                            "opened_candle_ts": sig["ts"],
                            "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
                        }
                        lines.append(
                            f" {symbol}: AL (market, {trade_amount:g} USDT) @ {price:g} | "
                            "guncel 15m mum yesil"
                        )
                        position_opened = True
                else:
                    lines.append(
                        f" {symbol}: BEKLE @ {price:g} | "
                        f"15m acilis {sig['open']:g} | "
                        f"{'yesil' if sig['buy'] else 'kirmizi'} mum"
                    )
        except Exception as e:
            lines.append(f" {symbol}: HATA - {e}")
        if position_opened:
            break

    save_state(state)
    text = "\n".join(lines)
    print(text)
    if tg_token and tg_chat:
        for command in pending_commands:
            try:
                reply = build_command_reply(
                    command,
                    state,
                    dry_run,
                    account=account,
                    account_error=account_error,
                )
                send_telegram(tg_token, tg_chat, reply)
            except Exception as e:
                print(f"Telegram komut yaniti hatasi: {e}", file=sys.stderr)
        if send_report or order_activity:
            try:
                send_telegram(tg_token, tg_chat, text)
            except Exception as e:
                print(f"Telegram hatasi: {e}", file=sys.stderr)

    return bool(tracked_positions(state))


if __name__ == "__main__":
    main()
