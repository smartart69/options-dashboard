import csv
import io
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

MONTH_CODES = set("FGHJKMNQUVXZ")

ASSETS = {
    "GC": {
        "code": "088691",
        "type": "disagg",
        "tv_sym": "COMEX:GC1!",
        "yf_fut": "GC=F",
        "cme_cal_ids": [437, 192],
        "cme_quote_pids": [192, 437],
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
        "cme_cal_ids": [133, 138],
        "cme_quote_pids": [138, 133],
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
        "cme_cal_ids": [146, 148],
        "cme_quote_pids": [148, 146],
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
        "cme_cal_ids": [141, 142, 436, 124603],
        "cme_quote_pids": [142, 141],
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


def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black76_iv(option_price, F, K, T, is_call=True, r=0.045):
    if option_price <= 0 or F <= 0 or K <= 0 or T <= 0:
        return None
    df = math.exp(-r * T)
    intrinsic = df * max(F - K, 0.0) if is_call else df * max(K - F, 0.0)
    if option_price <= intrinsic:
        return None
    lo, hi = 0.01, 3.0
    for _ in range(55):
        mid = 0.5 * (lo + hi)
        vol_t = mid * math.sqrt(T)
        d1 = (math.log(F / K) + 0.5 * mid * mid * T) / vol_t
        d2 = d1 - vol_t
        theo = df * (F * norm_cdf(d1) - K * norm_cdf(d2)) if is_call else df * (K * norm_cdf(-d2) - F * norm_cdf(-d1))
        if theo < option_price:
            lo = mid
        else:
            hi = mid
    return round(0.5 * (lo + hi) * 100.0, 2)


def parse_cme_num(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace("A", "").replace("B", "").strip()
    if not s or s in ("-", "CAB", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_exp_date(date_val):
    if not date_val:
        return None
    if isinstance(date_val, dict):
        date_val = date_val.get("timestamp") or date_val.get("date")
    if isinstance(date_val, (int, float)) and date_val > 1e9:
        ts = date_val / 1000.0 if date_val > 1e11 else date_val
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    s = str(date_val).strip()
    for fmt in ("%d %b %Y", "%Y-%m-%d", "%Y%m%d", "%m/%d/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s[:11].strip(), fmt).replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def build_exp_candidates(prod_code):
    codes = [prod_code]
    for i, ch in enumerate(prod_code):
        if ch in MONTH_CODES and i + 1 < len(prod_code) and prod_code[i + 1].isdigit():
            yr_part = prod_code[i + 1:]
            codes.append(ch + yr_part)
            codes.append(ch + yr_part[-1])
    seen = []
    for c in codes:
        if c and c not in seen:
            seen.append(c)
    return seen


def extract_iv_from_quotes(q_data, fut_price, dte_days):
    quotes = (
        q_data.get("optionContractQuotes")
        or q_data.get("quotes")
        or q_data.get("rows")
        or []
    )
    if not quotes and isinstance(q_data.get("data"), list):
        quotes = q_data["data"]
    if not quotes:
        return None, None, "empty quotes"

    T = max(dte_days, 0.5) / 365.0
    best_q = min(quotes, key=lambda q: abs((parse_cme_num(q.get("strikePrice") or q.get("strike")) or 0) - fut_price))
    K = parse_cme_num(best_q.get("strikePrice") or best_q.get("strike"))
    if not K:
        return None, None, "no strike K"

    ivs = []
    for side, is_call in (("call", True), ("put", False)):
        s_obj = best_q.get(side)
        if isinstance(s_obj, dict):
            px = parse_cme_num(s_obj.get("last") or s_obj.get("priorSettle") or s_obj.get("close") or s_obj.get("settlement"))
        else:
            px = parse_cme_num(best_q.get(f"{side}Last") or best_q.get(f"{side}PriorSettle"))
        if px:
            iv = black76_iv(px, fut_price, K, T, is_call=is_call)
            if iv and 3.0 < iv < 250.0:
                ivs.append(iv)
    if ivs:
        return round(sum(ivs) / len(ivs), 2), K, "ok"
    return None, K, f"iv out of range/intrinsic (K={K})"


def get_cme_next_expiry_iv(symbol, fut_price):
    if cffi_requests is None:
        return None, None, "curl_cffi not installed"
    cfg = ASSETS[symbol]
    cme_headers = {
        "Referer": "https://www.cmegroup.com/markets/metals/precious/gold.quotes.options.html",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        sess = cffi_requests.Session(impersonate="chrome124")
        candidates = []
        now_utc = datetime.now(timezone.utc)
        cal_notes = []

        for cid in cfg["cme_cal_ids"]:
            url = f"https://www.cmegroup.com/CmeWS/mvc/ProductCalendar/Options/{cid}"
            r1 = sess.get(url, headers=cme_headers, timeout=15)
            if r1.status_code != 200:
                cal_notes.append(f"Cal({cid})={r1.status_code}")
                continue
            cal_data = r1.json()
            items = cal_data if isinstance(cal_data, list) else [cal_data]
            found_in_cid = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                for e in item.get("calendarEntries") or []:
                    if not isinstance(e, dict):
                        continue
                    prod_code = str(e.get("productCode") or e.get("code") or "").strip()
                    if not prod_code:
                        continue
                    dt = parse_exp_date(e.get("lastTrade")) or parse_exp_date(e.get("expirationDate"))
                    days_left = (dt - now_utc).total_seconds() / 86400.0 if dt else 999.0
                    if days_left >= -0.2:
                        label = str(e.get("contractMonth") or prod_code)
                        candidates.append((days_left, prod_code, label))
                        found_in_cid += 1
            cal_notes.append(f"Cal({cid})={found_in_cid}")
            if found_in_cid > 0:
                break

        if not candidates:
            return None, None, " / ".join(cal_notes) or "CME Cal empty"

        candidates.sort(key=lambda x: x[0])

        last_err = ""
        for days_left, prod_code, label in candidates[:2]:
            exp_codes = build_exp_candidates(prod_code)
            dte_days = max(days_left + 0.75, 0.5) if days_left < 900 else 1.0
            for pid in cfg["cme_quote_pids"]:
                for exp_code in exp_codes:
                    url_variants = [
                        f"https://www.cmegroup.com/CmeWS/mvc/Quotes/Option/{pid}/G/{exp_code}/ATM?optionProductId={pid}&expiration={exp_code}&strikeRange=ATM",
                        f"https://www.cmegroup.com/CmeWS/mvc/Quotes/Option/{pid}/G/{exp_code}/ALL?optionProductId={pid}&expiration={exp_code}&strikeRange=ALL",
                    ]
                    for q_url in url_variants:
                        r2 = sess.get(q_url, headers=cme_headers, timeout=15)
                        if r2.status_code != 200:
                            last_err = f"Quotes({pid}/{exp_code}) HTTP {r2.status_code}"
                            continue
                        try:
                            q_data = r2.json()
                        except Exception:
                            last_err = f"Quotes({pid}/{exp_code}) non-JSON"
                            continue
                        iv_val, K, reason = extract_iv_from_quotes(q_data, fut_price, dte_days)
                        if iv_val:
                            return iv_val, f"CME Direct ({prod_code} · {label})", f"OK (pid={pid}, exp={exp_code}, dte={dte_days:.2f}d, K={K})"
                        last_err = f"Quotes({pid}/{exp_code}) {reason}"

        return None, None, f"Cal OK ({prod_code}, {days_left:.1f}d) -> {last_err}"
    except Exception as e:
        return None, None, f"CME Error: {str(e)[:120]}"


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

    cme_iv, cme_src, cme_status = get_cme_next_expiry_iv(symbol, price)
    if cme_iv:
        atm_iv, iv_src = cme_iv, cme_src
    else:
        atm_iv, iv_src = get_fallback_iv(symbol)

    print(f"[{symbol}] Price={price} | IV={atm_iv}% ({iv_src}) | CME_Status={cme_status}")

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
        "cme_status": cme_status,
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
