import base64
import hashlib
import hmac
import json
import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from bitget_client import BitgetClient


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, headers=None, data=None, timeout=None):
        self.calls.append({
            "method": method,
            "url": url,
            "headers": headers or {},
            "body": data,
            "timeout": timeout,
        })
        if not self.responses:
            raise AssertionError(f"Unexpected request: {method} {url}")
        return FakeResponse(self.responses.pop(0))


def api_response(data):
    return {"code": "00000", "msg": "success", "data": data}


class BitgetClientV3Tests(unittest.TestCase):
    def client(self, responses=(), dry_run=False):
        client = BitgetClient("api-key", "secret-key", "phrase", dry_run=dry_run)
        client.session = FakeSession(responses)
        return client

    def test_signature_includes_question_mark_before_query(self):
        client = self.client()
        with patch("bitget_client.time.time", return_value=1234.567):
            headers = client._headers(
                "GET",
                "/api/v3/position/current-position",
                "category=USDT-FUTURES",
                "",
            )
        timestamp = "1234567"
        prehash = timestamp + "GET/api/v3/position/current-position?category=USDT-FUTURES"
        expected = base64.b64encode(
            hmac.new(b"secret-key", prehash.encode(), hashlib.sha256).digest()
        ).decode()
        self.assertEqual(headers["ACCESS-SIGN"], expected)
        self.assertEqual(headers["ACCESS-KEY"], "api-key")

    def test_request_sorts_query_params_for_url_and_signature(self):
        client = self.client([api_response({"list": []})])
        client._request("GET", "/api/v3/position/current-position", {
            "symbol": "BTCUSDT",
            "category": "USDT-FUTURES",
        }, auth=True)
        call = client.session.calls[0]
        self.assertTrue(call["url"].endswith("?category=USDT-FUTURES&symbol=BTCUSDT"))
        self.assertTrue(call["headers"]["ACCESS-SIGN"])

    def test_account_assets_is_v3_and_signed(self):
        payload = {
            "usdtEquity": "120.5",
            "effEquity": "110.2",
            "usdtUnrealisedPnl": "3.1",
            "assets": [
                {"coin": "USDT", "balance": "90.4", "usdValue": "90.4", "available": "90.4"},
                {"coin": "BTC", "balance": "0.02", "usdValue": "1200", "available": "0.02"},
            ],
        }
        client = self.client([api_response(payload)])
        summary = client.account_summary("USDT-FUTURES")
        self.assertEqual(summary, {
            "equity": 120.5,
            "available": 90.4,
            "effective_equity_usd": 110.2,
            "unrealized_pnl": 3.1,
            "assets": [
                {"coin": "USDT", "balance": 90.4, "usd_value": 90.4, "available": 90.4},
                {"coin": "BTC", "balance": 0.02, "usd_value": 1200.0, "available": 0.02},
            ],
        })
        call = client.session.calls[0]
        self.assertTrue(call["url"].endswith("/api/v3/account/assets"))
        self.assertEqual(call["headers"]["ACCESS-KEY"], "api-key")

    def test_spot_only_asset_does_not_turn_effective_equity_into_available_usdt(self):
        client = self.client([api_response({
            "usdtEquity": "0", "effEquity": "55.5",
            "assets": [{"coin": "BTC", "balance": "0.001", "usdValue": "60", "available": "0.001"}],
        })])
        summary = client.account_summary("USDT-FUTURES")
        self.assertEqual(summary["available"], 0.0)
        self.assertEqual(summary["effective_equity_usd"], 55.5)
        self.assertEqual(summary["assets"][0]["usd_value"], 60.0)

    def test_positions_v3_are_signed_and_set_hold_mode(self):
        payload = {"list": [{
            "symbol": "BTCUSDT", "holdMode": "hedge_mode", "posSide": "long",
            "total": "0.02", "available": "0.02", "avgPrice": "60000",
            "unrealisedPnl": "4.5", "markPrice": "60225", "profitRate": "0.0125",
            "leverage": "10",
        }]}
        client = self.client([api_response(payload)])
        positions = client.get_positions("USDT-FUTURES")
        self.assertEqual(positions[0]["side"], "long")
        self.assertEqual(positions[0]["size"], 0.02)
        self.assertEqual(positions[0]["mark_price"], 60225.0)
        self.assertEqual(positions[0]["unrealized_pnl"], 4.5)
        self.assertEqual(positions[0]["profit_rate"], 0.0125)
        self.assertEqual(client.hold_mode, "hedge_mode")
        call = client.session.calls[0]
        self.assertIn("/api/v3/position/current-position?category=USDT-FUTURES", call["url"])
        self.assertEqual(call["headers"]["ACCESS-KEY"], "api-key")

    def test_empty_positions_reads_account_settings_for_hold_mode(self):
        client = self.client([
            api_response({"list": []}),
            api_response({"holdMode": "one_way_mode"}),
        ])
        self.assertEqual(client.get_positions("USDT-FUTURES"), [])
        self.assertEqual(client.hold_mode, "one_way_mode")
        self.assertTrue(all(call["headers"].get("ACCESS-KEY") == "api-key" for call in client.session.calls))
        self.assertTrue(client.session.calls[1]["url"].endswith("/api/v3/account/settings"))

    def test_null_position_list_is_treated_as_no_open_positions(self):
        client = self.client([
            api_response({"list": None}),
            api_response({"holdMode": "one_way_mode"}),
        ])
        self.assertEqual(client.get_positions("USDT-FUTURES"), [])
        self.assertEqual(client.hold_mode, "one_way_mode")

    def test_v3_public_market_data_and_instrument_mapping(self):
        candles = [
            ["3000", "3", "4", "2", "3.5", "30", "100"],
            ["1000", "1", "2", "0.5", "1.5", "10", "20"],
        ]
        instrument = [{
            "symbol": "BTCUSDT", "quantityPrecision": "4", "pricePrecision": "1",
            "minOrderQty": "0.0001", "minOrderAmount": "5",
            "quantityMultiplier": "0.0001", "priceMultiplier": "0.1",
        }]
        client = self.client([api_response(candles), api_response(instrument)])
        parsed = client.get_candles("BTCUSDT", "USDT-FUTURES", "15m", limit=2)
        self.assertEqual([c["ts"] for c in parsed], [1000, 3000])
        contract = client.get_contracts("BTCUSDT", "USDT-FUTURES")
        self.assertEqual(contract["size_multiplier"], 0.0001)
        self.assertEqual(contract["min_order_amount"], 5.0)
        self.assertIn("/api/v3/market/candles?", client.session.calls[0]["url"])
        self.assertIn("/api/v3/market/instruments?", client.session.calls[1]["url"])
        self.assertNotIn("ACCESS-KEY", client.session.calls[0]["headers"])

    def test_null_market_arrays_return_clear_errors(self):
        candles_client = self.client([api_response(None)])
        with self.assertRaisesRegex(RuntimeError, "candles returned no array"):
            candles_client.get_candles("BTCUSDT", "USDT-FUTURES", "15m")
        instruments_client = self.client([api_response(None)])
        with self.assertRaisesRegex(RuntimeError, "instruments returned no array"):
            instruments_client.get_contracts("BTCUSDT", "USDT-FUTURES")

    def test_hedge_mode_v3_open_order_payload(self):
        client = self.client([api_response({"orderId": "123", "clientOid": "x"})])
        client.hold_mode = "hedge_mode"
        client.place_order("BTCUSDT", "USDT-FUTURES", "buy", "open", 0.01, sl=59000, tp=62000)
        call = client.session.calls[0]
        body = json.loads(call["body"])
        self.assertEqual(call["url"], "https://api.bitget.com/api/v3/trade/place-order")
        self.assertEqual(body["category"], "USDT-FUTURES")
        self.assertEqual(body["qty"], "0.01")
        self.assertEqual(body["posSide"], "long")
        self.assertEqual(body["stopLoss"], "59000")
        self.assertEqual(body["takeProfit"], "62000")
        self.assertNotIn("productType", body)
        self.assertNotIn("tradeSide", body)
        self.assertEqual(call["headers"]["ACCESS-KEY"], "api-key")

    def test_set_leverage_uses_v3_payload_and_signed_auth(self):
        client = self.client([api_response({})])
        client.set_leverage("BTCUSDT", "USDT-FUTURES", 10)
        call = client.session.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], "https://api.bitget.com/api/v3/account/set-leverage")
        self.assertEqual(json.loads(call["body"]), {
            "category": "USDT-FUTURES", "symbol": "BTCUSDT", "leverage": "10",
        })
        self.assertEqual(call["headers"]["ACCESS-KEY"], "api-key")

    def test_uta_trailing_stop_uses_native_ratio_strategy_order(self):
        client = self.client([api_response({"orderId": "trail-1"})])
        client.hold_mode = "hedge_mode"
        client._account_settings = {
            "symbolConfigList": [{
                "category": "USDT-FUTURES",
                "symbol": "BTCUSDT",
                "marginMode": "isolated",
            }]
        }

        result = client.place_trailing_stop(
            "BTCUSDT", "USDT-FUTURES", "sell", 0.01, 60_000, 0.01
        )

        body = json.loads(client.session.calls[0]["body"])
        self.assertEqual(result["orderId"], "trail-1")
        self.assertEqual(client.session.calls[0]["url"], "https://api.bitget.com/api/v3/trade/place-strategy-order")
        self.assertEqual(body["category"], "USDT-FUTURES")
        self.assertEqual(body["type"], "trailing_stop")
        self.assertEqual(body["side"], "sell")
        self.assertEqual(body["posSide"], "long")
        self.assertEqual(body["marginMode"], "isolated")
        self.assertEqual(body["trailingStopParams"], [{
            "activationPrice": "60000",
            "activationType": "market",
            "trailType": "ratio",
            "trailVariance": "0.01",
            "preOrderType": "market",
        }])

    def test_uta_one_way_trailing_stop_is_reduce_only(self):
        client = self.client([api_response({"orderId": "trail-1"})])
        client.hold_mode = "one_way_mode"
        client._account_settings = {}

        client.place_trailing_stop(
            "BTCUSDT", "USDT-FUTURES", "buy", 0.01, 60_000, 0.01
        )

        body = json.loads(client.session.calls[0]["body"])
        self.assertEqual(body["reduceOnly"], "yes")
        self.assertNotIn("posSide", body)

    def test_uta_trailing_stop_requires_order_id_acknowledgement(self):
        client = self.client([api_response({})])
        client.hold_mode = "one_way_mode"
        client._account_settings = {}

        with self.assertRaisesRegex(RuntimeError, "missing orderId"):
            client.place_trailing_stop(
                "BTCUSDT", "USDT-FUTURES", "sell", 0.01, 60_000, 0.01
            )

    def test_get_trailing_orders_filters_by_symbol_category_and_type(self):
        client = self.client([api_response([
            {"orderId": "trail-1", "type": "trailing_stop", "symbol": "BTCUSDT"},
            {"orderId": "trail-other", "type": "trailing_stop", "symbol": "ETHUSDT"},
            {"orderId": "tpsl-1", "type": "tpsl", "symbol": "BTCUSDT"},
        ])])

        self.assertEqual(
            client.get_trailing_orders("BTCUSDT", "USDT-FUTURES"),
            [{"orderId": "trail-1", "type": "trailing_stop", "symbol": "BTCUSDT"}],
        )
        self.assertTrue(client.session.calls[0]["url"].endswith(
            "?category=USDT-FUTURES&type=trailing_stop"
        ))

    def test_cancel_strategy_order_uses_v3_order_id_payload(self):
        client = self.client([api_response(None)])
        client.cancel_strategy_order("trail-1")
        call = client.session.calls[0]
        self.assertEqual(call["url"], "https://api.bitget.com/api/v3/trade/cancel-strategy-order")
        self.assertEqual(json.loads(call["body"]), {"orderId": "trail-1"})

    def test_spot_order_payload_uses_v3_spot_category(self):
        client = self.client([api_response({"orderId": "123", "clientOid": "x"})])
        client.place_spot_order("BTCUSDT", "buy", 5)
        call = client.session.calls[0]
        body = json.loads(call["body"])
        self.assertEqual(call["url"], "https://api.bitget.com/api/v3/trade/place-order")
        self.assertEqual(body["category"], "SPOT")
        self.assertEqual(body["symbol"], "BTCUSDT")
        self.assertEqual(body["side"], "buy")
        self.assertEqual(body["qty"], "5")
        self.assertEqual(body["orderType"], "market")
        self.assertEqual(call["headers"]["ACCESS-KEY"], "api-key")

    def test_spot_order_rejects_invalid_side(self):
        client = self.client(dry_run=True)
        with self.assertRaisesRegex(ValueError, "side must be"):
            client.place_spot_order("BTCUSDT", "short", 1)

    def test_one_way_mode_close_uses_reduce_only(self):
        client = self.client([api_response({"orderId": "123", "clientOid": "x"})])
        client.hold_mode = "one_way_mode"
        client.place_order("BTCUSDT", "USDT-FUTURES", "sell", "close", 0.01)
        body = json.loads(client.session.calls[0]["body"])
        self.assertEqual(body["reduceOnly"], "yes")
        self.assertNotIn("posSide", body)

    def test_hedge_mode_close_sets_matching_pos_side(self):
        client = self.client([api_response({"orderId": "123", "clientOid": "x"})])
        client.hold_mode = "hedge_mode"
        client.place_order("BTCUSDT", "USDT-FUTURES", "sell", "close", 0.01)
        body = json.loads(client.session.calls[0]["body"])
        self.assertEqual(body["posSide"], "long")

    def test_dry_run_blocks_all_mutations(self):
        client = self.client(dry_run=True)
        client.hold_mode = "hedge_mode"
        client._account_settings = {}
        client.set_leverage("BTCUSDT", "USDT-FUTURES", 10)
        client.place_order("BTCUSDT", "USDT-FUTURES", "buy", "open", 0.01, sl=59000, tp=62000)
        client.place_trailing_stop(
            "BTCUSDT", "USDT-FUTURES", "sell", 0.01, 60000, 0.01
        )
        client.cancel_strategy_order("trail-1")
        self.assertEqual(client.session.calls, [])

    def test_error_40006_does_not_expose_credentials(self):
        client = self.client([{"code": "40006", "msg": "Invalid ACCESS_KEY"}])
        with self.assertRaisesRegex(RuntimeError, "40006.*BITGET_API_KEY"):
            client.account_summary("USDT-FUTURES")


    def test_today_realized_pnl_uses_utc_day_net_profit_and_pagination(self):
        offset = timezone(timedelta(hours=3))
        now = datetime(2026, 12, 15, 5, 5, tzinfo=offset)
        utc_start = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
        inside_one = int(datetime(2026, 12, 15, 0, 10, tzinfo=timezone.utc).timestamp() * 1000)
        inside_two = int(datetime(2026, 12, 15, 1, 10, tzinfo=timezone.utc).timestamp() * 1000)
        outside = int(datetime(2026, 12, 14, 23, 59, tzinfo=timezone.utc).timestamp() * 1000)
        client = self.client([
            api_response({"list": [{
                "positionId": "p1", "updatedTime": str(inside_one),
                "netProfit": "1.25", "cumRealisedPnl": "999",
            }], "cursor": "p1"}),
            api_response({"list": [
                {"positionId": "p1", "updatedTime": str(inside_one), "netProfit": "1.25"},
                {"positionId": "p2", "updatedTime": str(inside_two), "netProfit": "0.75"},
                {"positionId": "old", "updatedTime": str(outside), "netProfit": "100"},
            ], "cursor": "p2"}),
            api_response({"list": [], "cursor": ""}),
        ])

        result = client.get_today_realized_pnl("USDT-FUTURES", now=now)

        self.assertEqual(result, {"net_pnl": 2.0, "closed_positions": 2})
        first_query = parse_qs(urlparse(client.session.calls[0]["url"]).query)
        second_query = parse_qs(urlparse(client.session.calls[1]["url"]).query)
        self.assertEqual(first_query["startTime"], [str(int(utc_start.timestamp() * 1000))])
        self.assertEqual(
            first_query["endTime"],
            [str(int(now.astimezone(timezone.utc).timestamp() * 1000))],
        )
        self.assertNotIn("cursor", first_query)
        self.assertEqual(second_query["cursor"], ["p1"])
        self.assertTrue(all(call["headers"].get("ACCESS-KEY") == "api-key" for call in client.session.calls))

    def test_today_realized_pnl_empty_history_returns_zero(self):
        now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        client = self.client([api_response({"list": [], "cursor": ""})])
        self.assertEqual(
            client.get_today_realized_pnl("USDT-FUTURES", now=now),
            {"net_pnl": 0.0, "closed_positions": 0},
        )

    def test_today_realized_pnl_requires_net_profit_instead_of_gross_fallback(self):
        now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        updated = int(datetime(2026, 12, 15, 8, tzinfo=timezone.utc).timestamp() * 1000)
        client = self.client([api_response({"list": [{
            "positionId": "p1", "updatedTime": str(updated), "cumRealisedPnl": "10",
        }], "cursor": ""})])
        with self.assertRaisesRegex(RuntimeError, "missing netProfit"):
            client.get_today_realized_pnl("USDT-FUTURES", now=now)


if __name__ == "__main__":
    unittest.main()
