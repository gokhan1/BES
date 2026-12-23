import argparse
import csv
from dataclasses import dataclass
from typing import Optional


@dataclass
class Candle:
    ts: str
    open: float
    high: float
    low: float
    close: float
    volume: float


def load_csv(path: str) -> list[Candle]:
    """CSV başlıkları: timestamp,open,high,low,close,volume"""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    candles = [
        Candle(
            ts=row["timestamp"],
            open=float(row["open"]),
            high=float(row["high"]),
            low=float(row["low"]),
            close=float(row["close"]),
            volume=float(row["volume"]),
        )
        for row in rows
    ]
    # Göstergeler eskiden yeniye doğru hesaplanmalı.
    return sorted(candles, key=lambda c: float(c.ts))


def ema_series(values: list[float], period: int) -> list[Optional[float]]:
    result: list[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return result

    ema = sum(values[:period]) / period
    result[period - 1] = ema
    alpha = 2 / (period + 1)

    for i in range(period, len(values)):
        ema = values[i] * alpha + ema * (1 - alpha)
        result[i] = ema

    return result


def atr_series(candles: list[Candle], period: int = 14) -> list[Optional[float]]:
    tr: list[Optional[float]] = [None] * len(candles)

    for i in range(1, len(candles)):
        c = candles[i]
        previous_close = candles[i - 1].close
        tr[i] = max(
            c.high - c.low,
            abs(c.high - previous_close),
            abs(c.low - previous_close),
        )

    result: list[Optional[float]] = [None] * len(candles)
    for i in range(period, len(candles)):
        window = tr[i - period + 1 : i + 1]
        result[i] = sum(x for x in window if x is not None) / period

    return result


def rsi_series(closes: list[float], period: int = 14) -> list[Optional[float]]:
    """Yalın, period'luk ortalamalara dayalı RSI."""
    result: list[Optional[float]] = [None] * len(closes)

    for i in range(period, len(closes)):
        changes = [
            closes[j] - closes[j - 1]
            for j in range(i - period + 1, i + 1)
        ]
        gains = sum(max(change, 0) for change in changes) / period
        losses = sum(max(-change, 0) for change in changes) / period

        if losses == 0:
            result[i] = 100.0
        else:
            result[i] = 100 - 100 / (1 + gains / losses)

    return result


def signal_at(
    i: int,
    candles: list[Candle],
    ema20: list[Optional[float]],
    ema50: list[Optional[float]],
    ema200: list[Optional[float]],
    rsi: list[Optional[float]],
) -> Optional[str]:
    """Trend filtresi + EMA20 geri kazanımı; sinyal mum kapanışında oluşur."""
    if i < 1:
        return None

    values = (ema20[i - 1], ema20[i], ema50[i], ema200[i], rsi[i])
    if any(value is None for value in values):
        return None

    close = candles[i].close
    previous_close = candles[i - 1].close

    long_trend = close > ema200[i] and ema50[i] > ema200[i]
    short_trend = close < ema200[i] and ema50[i] < ema200[i]

    crossed_up = previous_close <= ema20[i - 1] and close > ema20[i]
    crossed_down = previous_close >= ema20[i - 1] and close < ema20[i]

    if long_trend and crossed_up and 50 <= rsi[i] <= 68:
        return "long"
    if short_trend and crossed_down and 32 <= rsi[i] <= 50:
        return "short"
    return None


def backtest(
    candles: list[Candle],
    initial_balance: float = 10_000,
    risk_fraction: float = 0.005,
    fee_rate: float = 0.0006,
    slippage_rate: float = 0.0002,
    stop_atr: float = 1.5,
    reward_risk: float = 2.0,
) -> dict:
    if len(candles) < 220:
        raise ValueError("EMA200 testi için en az 220 mum gerekli.")
    if not 0 < risk_fraction <= 0.01:
        raise ValueError("Deneme için risk_fraction 0 ile 0.01 arasında olmalı.")

    closes = [c.close for c in candles]
    ema20 = ema_series(closes, 20)
    ema50 = ema_series(closes, 50)
    ema200 = ema_series(closes, 200)
    rsi = rsi_series(closes)
    atr = atr_series(candles)

    equity = initial_balance
    peak = equity
    max_drawdown = 0.0
    trades: list[float] = []
    position = None

    def close_position(raw_exit: float) -> None:
        nonlocal equity, peak, max_drawdown, position

        side = position["side"]
        exit_price = raw_exit * (1 - slippage_rate if side == 1 else 1 + slippage_rate)
        gross = side * (exit_price - position["entry"]) * position["qty"]
        fees = (position["entry"] + exit_price) * position["qty"] * fee_rate
        net = gross - fees

        equity += net
        trades.append(net)
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)

        position = None

    # Sinyal i mumunun kapanışında; giriş i+1 mumunun açılışında simüle edilir.
    for i in range(200, len(candles) - 1):
        candle = candles[i]

        if position is not None:
            side = position["side"]
            stop = position["stop"]
            target = position["target"]

            # Aynı mumda stop ve hedef ikisi de görülürse daha ihtiyatlı olan stop sayılır.
            if side == 1:
                if candle.low <= stop:
                    close_position(min(stop, candle.open))
                elif candle.high >= target:
                    close_position(target)
            else:
                if candle.high >= stop:
                    close_position(max(stop, candle.open))
                elif candle.low <= target:
                    close_position(target)

            # Kapanış olan mumda hemen ters işlem açma.
            continue

        if equity <= 0 or atr[i] is None or atr[i] <= 0:
            continue

        direction = signal_at(i, candles, ema20, ema50, ema200, rsi)
        if direction is None:
            continue

        next_open = candles[i + 1].open
        side = 1 if direction == "long" else -1
        entry = next_open * (1 + slippage_rate if side == 1 else 1 - slippage_rate)

        stop_distance = stop_atr * atr[i]
        estimated_cost_per_unit = (
            stop_distance + 2 * entry * (fee_rate + slippage_rate)
        )
        if estimated_cost_per_unit <= 0:
            continue

        risk_amount = equity * risk_fraction
        qty = min(risk_amount / estimated_cost_per_unit, equity / entry)
        if qty <= 0:
            continue

        position = {
            "side": side,
            "entry": entry,
            "qty": qty,
            "stop": entry - stop_distance if side == 1 else entry + stop_distance,
            "target": (
                entry + stop_distance * reward_risk
                if side == 1
                else entry - stop_distance * reward_risk
            ),
        }

    if position is not None:
        close_position(candles[-1].close)

    wins = sum(1 for trade in trades if trade > 0)
    return {
        "initial_balance": initial_balance,
        "final_balance": equity,
        "net_return_pct": (equity / initial_balance - 1) * 100,
        "max_drawdown_pct": max_drawdown * 100,
        "trades": len(trades),
        "win_rate_pct": (wins / len(trades) * 100) if trades else 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path")
    parser.add_argument("--balance", type=float, default=10_000)
    parser.add_argument("--risk", type=float, default=0.005)
    args = parser.parse_args()

    candles = load_csv(args.csv_path)
    result = backtest(candles, initial_balance=args.balance, risk_fraction=args.risk)

    print("PAPER BACKTEST — gerçek emir gönderilmedi")
    for key, value in result.items():
        print(f"{key}: {value:.2f}" if isinstance(value, float) else f"{key}: {value}")


if __name__ == "__main__":
    main()
