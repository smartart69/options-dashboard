import csv
import io
import json
import math
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

OCC_RE = re.compile(r"^([A-Z0-9]+?)(\d{6})([CP])(\d{8})$")

ASSETS = {
    "GC": {
        "code": "088691",
        "type": "disagg",
        "tv_sym": "COMEX:GC1!",
        "yf_fut": "GC=F",
        "cboe_opt": ["GLD"],
        "tv_iv": ["CBOE:GVZ", "TVC:GVZ"],
        "yf_iv": "^GVZ",
        "cboe_csv": "GVZ_History.csv",
        "iv_label": "GVZ",
        "decimals": 2,
    },
    "ES": {
        "code": "13874A",
        "type": "tff",
        "tv_sym": "CME_MINI:ES1!",
        "yf_fut": "ES=F",
        "cboe_opt": ["_SPX", "SPY"],
        "tv_iv": ["CBOE:VIX", "TVC:VIX"],
        "yf_iv": "^VIX",
        "cboe_csv": "VIX_History.csv",
        "iv_label": "VIX",
        "decimals": 2,
    },
    "NQ": {
        "code": "209742",
        "type": "tff",
        "tv_sym": "CME_MINI:NQ1!",
        "yf_fut": "NQ=F",
        "cboe_opt": ["_NDX", "QQQ"],
        "tv_iv": ["CBOE:VXN", "TVC:VXN"],
        "yf_iv": "^VXN",
        "cboe_csv": "VXN_History.csv",
        "iv_label": "VXN",
        "decimals": 2,
    },
    "YM": {
        "code": "124603",
        "type": "tff",
        "tv_sym": "CBOT_MINI:YM1!",
        "yf_fut": "YM=F",
        "cboe_opt": ["DIA"],
        "tv_iv": ["CBOE:VXD", "TVC:VXD"],
        "yf_iv": "^VXD",
        "cboe_csv": "VXD_History.csv",
        "iv_label": "VXD",
        "decimals": 0,
    },
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}


