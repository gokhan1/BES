"""Futures pozisyon yonetimi: 25x kaldirac, borsada kurulu ATR stop/hedef ve
fiyat lehe dondukce stopun yalnizca lehe tasinmasi (stop asagi cekilmez)."""
import math

LEVERAGE = 25
MARGIN_PER_TRADE_USDT = 5.0
MAX_OPEN_POSITIONS = 3
MAX_TOTAL_MARGIN_USDT = 15.0
SL_ATR_MULT = 1.5
TP_ATR_MULT = 2.5
# Fiyat girisin en az bu kadar ATR lehe gecince stop en azindan
# basabas + tampon seviyesine tasinir; tepeden donuste kar kilitlenir.
BREAKEVEN_TRIGGER_ATR = 1.0
BREAKEVEN_BUFFER_ATR = 0.10


def _closing_side(position_side):
    return "sell" if position_side == "long" else "buy"


def _parse_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _matching_tpsl_orders(orders, position):
    side = _closing_side(position["side"])
    return [
        order for order in orders
        if order.get("type") == "tpsl"
        and order.get("side") == side
        and order.get("posSide") in (None, "", "net", position["side"])
    ]


def _cancel_strategy_orders(client, orders):
    for order in orders:
        order_id = order.get("orderId")
        if not order_id:
            raise RuntimeError(
                "Bitget strategy order is missing orderId; cannot safely replace it."
            )
        client.cancel_strategy_order(order_id)


def _desired_stop(position, price, atr, price_step):
    """Yeni stop seviyesi. Stop yalnizca lehe tasinir; None ise tasima yok."""
    entry = float(position.get("entry") or position.get("mark_price") or 0)
    if entry <= 0 or atr <= 0:
        return None
    if position["side"] == "long":
        stop = max(entry - SL_ATR_MULT * atr, price - SL_ATR_MULT * atr)
        if price >= entry + BREAKEVEN_TRIGGER_ATR * atr:
            stop = max(stop, entry + BREAKEVEN_BUFFER_ATR * atr)
        if stop >= price - price_step:
            return None
        return stop
    stop = min(entry + SL_ATR_MULT * atr, price + SL_ATR_MULT * atr)
    if price <= entry - BREAKEVEN_TRIGGER_ATR * atr:
        stop = min(stop, entry - BREAKEVEN_BUFFER_ATR * atr)
    if stop <= price + price_step:
        return None
    return stop


def _ensure_tpsl(client, symbol, product_type, position, contract, price, atr, actions):
    """Borsada kurulu TP/SL emrini dogrular; stopu yalnizca lehe tasir."""
    orders = client.get_strategy_orders(symbol, product_type)
    matching = _matching_tpsl_orders(orders, position)
    price_place = contract["price_place"]
    price_step = contract.get("price_multiplier") or 10 ** (-price_place)
    entry = float(position.get("entry") or position.get("mark_price") or 0)

    if position["side"] == "long":
        fallback_sl = entry - SL_ATR_MULT * atr
        fallback_tp = entry + TP_ATR_MULT * atr
        def needs_move(desired, current):
            return desired > current + price_step
    else:
        fallback_sl = entry + SL_ATR_MULT * atr
        fallback_tp = entry - TP_ATR_MULT * atr
        def needs_move(desired, current):
            return desired < current - price_step

    desired = _desired_stop(position, price, atr, price_step)

    if not matching:
        if desired is None:
            return
        client.place_tpsl_order(
            symbol,
            product_type,
            _closing_side(position["side"]),
            float(position["size"]),
            round(desired, price_place),
            round(fallback_tp, price_place),
        )
        actions.append(
            f"{position['side'].upper()} icin borsada kurulu TP/SL: "
            f"SL {desired:g}, TP {fallback_tp:g}"
        )
        return

    order = matching[0]
    current_sl = _parse_float(order.get("stopLoss")) or fallback_sl
    current_tp = _parse_float(order.get("takeProfit")) or fallback_tp
    if desired is None or not needs_move(desired, current_sl):
        actions.append(
            f"Pozisyon korundu: {position['side']} {position['size']} @ {entry:g} | "
            f"borsada SL {current_sl:g}, TP {current_tp:g}"
        )
        return

    new_sl = round(desired, price_place)
    new_tp = round(current_tp, price_place)
    try:
        client.modify_tpsl_order(
            order["orderId"], float(position["size"]),
            stop_loss=new_sl, take_profit=new_tp,
        )
        actions.append(f"Stop lehe tasindi: {current_sl:g} -> {new_sl:g} | TP {new_tp:g}")
    except Exception as modify_error:
        # Yedek yol: eski emri iptal et, yenisini kur.
        _cancel_strategy_orders(client, matching)
        client.place_tpsl_order(
            symbol,
            product_type,
            _closing_side(position["side"]),
            float(position["size"]),
            new_sl,
            new_tp,
        )
        actions.append(
            f"Stop yeniden kuruldu: {new_sl:g} (modify basarisiz: {modify_error})"
        )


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
            stale = _matching_tpsl_orders(
                client.get_strategy_orders(symbol, product_type), pos
            )
            _cancel_strategy_orders(client, stale)
            positions = [position for position in positions if position["symbol"] != symbol]
            pos = None
        elif pos["side"] == "short" and signal == "long":
            client.place_order(symbol, product_type, "buy", "close", pos["available"])
            actions.append(f"SHORT kapatildi ({pos['unrealized_pnl']:+.2f} USDT)")
            stale = _matching_tpsl_orders(
                client.get_strategy_orders(symbol, product_type), pos
            )
            _cancel_strategy_orders(client, stale)
            positions = [position for position in positions if position["symbol"] != symbol]
            pos = None
        else:
            _ensure_tpsl(client, symbol, product_type, pos, contract, price, atr, actions)
            return actions

    stale_orders = client.get_strategy_orders(symbol, product_type)
    if stale_orders:
        _cancel_strategy_orders(client, stale_orders)
        actions.append("Pozisyonu olmayan sembolun eski TP/SL emri temizlendi")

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
    client.place_order(symbol, product_type, side, "open", qty)
    try:
        client.place_tpsl_order(
            symbol,
            product_type,
            _closing_side(signal),
            qty,
            sl,
            tp,
        )
    except Exception as tpsl_error:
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
                f"TP/SL placement failed ({tpsl_error}); "
                f"emergency close also failed ({close_error})."
            ) from close_error
        raise RuntimeError(
            f"TP/SL placement failed; newly opened position was closed: {tpsl_error}"
        ) from tpsl_error
    actions.append(
        f"{signal.upper()} acildi: {qty} adet @ {price}, borsada SL {sl}, TP {tp}, "
        f"teminat {qty * price / LEVERAGE:.2f} USDT, "
        f"pozisyon {qty * price:.2f} USDT, kaldıraç {LEVERAGE}x"
    )
    return actions
