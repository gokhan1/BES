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


def manage_symbol(client, symbol, product_type, analysis):
    actions = []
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
    if qty < contract["min_trade_num"]:
        actions.append("Risk miktari minimum islem boyutunun altinda, islem atlandi")
        return actions
    qty = round(qty, contract["volume_place"])
    sl = round(price - stop_dist, contract["price_place"]) if signal == "long" \
        else round(price + stop_dist, contract["price_place"])
    tp = round(price + TP_ATR_MULT * atr, contract["price_place"]) if signal == "long" \
        else round(price - TP_ATR_MULT * atr, contract["price_place"])
    client.set_leverage(symbol, product_type, LEVERAGE)
    side = "buy" if signal == "long" else "sell"
    client.place_order(symbol, product_type, side, "open", qty, sl=sl, tp=tp)
    actions.append(
        f"{signal.upper()} acildi: {qty} adet @ {price}, SL {sl}, TP {tp}, "
        f"risk {risk_usdt:.2f} USDT ({RISK_PCT*100:.0f}%), kaldıraç {LEVERAGE}x"
    )
    return actions
