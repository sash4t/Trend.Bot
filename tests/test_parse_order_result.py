"""Unit tests for hyperliquid_service.parse_order_result.

Covers the 4 shapes documented in the review:
  a) hard error envelope
  b) nested error in statuses
  c) success (filled)
  d) malformed / None
"""
import pytest
from hyperliquid_service import parse_order_result


class TestParseOrderResult:
    def test_hard_error_envelope(self):
        res = {"status": "err", "response": "User or API Wallet does not exist."}
        out = parse_order_result(res)
        assert out["ok"] is False
        assert out["filled"] is False
        assert out["error"] is not None
        assert "does not exist" in out["error"]

    def test_nested_error_in_statuses(self):
        res = {
            "status": "ok",
            "response": {
                "type": "order",
                "data": {"statuses": [{"error": "Insufficient margin."}]},
            },
        }
        out = parse_order_result(res)
        assert out["filled"] is False
        assert out["ok"] is False
        assert out["error"] == "Insufficient margin."

    def test_success_filled(self):
        res = {
            "status": "ok",
            "response": {
                "type": "order",
                "data": {
                    "statuses": [
                        {"filled": {"totalSz": "0.5", "avgPx": "100.0", "oid": 999}}
                    ]
                },
            },
        }
        out = parse_order_result(res)
        assert out["filled"] is True
        assert out["ok"] is True
        assert out["error"] is None
        assert out["filled_sz"] == pytest.approx(0.5)
        assert out["avg_px"] == pytest.approx(100.0)
        assert out["oid"] == 999

    def test_malformed_string_input(self):
        out = parse_order_result("foo")
        assert out["filled"] is False
        assert out["ok"] is False
        assert out["error"] is not None

    def test_none_input(self):
        out = parse_order_result(None)
        assert out["filled"] is False
        assert out["ok"] is False
        assert out["error"] is not None

    def test_ok_but_no_statuses(self):
        res = {"status": "ok", "response": {"type": "order", "data": {"statuses": []}}}
        out = parse_order_result(res)
        assert out["filled"] is False
        assert out["ok"] is False
        assert out["error"] is not None