def http_get_text(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def http_get_json(url, timeout=15):
    return json.loads(http_get_text(url, timeout=timeout))


def http_post_json(url, payload, timeout=15):
    data = json.dumps(payload).encode("utf-8")
    headers = dict(HEADERS)
    headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def num(row, keys):
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return int(float(row[k]))
    return 0


def flt(row, keys):
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return round(float(row[k]), 1)
    return 0.0


def parse_groups(curr, prev, asset_type, total_oi):
    if asset_type == "disagg":
        specs = [
            ("Producer / Merchant", ["prod_merc_positions_long_all", "prod_merc_positions_long"], ["prod_merc_positions_short_all", "prod_merc_positions_short"], None),
            ("Swap Dealers", ["swap_positions_long_all", "swap_positions_long"], ["swap__positions_short_all", "swap_positions_short_all", "swap_positions_short"], ["swap__positions_spread_all", "swap_positions_spread_all", "swap_positions_spread"]),
            ("Managed Money", ["m_money_positions_long_all", "m_money_positions_long"], ["m_money_positions_short_all", "m_money_positions_short"], ["m_money_positions_spread_all", "m_money_positions_spread"]),
            ("Other Reportables", ["other_rept_positions_long_all", "other_rept_positions_long"], ["other_rept_positions_short_all", "other_rept_positions_short"], ["other_rept_positions_spread_all", "other_rept_positions_spread"]),
            ("Non-Reportables", ["nonrept_positions_long_all", "nonrept_positions_long"], ["nonrept_positions_short_all", "nonrept_positions_short"], None),
        ]
    else:
        specs = [
            ("Dealer / Intermediary", ["dealer_positions_long_all", "dealer_positions_long"], ["dealer_positions_short_all", "dealer_positions_short"], ["dealer_positions_spread_all", "dealer_positions_spread"]),
            ("Asset Manager", ["asset_mgr_positions_long_all", "asset_mgr_positions_long"], ["asset_mgr_positions_short_all", "asset_mgr_positions_short"], ["asset_mgr_positions_spread_all", "asset_mgr_positions_spread"]),
            ("Leveraged Funds", ["lev_money_positions_long_all", "lev_money_positions_long"], ["lev_money_positions_short_all", "lev_money_positions_short"], ["lev_money_positions_spread_all", "lev_money_positions_spread"]),
            ("Other Reportables", ["other_rept_positions_long_all", "other_rept_positions_long"], ["other_rept_positions_short_all", "other_rept_positions_short"], ["other_rept_positions_spread_all", "other_rept_positions_spread"]),
            ("Non-Reportables", ["nonrept_positions_long_all", "nonrept_positions_long"], ["nonrept_positions_short_all", "nonrept_positions_short"], None),
        ]

    groups = []
    for name, l_keys, s_keys, sp_keys in specs:
        l_val = num(curr, l_keys)
        s_val = num(curr, s_keys)
        sp_val = num(curr, sp_keys) if sp_keys else 0
        n_val = l_val - s_val
        pl_val = num(prev, l_keys)
        ps_val = num(prev, s_keys)
        pn_val = pl_val - ps_val
        groups.append({
            "name": name,
            "long": l_val,
            "short": s_val,
            "spread": sp_val,
            "net": n_val,
            "long_chg": l_val - pl_val,
            "short_chg": s_val - ps_val,
            "net_chg": n_val - pn_val,
            "pct_long": round((l_val / total_oi * 100), 1) if total_oi else 0.0,
            "pct_short": round((s_val / total_oi * 100), 1) if total_oi else 0.0,
        })
    return groups


def get_cot(symbol):
    cfg = ASSETS[symbol]
    if cfg["type"] == "disagg":
        base_url = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
        l_keys = ["m_money_positions_long_all", "m_money_positions_long"]
        s_keys = ["m_money_positions_short_all", "m_money_positions_short"]
        sp_keys = ["m_money_positions_spread_all", "m_money_positions_spread"]
    else:
        base_url = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
        l_keys = ["lev_money_positions_long_all", "lev_money_positions_long"]
        s_keys = ["lev_money_positions_short_all", "lev_money_positions_short"]
        sp_keys = ["lev_money_positions_spread_all", "lev_money_positions_spread"]

    params = urllib.parse.urlencode({
        "cftc_contract_market_code": cfg["code"],
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$limit": 53,
    })
    rows = list(reversed(http_get_json(f"{base_url}?{params}", timeout=20)))

    history = []
    for i, r in enumerate(rows):
        long_pos = num(r, l_keys)
        short_pos = num(r, s_keys)
        spread_pos = num(r, sp_keys)
        net_pos = long_pos - short_pos
        prev = rows[i - 1] if i > 0 else r
        p_long = num(prev, l_keys)
        p_short = num(prev, s_keys)
        p_spread = num(prev, sp_keys)
        p_net = p_long - p_short
        history.append({
            "date": r["report_date_as_yyyy_mm_dd"][:10],
            "long": long_pos,
            "short": short_pos,
            "net": net_pos,
            "spread": spread_pos,
            "long_chg": long_pos - p_long,
            "short_chg": short_pos - p_short,
            "net_chg": net_pos - p_net,
            "spread_chg": spread_pos - p_spread,
        })

    latest = rows[-1]
    prev_row = rows[-2] if len(rows) > 1 else latest
    total_oi = num(latest, ["open_interest_all"])
    prev_oi = num(prev_row, ["open_interest_all"])
    detail = {
        "primary_group": "Managed Money" if cfg["type"] == "disagg" else "Leveraged Funds",
        "total_oi": total_oi,
        "total_oi_chg": total_oi - prev_oi,
        "groups": parse_groups(latest, prev_row, cfg["type"], total_oi),
        "concentration": {
            "top4_long": flt(latest, ["conc_gross_le_4_tdr_long_all", "conc_gross_le_4_tdr_long"]),
            "top4_short": flt(latest, ["conc_gross_le_4_tdr_short_all", "conc_gross_le_4_tdr_short"]),
            "top8_long": flt(latest, ["conc_gross_le_8_tdr_long_all", "conc_gross_le_8_tdr_long"]),
            "top8_short": flt(latest, ["conc_gross_le_8_tdr_short_all", "conc_gross_le_8_tdr_short"]),
        },
    }
    return history[-52:], detail


def get_futures_price(symbol):
    cfg = ASSETS[symbol]
    try:
        res = http_post_json(
            "https://scanner.tradingview.com/futures/scan",
            {"symbols": {"tickers": [cfg["tv_sym"]]}, "columns": ["close", "change", "description"]},
            timeout=12,
        )
        items = res.get("data", [])
        if items and items[0].get("d") and items[0]["d"][0] is not None:
            return round(float(items[0]["d"][0]), cfg["decimals"]), round(float(items[0]["d"][1] or 0.0), 2), "TradingView Futures"
    except Exception:
        pass

    try:
        y_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(cfg['yf_fut'])}?interval=1d&range=2d"
        meta = http_get_json(y_url, timeout=12)["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose") or price)
        chg_pct = ((price - prev) / prev * 100) if prev else 0.0
        return round(price, cfg["decimals"]), round(chg_pct, 2), "Yahoo Futures Backup"
    except Exception:
        return 0.0, 0.0, "Unavailable"


