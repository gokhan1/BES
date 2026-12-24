"""Bitget Unified Trading Account (UTA) V3 REST istemcisi."""
import base64
import hashlib
import hmac
import json
import time
import urllib.parse
import uuid
from datetime import datetime, timezone

import requests

BASE_URL = "https://api.bitget.com"


def _first_value(mapping, keys):
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return 0


class BitgetClient:
    def __init__(self, api_key, secret, passphrase, dry_run=False):
        self.api_key = api_key
        self.secret = secret
        self.passphrase = passphrase
        self.dry_run = dry_run
        self.session = requests.Session()
        self.hold_mode = None
        self._account_settings = None

    def _headers(self, method, path, query, body_str):
        timestamp = str(int(time.time() * 1000))
        request_path = path + (f"?{query}" if query else "")
        prehash = timestamp + method.upper() + request_path + body_str
        signature = base64.b64encode(
            hmac.new(self.secret.encode(), prehash.encode(), hashlib.sha256).digest()
        ).decode()
        return {
            "ACCESS-KEY": self.api_key,
            "ACCESS-SIGN": signature,
            "ACCESS-TIMESTAMP": timestamp,
            "ACCESS-PASSPHRASE": self.passphrase,
            "Content-Type": "application/json",
            "locale": "en-US",
        }

    def _request(self, method, path, params=None, body=None, auth=False):
        method = method.upper()
        params = {k: v for k, v in (params or {}).items() if v is not None}
        query = urllib.parse.urlencode(sorted(params.items()))
        url = BASE_URL + path + (f"?{query}" if query else "")
        body_str = json.dumps(body, separators=(",", ":"), ensure_ascii=False) if body is not None else ""

        # Defense in depth: dry-run may read data but cannot send any mutation.
        if self.dry_run and method not in {"GET", "HEAD"}:
            print(f"[DRY-RUN] suppressed {method} {path}")
            return {"dryRun": True}

        if auth and not all((self.api_key, self.secret, self.passphrase)):
            raise RuntimeError(
                "Bitget authentication requires BITGET_API_KEY, BITGET_SECRET, "
                "and BITGET_PASSPHRASE."
            )

        headers = self._headers(method, path, query, body_str) if auth else {
            "Content-Type": "application/json",
            "locale": "en-US",
        }
        response = self.session.request(
            method,
            url,
            headers=headers,
            data=body_str if body is not None else None,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("code") != "00000":
            code = data.get("code") if isinstance(data, dict) else "unknown"
            message = data.get("msg", "unknown error") if isinstance(data, dict) else "invalid JSON response"
            hints = {
                "40006": "Check that the BITGET_API_KEY secret is the API Key for this same account.",
                "40009": "Bitget rejected the signature; check the matching secret/passphrase and request signing.",
                "40038": "The runner IP is not allowed by the API key's IP whitelist.",
            }
            suffix = f" ({hints[code]})" if code in hints else ""
            raise RuntimeError(f"Bitget V3 API error: {code} {message}{suffix}")
        return data.get("data")

    # ---------- public market data ----------
    def get_candles(self, symbol, category, interval, limit=250):
        data = self._request("GET", "/api/v3/market/candles", {
            "category": category,
            "symbol": symbol,
            "interval": interval,
            "limit": str(limit),
        })
        if not isinstance(data, list):
            raise RuntimeError(f"Bitget V3 candles returned no array for {category} {symbol}.")
        candles = [
            {
                "ts": int(candle[0]),
                "open": float(candle[1]),
                "high": float(candle[2]),
                "low": float(candle[3]),
                "close": float(candle[4]),
                "volume": float(candle[5]),
            }
            for candle in data
        ]
        return sorted(candles, key=lambda candle: candle["ts"])

    def get_ticker(self, symbol, category):
        data = self._request("GET", "/api/v3/market/tickers", {
            "category": category,
            "symbol": symbol,
        })
        if not isinstance(data, list):
            raise RuntimeError(f"Bitget V3 tickers returned no array for {category} {symbol}.")
        for ticker in data:
            if ticker["symbol"] == symbol:
                return {
                    "last": float(ticker["lastPrice"]),
                    "change24h": float(ticker.get("price24hPcnt", 0) or 0),
                }
        raise RuntimeError(f"Ticker not found: {symbol}")

    def get_contracts(self, symbol, category):
        data = self._request("GET", "/api/v3/market/instruments", {
            "category": category,
            "symbol": symbol,
        })
        if not isinstance(data, list):
            raise RuntimeError(f"Bitget V3 instruments returned no array for {category} {symbol}.")
        contract = next((item for item in data if item.get("symbol") == symbol), None)
        if contract is None:
            raise RuntimeError(f"Instrument not found: {category} {symbol}")
        volume_place = int(contract.get("quantityPrecision") or 0)
        return {
            "volume_place": volume_place,
            "price_place": int(contract.get("pricePrecision") or 0),
            "min_trade_num": float(contract.get("minOrderQty") or 0),
            "min_order_amount": float(contract.get("minOrderAmount") or 0),
            "size_multiplier": float(
                contract.get("quantityMultiplier") or 10 ** (-volume_place)
            ),
            "price_multiplier": float(contract.get("priceMultiplier") or 0),
        }

    # ---------- authenticated account data ----------
    def account_summary(self, category=None):
        data = self._request("GET", "/api/v3/account/assets", auth=True)
        raw_assets = data.get("assets") or []
        usdt_asset = next((asset for asset in raw_assets if asset.get("coin") == "USDT"), {})
        assets = []
        for asset in raw_assets:
            coin = asset.get("coin")
            if not coin:
                continue
            balance = float(asset.get("balance") or 0)
            usd_value = float(asset.get("usdValue") or 0)
            available = float(asset.get("available") or 0)
            if balance or usd_value or available:
                assets.append({
                    "coin": coin,
                    "balance": balance,
                    "usd_value": usd_value,
                    "available": available,
                })
        return {
            "equity": float(data.get("usdtEquity") or data.get("accountEquity") or 0),
            "available": float(usdt_asset.get("available") or 0),
            "effective_equity_usd": float(data.get("effEquity") or 0),
            "unrealized_pnl": float(
                data.get("usdtUnrealisedPnl") or data.get("unrealisedPnl") or 0
            ),
            "assets": assets,
        }

    def get_account_settings(self):
        if self._account_settings is None:
            self._account_settings = self._request(
                "GET", "/api/v3/account/settings", auth=True
            ) or {}
        return self._account_settings

    def get_hold_mode(self):
        if self.hold_mode not in {"one_way_mode", "hedge_mode"}:
            self.hold_mode = self.get_account_settings().get("holdMode")
        if self.hold_mode not in {"one_way_mode", "hedge_mode"}:
            raise RuntimeError("Bitget V3 did not return a supported holdMode.")
        return self.hold_mode

    def get_positions(self, category):
        data = self._request("GET", "/api/v3/position/current-position", {
            "category": category,
        }, auth=True)
        raw_positions = (data.get("list") or []) if isinstance(data, dict) else []
        for position in raw_positions:
            if position.get("holdMode") in {"one_way_mode", "hedge_mode"}:
                self.hold_mode = position["holdMode"]
                break
        if self.hold_mode not in {"one_way_mode", "hedge_mode"}:
            self.get_hold_mode()

        positions = []
        for position in raw_positions:
            total = float(position.get("total", 0) or 0)
            if total <= 0:
                continue
            side = position.get("posSide")
            if side not in {"long", "short"}:
                raise RuntimeError(
                    f"Unsupported position side from Bitget V3 for {position.get('symbol')}: {side}"
                )
            positions.append({
                "symbol": position["symbol"],
                "side": side,
                "size": total,
                "available": float(position.get("available", 0) or 0),
                "entry": float(position.get("avgPrice", 0) or 0),
                "mark_price": float(position.get("markPrice", 0) or 0),
                "unrealized_pnl": float(position.get("unrealisedPnl", 0) or 0),
                "profit_rate": float(position.get("profitRate", 0) or 0),
                "leverage": position.get("leverage", ""),
                "hold_mode": position.get("holdMode", self.hold_mode),
            })
        return positions

    def get_today_closed_positions(self, category, now=None):
        """Bugun kapanan futures pozisyonlarini detaylariyla dondurur."""
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        else:
            now = now.astimezone(timezone.utc)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_ms = int(day_start.timestamp() * 1000)
        end_ms = int(now.timestamp() * 1000)

        closed = []
        seen_position_ids = set()
        cursor = None
        for page in range(100):
            params = {
                "category": category,
                "startTime": str(start_ms),
                "endTime": str(end_ms),
                "limit": "100",
            }
            if cursor:
                params["cursor"] = cursor
            data = self._request(
                "GET", "/api/v3/position/history-position", params=params, auth=True
            )
            if not isinstance(data, dict):
                raise RuntimeError("Bitget V3 history-position returned no object.")
            entries = data.get("list") or []
            if not isinstance(entries, list):
                raise RuntimeError("Bitget V3 history-position returned no position array.")

            for position in entries:
                position_id = str(position.get("positionId") or "")
                if position_id and position_id in seen_position_ids:
                    continue
                if position_id:
                    seen_position_ids.add(position_id)
                updated_ms = int(position.get("updatedTime") or 0)
                if updated_ms and not start_ms <= updated_ms <= end_ms:
                    continue
                value = position.get("netProfit")
                if value in (None, ""):
                    raise RuntimeError("Bitget V3 history-position entry is missing netProfit.")
                side = str(position.get("posSide") or "").lower()
                if side not in {"long", "short"}:
                    side = ""
                closed.append({
                    "symbol": position.get("symbol", ""),
                    "side": side,
                    "size": float(position.get("total") or 0),
                    "open_price": float(
                        _first_value(
                            position,
                            ("openPriceAvg", "openAvgPrice", "openPrice"),
                        )
                        or 0
                    ),
                    "close_price": float(
                        _first_value(
                            position,
                            ("closePriceAvg", "closeAvgPrice", "closePrice"),
                        )
                        or 0
                    ),
                    "net_pnl": float(value),
                    "close_time": updated_ms,
                })

            next_cursor = str(data.get("cursor") or "")
            if not entries or not next_cursor or next_cursor == cursor:
                break
            if page == 99:
                raise RuntimeError("Bitget V3 history-position exceeded the pagination safety limit.")
            cursor = next_cursor

        return closed

    def get_today_realized_pnl(self, category, now=None):
        closed = self.get_today_closed_positions(category, now)
        return {
            "net_pnl": sum(item["net_pnl"] for item in closed),
            "closed_positions": len(closed),
        }

    # ---------- spot trading ----------
    def place_spot_order(self, symbol, side, qty):
        """Spot market emri. buy: qty USDT cinsinden; sell: base coin cinsinden."""
        if side not in {"buy", "sell"}:
            raise ValueError("side must be 'buy' or 'sell'")

        body = {
            "category": "SPOT",
            "symbol": symbol,
            "qty": str(qty),
            "side": side,
            "orderType": "market",
            "clientOid": uuid.uuid4().hex,
        }
        if self.dry_run:
            print(f"[DRY-RUN] spot order {symbol} {side} qty={qty}")
            return {"orderId": "dry-run"}
        return self._request(
            "POST", "/api/v3/trade/place-order", body=body, auth=True
        )

    # ---------- authenticated trading ----------
    def set_leverage(self, symbol, category, leverage):
        return self._request("POST", "/api/v3/account/set-leverage", body={
            "category": category,
            "symbol": symbol,
            "leverage": str(leverage),
        }, auth=True)

    def get_strategy_orders(self, symbol, category, strategy_type=None):
        """Sembolun bekleyen strateji emirleri (tpsl/trigger/trailing_stop ...)."""
        params = {"category": category}
        if strategy_type:
            params["type"] = strategy_type
        data = self._request(
            "GET", "/api/v3/trade/unfilled-strategy-orders", params, auth=True
        )
        if isinstance(data, dict):
            orders = data.get("list") or []
        else:
            orders = data
        if not isinstance(orders, list):
            raise RuntimeError("Bitget V3 strategy orders returned no order array.")
        return [
            order for order in orders
            if (
                isinstance(order, dict)
                and order.get("symbol") == symbol
            )
        ]

    def place_tpsl_order(self, symbol, category, side, size, stop_loss, take_profit):
        """Borsada kurulu tam pozisyon TP/SL emri (type=tpsl)."""
        if side not in {"buy", "sell"}:
            raise ValueError("side must be 'buy' or 'sell'")
        if float(size) <= 0 or float(stop_loss) <= 0 or float(take_profit) <= 0:
            raise ValueError("size, stop_loss and take_profit must be greater than 0")

        body = {
            "category": category,
            "symbol": symbol,
            "type": "tpsl",
            "side": side,
            "qty": str(size),
            "marginMode": "crossed",
            "slOrderType": "market",
            "tpOrderType": "market",
            "stopLoss": str(stop_loss),
            "takeProfit": str(take_profit),
        }
        settings = self.get_account_settings()
        symbol_configs = settings.get("symbolConfigList") or []
        symbol_config = next(
            (
                config for config in symbol_configs
                if config.get("symbol") == symbol
                and str(config.get("category") or category).upper() == category.upper()
            ),
            None,
        )
        if symbol_config:
            margin_mode = symbol_config.get("marginMode")
            if margin_mode in {"crossed", "isolated"}:
                body["marginMode"] = margin_mode

        hold_mode = self.get_hold_mode()
        if hold_mode == "hedge_mode":
            body["posSide"] = "long" if side == "sell" else "short"
        else:
            body["reduceOnly"] = "yes"

        result = self._request(
            "POST", "/api/v3/trade/place-strategy-order", body=body, auth=True
        )
        if self.dry_run:
            return result
        if not isinstance(result, dict) or not result.get("orderId"):
            raise RuntimeError("Bitget V3 tpsl order response is missing orderId.")
        return result

    def modify_tpsl_order(self, order_id, qty, stop_loss=None, take_profit=None):
        """Borsada kurulu TP/SL emrinin stop/hedef fiyatini guncelle."""
        if not order_id:
            raise ValueError("order_id is required")
        body = {"orderId": str(order_id), "qty": str(qty)}
        if stop_loss is not None:
            body["stopLoss"] = str(stop_loss)
            body["slOrderType"] = "market"
        if take_profit is not None:
            body["takeProfit"] = str(take_profit)
            body["tpOrderType"] = "market"
        result = self._request(
            "POST", "/api/v3/trade/modify-strategy-order", body=body, auth=True
        )
        if self.dry_run:
            return result
        if not isinstance(result, dict) or not result.get("orderId"):
            raise RuntimeError("Bitget V3 modify strategy order response is missing orderId.")
        return result

    def cancel_strategy_order(self, order_id):
        if not order_id:
            raise ValueError("order_id is required")
        return self._request(
            "POST",
            "/api/v3/trade/cancel-strategy-order",
            body={"orderId": str(order_id)},
            auth=True,
        )

    def place_order(self, symbol, category, side, trade_side, size, sl=None, tp=None):
        """Submit a UTA V3 futures market order, or print it in dry-run."""
        if trade_side not in {"open", "close"}:
            raise ValueError("trade_side must be 'open' or 'close'")
        if side not in {"buy", "sell"}:
            raise ValueError("side must be 'buy' or 'sell'")

        body = {
            "category": category,
            "symbol": symbol,
            "qty": str(size),
            "side": side,
            "orderType": "market",
            "clientOid": uuid.uuid4().hex,
        }
        hold_mode = self.get_hold_mode()
        if hold_mode == "hedge_mode":
            if trade_side == "open":
                body["posSide"] = "long" if side == "buy" else "short"
            else:
                body["posSide"] = "long" if side == "sell" else "short"
        elif trade_side == "close":
            body["reduceOnly"] = "yes"

        if trade_side == "open":
            if sl is not None:
                body.update({"stopLoss": str(sl), "slOrderType": "market"})
            if tp is not None:
                body.update({"takeProfit": str(tp), "tpOrderType": "market"})

        if self.dry_run:
            print(
                f"[DRY-RUN] order {symbol} {side} {trade_side} qty={size} "
                f"holdMode={hold_mode} sl={sl} tp={tp}"
            )
            return {"orderId": "dry-run"}
        return self._request(
            "POST", "/api/v3/trade/place-order", body=body, auth=True
        )
