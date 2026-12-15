"""Pozisyon yonetimi: 10x kaldıraç, işlem başı %3 risk, ATR stop/hedef."""
import math

LEVERAGE = 10
RISK_PCT = 0.03
SL_ATR_MULT = 1.5
TP_ATR_MULT = 2.5
MAX_NOTIONAL_MULT = LEVERAGE  # toplam pozisyon büyüklüğü üst sınırı: equity * 10


def _round_step(value, step):
    if step <= 0:
        return value
    return math.floor(value / step) * step


def _round_up_step(value, step):
    if step <= 0:
        return value
    return math.ceil(value / step - 1e-12) * step


def manage_symbol(client, symbol, product_type, analysis, positions=None):
    actions = []
    if positions is None:
        positions = client.get_positions(product_type)
    pos = next((p for p in positions if p["symbol"] == symbol), None)
    if analysis.get("error"):
        return []
    price = analysis["price"]
    atr = analysis["atr"]
    signal = analysis["signal"]
    contract = client.get_contracts(symbol, product_type)
    account = client.account_summary(product_type)
    equity = account["equity"]

    # --- mevcut pozisyon yonetimi ---
    if pos:
        if pos["side"] == "long" and signal == "short":
            client.place_order(symbol, product_type, "sell", "close", pos["available"])
            actions.append(f"LONG kapatildi ({pos['unrealized_pnl']:+.2f} USDT)")
            pos = None
        elif pos["side"] == "short" and signal == "long":
            client.place_order(symbol, product_type, "buy", "close", pos["available"])
            actions.append(f"SHORT kapatildi ({pos['unrealized_pnl']:+.2f} USDT)")
            pos = None
        else:
            actions.append(f"Pozisyon korundu: {pos['side']} {pos['size']} @ {pos['entry']}")
            return actions

    # --- yeni pozisyon ---
    if signal == "hold" or equity <= 0:
        if signal == "hold":
            actions.append(f"Sinyal yok (skor {analysis['score']})")
        return actions
    risk_usdt = equity * RISK_PCT
    stop_dist = SL_ATR_MULT * atr
    if stop_dist <= 0:
        return actions
    qty = risk_usdt / stop_dist
    notional = qty * price
    max_notional = equity * MAX_NOTIONAL_MULT
    if notional > max_notional:
        qty = max_notional / price

    qty = _round_step(qty, contract["size_multiplier"])
    min_qty = contract["min_trade_num"]
    if price > 0 and contract.get("min_order_amount", 0) > 0:
        min_qty = max(min_qty, contract["min_order_amount"] / price)
    if qty < min_qty:
        actions.append("Risk miktari minimum islem boyutunun altinda, islem atlandi")
        return actions
    qty = round(qty, contract["volume_place"])
    price_step = contract.get("price_multiplier") or 10 ** (-contract["price_place"])
    sl_raw = price - stop_dist if signal == "long" else price + stop_dist
    tp_raw = price + TP_ATR_MULT * atr if signal == "long" else price - TP_ATR_MULT * atr
    if signal == "long":
        sl = _round_step(sl_raw, price_step)
        tp = _round_up_step(tp_raw, price_step)
    else:
        sl = _round_up_step(sl_raw, price_step)
        tp = _round_step(tp_raw, price_step)
    sl = round(sl, contract["price_place"])
    tp = round(tp, contract["price_place"])
    if not client.dry_run:
        client.set_leverage(symbol, product_type, LEVERAGE)
    side = "buy" if signal == "long" else "sell"
    client.place_order(symbol, product_type, side, "open", qty, sl=sl, tp=tp)
    actions.append(
        f"{signal.upper()} acildi: {qty} adet @ {price}, SL {sl}, TP {tp}, "
        f"risk {risk_usdt:.2f} USDT ({RISK_PCT*100:.0f}%), kaldıraç {LEVERAGE}x"
    )
    return actions