def fetch_cboe_json(ticker):
    url = f"https://cdn.cboe.com/api/global/delayed_quotes/options/{ticker}.json"
    try:
        return http_get_json(url, timeout=20)
    except Exception:
        if cffi_requests is not None:
            r = cffi_requests.get(url, impersonate="chrome124", timeout=20)
            if r.status_code == 200:
                return r.json()
        raise


def get_cboe_next_expiry_iv(symbol):
    cfg = ASSETS[symbol]
    now_et = datetime.now(timezone(timedelta(hours=-5)))
    today_yymmdd = now_et.strftime("%y%m%d")
    notes = []

    for ticker in cfg["cboe_opt"]:
        try:
            payload = fetch_cboe_json(ticker)
            data = payload.get("data") or {}
            spot = float(data.get("current_price") or data.get("close") or 0.0)
            options = data.get("options") or []
            if spot <= 0 or not options:
                notes.append(f"{ticker}:empty")
                continue

            by_exp = {}
            for opt in options:
                occ = str(opt.get("option") or "")
                m = OCC_RE.match(occ)
                if not m:
                    continue
                _, exp_yymmdd, cp, strike_raw = m.groups()
                if exp_yymmdd < today_yymmdd:
                    continue
                iv_raw = opt.get("iv")
                if iv_raw is None:
                    continue
                iv_val = float(iv_raw)
                if iv_val <= 0:
                    continue
                iv_pct = iv_val * 100.0 if iv_val < 5.0 else iv_val
                if not (3.0 < iv_pct < 250.0):
                    continue
                strike = int(strike_raw) / 1000.0
                by_exp.setdefault(exp_yymmdd, []).append((strike, cp, iv_pct))

            if not by_exp:
                notes.append(f"{ticker}:no_valid_iv")
                continue

            for exp_yymmdd in sorted(by_exp.keys())[:3]:
                rows = by_exp[exp_yymmdd]
                # Find strike closest to spot price
                best_k = min(rows, key=lambda x: abs(x[0] - spot))[0]
                atm_ivs = [r[2] for r in rows if abs(r[0] - best_k) < 1e-6]
                if not atm_ivs:
                    continue
                atm_iv = round(sum(atm_ivs) / len(atm_ivs), 2)
                exp_iso = f"20{exp_yymmdd[:2]}-{exp_yymmdd[2:4]}-{exp_yymmdd[4:6]}"
                clean_t = ticker.lstrip("_")
                return (
                    atm_iv,
                    f"Cboe {clean_t} ({exp_iso})",
                    f"OK ({ticker}, exp={exp_iso}, spot={spot:.2f}, K={best_k:g}, n={len(atm_ivs)})",
                )

            notes.append(f"{ticker}:no_atm")
        except Exception as e:
            notes.append(f"{ticker}:{str(e)[:60]}")

    return None, None, " | ".join(notes) or "Cboe failed"


