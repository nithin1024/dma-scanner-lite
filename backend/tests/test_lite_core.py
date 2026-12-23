from datetime import datetime
from zoneinfo import ZoneInfo
from app.proto import MarketDataFeed_pb2
from app.services.options_analytics_engine import (
    calculate_dynamic_support_resistance,
    calculate_max_pain,
    calculate_net_gex,
    classify_option_pattern_and_score,
    get_market_view,
)
from app.services.timezone_service import get_market_session_info, is_nse_trading_day
from app.services.upstox_feed_service import decode_feed

IST = ZoneInfo("Asia/Kolkata")


def test_buildup_classification_and_quant_score():
    # CE Long Buildup (+2) + PE Short Buildup (+2) = +4 Strong Bullish
    _, ce_code, ce_score = classify_option_pattern_and_score(12.5, 5000, is_call=True)
    _, pe_code, pe_score = classify_option_pattern_and_score(-10.0, 4500, is_call=False)
    assert ce_code == "LB" and ce_score == 2
    assert pe_code == "SB" and pe_score == 2
    assert get_market_view(ce_score + pe_score) == "Strong Bullish"

    # CE Short Buildup (-2) + PE Long Buildup (-2) = -4 Strong Bearish
    _, ce_code2, ce_score2 = classify_option_pattern_and_score(-8.0, 3000, is_call=True)
    _, pe_code2, pe_score2 = classify_option_pattern_and_score(9.0, 3200, is_call=False)
    assert ce_code2 == "SB" and ce_score2 == -2
    assert pe_code2 == "LB" and pe_score2 == -2
    assert get_market_view(ce_score2 + pe_score2) == "Strong Bearish"

    # Unavailable / zero changes
    _, code_na, score_na = classify_option_pattern_and_score(None, 100, is_call=True)
    assert code_na == "N/A" and score_na == 0
    _, code_neut, score_neut = classify_option_pattern_and_score(0.01, 0, is_call=True)
    assert code_neut == "NEUT" and score_neut == 0


def test_dynamic_support_resistance_ordering():
    rows = [
        {"strike_price": 24800.0, "ce": {"oi": 100000, "oi_change": 1000, "ltp": 250, "change": -10, "volume": 5000, "pattern_code": "SB", "buildup": "Short Buildup"}, "pe": {"oi": 450000, "oi_change": 80000, "ltp": 45, "change": -12, "volume": 120000, "pattern_code": "SB", "buildup": "Short Buildup"}},
        {"strike_price": 24900.0, "ce": {"oi": 150000, "oi_change": 2000, "ltp": 180, "change": -8, "volume": 10000, "pattern_code": "SB", "buildup": "Short Buildup"}, "pe": {"oi": 600000, "oi_change": 120000, "ltp": 72, "change": -15, "volume": 200000, "pattern_code": "SB", "buildup": "Short Buildup"}},
        {"strike_price": 25000.0, "ce": {"oi": 300000, "oi_change": 50000, "ltp": 120, "change": -5, "volume": 150000, "pattern_code": "SB", "buildup": "Short Buildup"}, "pe": {"oi": 280000, "oi_change": 20000, "ltp": 115, "change": -4, "volume": 140000, "pattern_code": "SB", "buildup": "Short Buildup"}},
        {"strike_price": 25100.0, "ce": {"oi": 700000, "oi_change": 150000, "ltp": 65, "change": -14, "volume": 250000, "pattern_code": "SB", "buildup": "Short Buildup"}, "pe": {"oi": 100000, "oi_change": -5000, "ltp": 180, "change": 10, "volume": 20000, "pattern_code": "SC", "buildup": "Short Covering"}},
        {"strike_price": 25200.0, "ce": {"oi": 550000, "oi_change": 90000, "ltp": 35, "change": -9, "volume": 180000, "pattern_code": "SB", "buildup": "Short Buildup"}, "pe": {"oi": 50000, "oi_change": -2000, "ltp": 260, "change": 12, "volume": 10000, "pattern_code": "SC", "buildup": "Short Covering"}},
    ]
    sr = calculate_dynamic_support_resistance(rows, spot=25010.0, strike_step=50.0, updated_ist="14:00:00 IST")
    assert sr["s1"]["strike"] == 24900.0
    assert sr["s2"]["strike"] == 24800.0
    assert sr["s2"]["strike"] < sr["s1"]["strike"]
    assert sr["r1"]["strike"] == 25100.0
    assert sr["r2"]["strike"] == 25200.0
    assert sr["r2"]["strike"] > sr["r1"]["strike"]


def test_max_pain_and_gex():
    raw = [
        {"strike_price": 25000, "call_options": {"market_data": {"oi": 100000}, "option_greeks": {"gamma": 0.001}}, "put_options": {"market_data": {"oi": 200000}, "option_greeks": {"gamma": 0.001}}},
        {"strike_price": 25100, "call_options": {"market_data": {"oi": 300000}, "option_greeks": {"gamma": 0.0012}}, "put_options": {"market_data": {"oi": 50000}, "option_greeks": {"gamma": 0.0008}}},
    ]
    mp = calculate_max_pain([25000.0, 25100.0], raw)
    assert mp["max_pain_strike"] in (25000.0, 25100.0)
    assert calculate_net_gex(raw, 25050.0, 75) is not None
    assert calculate_net_gex(raw, 25050.0, None) is None


def test_index_point_contribution_formula():
    prev_nifty = 25400.0
    weight_pct = 11.25
    chg_pct = -0.47
    weighted_pct = (weight_pct * chg_pct) / 100.0
    pts = round(prev_nifty * (weight_pct / 100.0) * (chg_pct / 100.0), 2)
    assert round(weighted_pct, 6) == -0.052875
    assert pts == -13.43


def test_timezone_and_holidays():
    assert is_nse_trading_day(datetime(2026, 1, 26).date()) is False  # Republic Day
    sess_open = get_market_session_info(datetime(2026, 12, 22, 11, 0, tzinfo=IST))
    assert sess_open["is_market_open"] is True
    sess_closed = get_market_session_info(datetime(2026, 12, 22, 16, 0, tzinfo=IST))
    assert sess_closed["is_market_open"] is False


def test_protobuf_decode_feed():
    msg = MarketDataFeed_pb2.FeedResponse()
    msg.type = MarketDataFeed_pb2.live_feed
    msg.currentTs = 1766390400000
    feed = msg.feeds["NSE_INDEX|Nifty 50"]
    feed.requestMode = MarketDataFeed_pb2.full_d5
    feed.fullFeed.indexFF.ltpc.ltp = 25123.45
    feed.fullFeed.indexFF.ltpc.cp = 25000.00
    feed.fullFeed.indexFF.ltpc.ltt = 1766390399000

    decoded = decode_feed(msg.SerializeToString())
    assert "NSE_INDEX|Nifty 50" in decoded
    assert decoded["NSE_INDEX|Nifty 50"]["ltp"] == 25123.45
    assert decoded["NSE_INDEX|Nifty 50"]["close_price"] == 25000.00
