"""Bitget v2 REST istemcisi (usdt-futures)."""
import base64
import hashlib
import hmac
import json
import time
import urllib.parse

import requests

BASE_URL = "https://api.bitget.com"


class BitgetClient:
    def __init__(self, api_key, secret, passphrase, dry_run=False):
        self.api_key = api_key
        self.secret = secret
        self.passphrase = passphrase
        self.dry_run = dry_run
        self.session = requests.Session()

    # ---------- imza ----------
    def _headers(self, method, path, query, body_str):
        ts = str(int(time.time() * 1000))
        msg = ts + method + path + query + body_str
        sign = base64.b64encode(
            hmac.new(self.secret.encode(), msg.encode(), hashlib.sha256).digest()
        ).decode()
        return {
            "ACCESS-KEY": self.api_key,
            "ACCESS-SIGN": sign,
            "ACCESS-TIMESTAMP": ts,
            "ACCESS-PASSPHRASE": self.passphrase,
            "Content-Type": "application/json",
            "locale": "en-US",
        }

    def _request(self, method, path, params=None, body=None, auth=False):
        query = urllib.parse.urlencode(params) if params else ""
        url = BASE_URL + path + ("?" + query if query else "")
        body_str = json.dumps(body) if body else ""
        headers = self._headers(method, path, query, body_str) if auth else {"Content-Type": "application/json"}
        resp = self.session.request(
            method, url, headers=headers, data=body_str if body else None, timeout=20
        )
        data = resp.json()
        if data.get("code") != "00000":
            raise RuntimeError(f"Bitget API hatasi: {data.get('code')} {data.get('msg')}")
        return data.get("data")

    # ---------- market ----------
    def get_candles(self, symbol, product_type, granularity, limit=250):
        data = self._request("GET", "/api/v2/mix/market/candles", {
            "symbol": symbol, "productType": product_type,
            "granularity": granularity, "limit": str(limit),
        })
        # her mum: [ts, open, high, low, close, baseVol, quoteVol]
        return [
            {"ts": int(c[0]), "open": float(c[1]), "high": float(c[2]),
             "low": float(c[3]), "close": float(c[4]), "volume": float(c[5])}
            for c in data
        ]

    def get_ticker(self, symbol, product_type):
        data = self._request("GET", "/api/v2/mix/market/tickers", {"productType": product_type})
        for t in data:
            if t["symbol"] == symbol:
                return {"last": float(t["lastPr"]), "change24h": float(t.get("change24h", 0))}
        raise RuntimeError(f"Ticker bulunamadi: {symbol}")

    def get_contracts(self, symbol, product_type):
        data = self._request("GET", "/api/v2/mix/market/contracts", {
            "productType": product_type, "symbol": symbol})
        c = data[0]
        return {
            "volume_place": int(c.get("volumePlace", 0)),
            "price_place": int(c.get("pricePlace", 0)),
            "min_trade_num": float(c.get("minTradeNum", 0.001)),
            "size_multiplier": float(c.get("sizeMultiplier", 0.001)),
        }

    # ---------- hesap ----------
    def account_summary(self, product_type):
        accounts = self._request("GET", "/api/v2/mix/account/accounts", {"productType": product_type})
        for a in accounts:
            if a.get("marginCoin") == "USDT":
                return {
                    "equity": float(a.get("accountEquity", 0)),
                    "available": float(a.get("available", 0)),
                    "unrealized_pnl": float(a.get("unrealizedPL", 0)),
                }
        return {"equity": 0.0, "available": 0.0, "unrealized_pnl": 0.0}

    def set_leverage(self, symbol, product_type, leverage):
        self._request("POST", "/api/v2/mix/account/set-leverage", body={
            "symbol": symbol, "productType": product_type,
            "marginMode": "crossed", "marginCoin": "USDT", "lever": str(leverage),
        }, auth=True)

    def get_positions(self, product_type):
        data = self._request("GET", "/api/v2/mix/position/all-position", {
            "productType": product_type, "marginCoin": "USDT"})
        out = []
        for p in data:
            total = float(p.get("total", 0))
            if total <= 0:
                continue
            out.append({
                "symbol": p["symbol"],
                "side": "long" if p.get("holdSide") == "long" else "short",
                "size": total,
                "available": float(p.get("available", 0)),
                "entry": float(p.get("openPriceAvg") or p.get("avgOpenPrice") or 0),
                "unrealized_pnl": float(p.get("unrealizedPL", 0)),
                "leverage": p.get("lever", ""),
            })
        return out

    # ---------- emir ----------
    def place_order(self, symbol, product_type, side, trade_side, size, sl=None, tp=None):
        """side: buy/sell, trade_side: open/close, size: coin miktarı."""
        body = {
            "symbol": symbol, "productType": product_type,
            "marginMode": "crossed", "marginCoin": "USDT",
            "size": str(size), "side": side, "tradeSide": trade_side,
            "orderType": "market", "force": "gtc",
        }
        if sl:
            body["presetStopLossPrice"] = str(sl)
        if tp:
            body["presetStopSurplusPrice"] = str(tp)
        if self.dry_run:
            print(f"[DRY-RUN] order {symbol} {side} {trade_side} size={size} sl={sl} tp={tp}")
            return {"orderId": "dry-run"}
        return self._request("POST", "/api/v2/mix/order/place-order", body=body, auth=True)