def get_fallback_iv(symbol):
    cfg = ASSETS[symbol]
    label = cfg["iv_label"]
    for endpoint in ("https://scanner.tradingview.com/global/scan", "https://scanner.tradingview.com/america/scan"):
        try:
            res = http_post_json(endpoint, {"symbols": {"tickers": cfg["tv_iv"]}, "columns": ["close"]}, timeout=12)
            for item in res.get("data", []):
                d = item.get("d") or []
                if d and d[0] is not None and float(d[0]) > 0:
                    return round(float(d[0]), 2), f"TradingView ({label})"
        except Exception:
            pass

    try:
        y_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(cfg['yf_iv'])}?interval=1d&range=5d"
        meta = http_get_json(y_url, timeout=12)["chart"]["result"][0]["meta"]
        val = float(meta.get("regularMarketPrice") or meta.get("chartPreviousClose") or 0)
        if val > 0:
            return round(val, 2), f"Yahoo ({label})"
    except Exception:
        pass

    try:
        c_url = f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{cfg['cboe_csv']}"
        rows = list(csv.DictReader(io.StringIO(http_get_text(c_url, timeout=15))))
        for row in reversed(rows):
            close_val = row.get("CLOSE") or row.get("Close") or ""
            if close_val.strip() and float(close_val) > 0:
                return round(float(close_val), 2), f"CBOE CSV ({label})"
    except Exception:
        pass
    return 20.0, "Fallback Default"


def build_expected_move(symbol):
    cfg = ASSETS[symbol]
    dec = cfg["decimals"]
    price, chg_pct, price_src = get_futures_price(symbol)

    cboe_iv, cboe_src, cboe_status = get_cboe_next_expiry_iv(symbol)
    if cboe_iv:
        atm_iv, iv_src = cboe_iv, cboe_src
    else:
        atm_iv, iv_src = get_fallback_iv(symbol)

    print(f"[{symbol}] Price={price} | IV={atm_iv}% ({iv_src}) | Cboe_Status={cboe_status}")

    def calc_levels(dte):
        sd1 = price * (atm_iv / 100.0) * math.sqrt(dte / 365.0)
        sd2 = sd1 * 2.0
        sd3 = sd1 * 3.0
        return {
            "dte": dte,
            "sd1": round(sd1, dec),
            "sd2": round(sd2, dec),
            "sd3": round(sd3, dec),
            "buy_1sd": round(price - sd1, dec),
            "sell_1sd": round(price + sd1, dec),
            "buy_2sd": round(price - sd2, dec),
            "sell_2sd": round(price + sd2, dec),
            "buy_3sd": round(price - sd3, dec),
            "sell_3sd": round(price + sd3, dec),
        }

    dte_steps = [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]
    return {
        "future_price": price,
        "future_chg_pct": chg_pct,
        "price_source": price_src,
        "atm_iv": atm_iv,
        "iv_source": iv_src,
        "cboe_status": cboe_status,
        "daily_1d": calc_levels(1.0),
        "dte_grid": [calc_levels(d) for d in dte_steps],
    }


if __name__ == "__main__":
    thai_tz = timezone(timedelta(hours=7))
    cot_history, cot_detail, expected_move = {}, {}, {}
    for sym in ASSETS:
        h, d = get_cot(sym)
        cot_history[sym] = h
        cot_detail[sym] = d
        expected_move[sym] = build_expected_move(sym)

    output = {
        "updated_at": datetime.now(thai_tz).strftime("%Y-%m-%d %H:%M น. (เวลาไทย)"),
        "cot": cot_history,
        "cot_detail": cot_detail,
        "expected_move": expected_move,
    }
    with open("cot_data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print("Saved cot_data.json successfully!")
