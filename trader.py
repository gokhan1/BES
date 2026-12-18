"""Futures pozisyon yonetimi: 25x kaldirac, sabit teminat ve ATR stop/hedef."""
import math
import os

LEVERAGE = 25
MARGIN_PER_TRADE_USDT = 5.0
MAX_OPEN_POSITIONS = 3
MAX_TOTAL_MARGIN_USDT = 15.0
TRAILING_STOP_PCT = float(os.getenv("BES_FUTURES_TRAILING_STOP_PCT", "0.01"))
if not 0 < TRAILING_STOP_PCT < 1:
    raise ValueError("BES_FUTURES_TRAILING_STOP_PCT must be between 0 and 1.")
SL_ATR_MULT = 1.5
TP_ATR_MULT = 2.5


def _closing_side(position_side):
    return "sell" if position_side == "long" else "buy"


def _matching_trailing_orders(orders, position):
    side = _closing_side(position["side"])
    return [
        order for order in orders
        if order.get("side") == side
        and order.get("posSide") in (None, "", "net", position["side"])
    ]


def _trailing_order_matches_strategy(order, position, price_step):
    params = order.get("trailingStopParams") or {}
    if isinstance(params, list):
        params = params[0] if params else {}
    if not isinstance(params, dict):
        return False
    try:
        variance = float(params.get("trailVariance", 0))
        activation_price = float(params.get("activationPrice", 0))
        qty = float(order.get("qty", 0) or 0)
    except (TypeError, ValueError):
        return False
    return (
        order.get("type") == "trailing_stop"
        and params.get("trailType") == "ratio"
        and abs(variance - TRAILING_STOP_PCT) < 1e-8
        and abs(
            activation_price
            - float(position.get("entry") or position.get("mark_price") or 0)
        ) <= price_step
        and abs(qty - float(position["size"])) < 1e-10
    )


def _cancel_trailing_orders(client, orders):
    for order in orders:
        order_id = order.get("orderId")
        if not order_id:
            raise RuntimeError("Bitget trailing stop is missing orderId; cannot safely replace it.")
        client.cancel_strategy_order(order_id)


def _ensure_trailing_stop(client, symbol, product_type, position, contract):
    orders = client.get_trailing_orders(symbol, product_type)
    matching = _matching_trailing_orders(orders, position)
    size = float(position["size"])
    price_step = contract.get("price_multiplier") or 10 ** (-contract["price_place"])
    if (
        len(matching) == 1
        and _trailing_order_matches_strategy(matching[0], position, price_step)
    ):
        return False

    activation_price = float(position.get("entry") or position["mark_price"])
    activation_price = round(activation_price, contract["price_place"])
    client.place_trailing_stop(
        symbol,
        product_type,
        _closing_side(position["side"]),
        size,
        activation_price,
        TRAILING_STOP_PCT,
    )
    _cancel_trailing_orders(client, matching)
    return True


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
            positions = [position for position in positions if position["symbol"] != symbol]
            pos = None
        elif pos["side"] == "short" and signal == "long":
            client.place_order(symbol, product_type, "buy", "close", pos["available"])
            actions.append(f"SHORT kapatildi ({pos['unrealized_pnl']:+.2f} USDT)")
            positions = [position for position in positions if position["symbol"] != symbol]
            pos = None
        else:
            if _ensure_trailing_stop(client, symbol, product_type, pos, contract):
                actions.append(f"{pos['side'].upper()} icin %1 iz suren stop etkinlestirildi")
            actions.append(f"Pozisyon korundu: {pos['side']} {pos['size']} @ {pos['entry']}")
            return actions

    stale_trailing_orders = client.get_trailing_orders(symbol, product_type)
    if stale_trailing_orders:
        _cancel_trailing_orders(client, stale_trailing_orders)
        actions.append("Pozisyonu olmayan sembolun eski iz suren stop emri temizlendi")

    # --- yeni pozisyon ---
    if signal == "hold" or equity <= 0:
        if signal == "hold":
            actions.append(f"Sinyal yok (skor {analysis['score']})")
        return actions
    available = account.get("available", 0)
    if available < MARGIN_PER_TRADE_USDT:
        actions.append("Kullanilabilir USDT, 5 USDT teminat icin yetersiz; islem atlandi")
        return actions
    used_margin = 0.0
    for position in positions:
        position_leverage = float(position.get("leverage") or 1)
        position_price = float(position.get("mark_price") or position.get("entry") or 0)
        used_margin += position["size"] * position_price / max(position_leverage, 1)
    if len(positions) >= MAX_OPEN_POSITIONS:
        actions.append("Maksimum 3 acik futures pozisyonuna ulasildi; islem atlandi")
        return actions
    if used_margin + MARGIN_PER_TRADE_USDT > MAX_TOTAL_MARGIN_USDT:
        actions.append("Toplam futures teminat limiti dolu; islem atlandi")
        return actions

    stop_dist = SL_ATR_MULT * atr
    if stop_dist <= 0:
        return actions
    notional = min(MARGIN_PER_TRADE_USDT * LEVERAGE, equity * LEVERAGE)
    qty = notional / price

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
    try:
        client.place_trailing_stop(
            symbol,
            product_type,
            _closing_side(signal),
            qty,
            round(price, contract["price_place"]),
            TRAILING_STOP_PCT,
        )
    except Exception as trailing_error:
        try:
            client.place_order(
                symbol,
                product_type,
                _closing_side(signal),
                "close",
                qty,
            )
        except Exception as close_error:
            raise RuntimeError(
                f"Trailing stop placement failed ({trailing_error}); "
                f"emergency close also failed ({close_error})."
            ) from close_error
        raise RuntimeError(
            f"Trailing stop placement failed; newly opened position was closed: "
            f"{trailing_error}"
        ) from trailing_error
    actions.append(
        f"{signal.upper()} acildi: {qty} adet @ {price}, SL {sl}, TP {tp}, "
        f"teminat {qty * price / LEVERAGE:.2f} USDT, "
        f"pozisyon {qty * price:.2f} USDT, kaldıraç {LEVERAGE}x"
    )
    actions.append(f"Native iz suren stop: %{TRAILING_STOP_PCT * 100:.2f}")
    return actions
