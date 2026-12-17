"""
BES Spot Bot - Bitget spot'ta dip alma / kar realizasyonu (long-only).

Pozisyon durumu bes_spot_state.json dosyasinda tutulur.
"""

import json
import math
import os
import sys
from datetime import datetime, timezone

from bitget_client import BitgetClient
from report import send_telegram
from spot_strategy import analyze_spot
from spot_symbols import DEFAULT_SPOT_SYMBOLS_CSV


SYMBOLS = [
    s.strip().upper()
    for s in os.getenv("BES_SPOT_SYMBOLS", DEFAULT_SPOT_SYMBOLS_CSV).split(",")
    if s.strip()
]
STATE_FILE = os.getenv("BES_SPOT_STATE_FILE", "bes_spot_state.json")
TRADE_AMOUNT = float(os.getenv("BES_SPOT_TRADE_AMOUNT", "5"))
TP_PCT = float(os.getenv("BES_SPOT_TP_PCT", "0.02"))
SL_PCT = float(os.getenv("BES_SPOT_SL_PCT", "0.05"))
TREND_FILTER = os.getenv("BES_SPOT_TREND_FILTER", "0") == "1"
GRANULARITY = "15m"
MAX_OPEN_ALLOCATION_PCT = 0.15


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
        for position in state.values()
    )


def remaining_allocation_usd(account, state):
    allocation_limit = account_capital_usd(account) * MAX_OPEN_ALLOCATION_PCT
    return max(0.0, allocation_limit - tracked_position_value(state))


def main():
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
    lines = [
        f"BES SPOT RAPORU - {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Mod: {'DRY-RUN (simulasyon)' if dry_run else 'CANLI'} | "
        f"TP +{TP_PCT * 100:.1f}% / SL -{SL_PCT * 100:.1f}% | "
        f"Trend filtresi: {'acik' if TREND_FILTER else 'kapali'}",
    ]

    try:
        account = client.account_summary()
        usdt_available = account["available"]
        assets = account.get("assets") or []
        capital = account_capital_usd(account)
        allocation_limit = capital * MAX_OPEN_ALLOCATION_PCT
        allocated = tracked_position_value(state)
        allocation_remaining = remaining_allocation_usd(account, state)
        lines.append(
            f"Sermaye: {capital:.2f} USDT | Acik pozisyon limiti: "
            f"{allocation_limit:.2f} USDT (%{MAX_OPEN_ALLOCATION_PCT * 100:.0f}) | "
            f"Kullanilan: {allocated:.2f} USDT"
        )
        lines.append(f"Kullanilabilir USDT: {usdt_available:.2f}")
    except Exception as e:
        usdt_available = 0.0
        assets = []
        allocation_limit = 0.0
        allocation_remaining = 0.0
        lines.append(f"Hesap okunamadi: {e}")

    for symbol in SYMBOLS:
        try:
            contract = client.get_contracts(symbol, "SPOT")
            candles = client.get_candles(symbol, "SPOT", GRANULARITY, limit=250)
            if len(candles) < 60:
                raise RuntimeError(f"yetersiz mum verisi ({len(candles)})")
            sig = analyze_spot(candles, trend_filter=TREND_FILTER)
            price = sig["price"]
            pos = state.get(symbol)

            if pos:
                qty = min(float(pos.get("qty", 0)), available_base(assets, symbol))
                cost = float(pos.get("cost", 0))
                pnl_pct = price / cost - 1 if cost > 0 else 0.0
                if pnl_pct >= TP_PCT or pnl_pct <= -SL_PCT:
                    qty = floor_to_step(qty, contract["volume_place"])
                    min_qty = contract["min_trade_num"]
                    if contract.get("min_order_amount", 0) > 0:
                        min_qty = max(
                            min_qty,
                            contract["min_order_amount"] / price,
                        )
                    label = "KAR" if pnl_pct > 0 else "STOP"
                    if qty < min_qty or qty <= 0:
                        lines.append(
                            f" {symbol}: {label} sinyali ama satilacak miktar minimum "
                            f"islem boyutunun altinda ({qty:g}) - elle kontrol et"
                        )
                    else:
                        client.place_spot_order(symbol, "sell", qty)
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
                            f" {symbol}: SAT ({label} {pnl_pct * 100:+.2f}%) "
                            f"{qty:g} @ {price:g}"
                        )
                else:
                    lines.append(
                        f" {symbol}: TUT ({pnl_pct * 100:+.2f}%) @ {price:g} | "
                        f"RSI {sig['rsi']:.1f} | maliyet {cost:g}"
                    )
            elif sig["buy"]:
                min_amount = contract.get("min_order_amount", 0)
                if min_amount > 0 and TRADE_AMOUNT < min_amount:
                    lines.append(
                        f" {symbol}: AL sinyali var ama TRADE_AMOUNT ({TRADE_AMOUNT:g}) "
                        f"minimum emir tutarinin ({min_amount:g}) altinda"
                    )
                elif usdt_available < TRADE_AMOUNT:
                    lines.append(
                        f" {symbol}: AL sinyali var ama USDT yetersiz "
                        f"({usdt_available:.2f} < {TRADE_AMOUNT:g})"
                    )
                elif allocation_remaining < TRADE_AMOUNT:
                    lines.append(
                        f" {symbol}: AL sinyali var ama %15 acik pozisyon limiti "
                        f"doldu (kalan limit {allocation_remaining:.2f} USDT, "
                        f"gerekli {TRADE_AMOUNT:g} USDT)"
                    )
                else:
                    client.place_spot_order(symbol, "buy", TRADE_AMOUNT)
                    usdt_available -= TRADE_AMOUNT
                    allocation_remaining -= TRADE_AMOUNT
                    est_qty = floor_to_step(
                        TRADE_AMOUNT / price,
                        contract["volume_place"],
                    )
                    state[symbol] = {
                        "qty": est_qty,
                        "cost": price,
                        "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
                    }
                    lines.append(
                        f" {symbol}: AL (market, {TRADE_AMOUNT:g} USDT) @ {price:g} | "
                        f"RSI {sig['rsi']:.1f} asiri satim + Bollinger alt bandi"
                    )
            else:
                lines.append(
                    f" {symbol}: BEKLE @ {price:g} | RSI {sig['rsi']:.1f}"
                )
        except Exception as e:
            lines.append(f" {symbol}: HATA - {e}")

    save_state(state)
    text = "\n".join(lines)
    print(text)
    if tg_token and tg_chat:
        try:
            send_telegram(tg_token, tg_chat, text)
        except Exception as e:
            print(f"Telegram hatasi: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
