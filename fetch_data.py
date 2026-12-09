import csv
import io
import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

ASSETS = {
    "GC": {
        "code": "088691",
        "type": "disagg",
        "tv_sym": "COMEX:GC1!",
        "yf_fut": "GC=F",
        "cme_search": "Gold Options",
        "cme_opt_fallback": [7491, 192],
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
        "cme_search": "E-mini S&P 500 Options",
        "cme_opt_fallback": [138],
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
        "cme_search": "E-mini Nasdaq-100 Options",
        "cme_opt_fallback": [148],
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
        "cme_search": "E-mini Dow",
        "cme_opt_fallback": [142],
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
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%d %b %Y", "%m/%d/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s[:11].strip(), fmt).replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def find_cme_option_ids(sess, headers, query_text, fallbacks):
    found_ids = []
    slate_status = ""
    try:
        ts = int(time.time() * 1000)
        q = urllib.parse.quote(query_text)
        url = f"https://www.cmegroup.com/CmeWS/mvc/ProductSlate/V2/List?page=1&sortAsc=false&sortField=oi&search={q}&_={ts}"
        r = sess.get(url, headers=headers, timeout=15)
        slate_status = f"Slate:{r.status_code}"
        if r.status_code == 200:
            data = r.json()
            products = data.get("products") if isinstance(data, dict) else (data if isinstance(data, list) else [])
            for p in products[:5]:
                if isinstance(p, dict) and p.get("id"):
                    found_ids.append(int(p["id"]))
            slate_status += f"({found_ids[:3]})"
    except Exception as e:
        slate_status = f"SlateErr:{str(e)[:40]}"

    for fid in fallbacks:
        if fid not in found_ids:
            found_ids.append(fid)
    return found_ids, slate_status


def _cme_get_json(sess, url, headers, timeout=15):
    """GET CME JSON and raise an informative error for non-200 responses."""
    response = sess.get(url, headers=headers, timeout=timeout)
    if response.status_code != 200:
        body = (response.text or "")[:180].replace("\n", " ")
        raise RuntimeError(f"HTTP {response.status_code} for {url.split('?')[0]}: {body}")
    try:
        return response.json()
    except Exception as exc:
        raise RuntimeError(f"CME returned non-JSON response for {url.split('?')[0]}") from exc


def _cme_expiration_date(expiration, expiration_label=None):
    """Read the actual expiry label, falling back to its contract month."""
    # CME's expiration entry has a human-readable label for the expiry date;
    # its nested expiration.year/month describes the underlying contract month.
    parsed_label = parse_exp_date(expiration_label)
    if parsed_label:
        return parsed_label
    if not isinstance(expiration, dict):
        return None
    year = expiration.get("year")
    month = expiration.get("month")
    if year and month:
        try:
            return datetime(int(year), int(month), 1, tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pass
    return parse_exp_date(expiration.get("date") or expiration.get("label"))


def get_cme_next_expiry_iv(symbol, fut_price):
    """Fetch the nearest CME futures-option chain using CME's website endpoints.

    The Quotes endpoint expects the option product ID and the CME expiration
    month code (for example, H7), not the calendar's display/contract ID.
    """
    if cffi_requests is None:
        return None, None, "curl_cffi not installed"
    if not fut_price or fut_price <= 0:
        return None, None, "Invalid futures price; cannot select ATM strike"

    cfg = ASSETS[symbol]
    # ProductSlate is searched by the underlying Globex futures symbol. CME's
    # product slate query parameter names are pageNumber/searchString/pageSize.
    cme_headers = {
        "Referer": "https://www.cmegroup.com/markets/",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "User-Agent": HEADERS["User-Agent"],
    }
    symbol_code = symbol
    notes = []
    try:
        sess = cffi_requests.Session(impersonate="chrome124")

        slate_url = (
            "https://www.cmegroup.com/CmeWS/mvc/ProductSlate/V2/List"
            f"?pageNumber=1&sortAsc=false&sortField=rank&searchString={urllib.parse.quote(symbol_code)}&pageSize=20"
        )
        slate = _cme_get_json(sess, slate_url, cme_headers)
        products = slate.get("products", []) if isinstance(slate, dict) else slate
        if not isinstance(products, list):
            products = []

        # Select the actual futures product (not an options product returned
        # alongside it). This is the product ID required by TradeDateAndExpirations.
        future_products = [
            p for p in products
            if isinstance(p, dict)
            and str(p.get("globex", "")).upper() == symbol_code
            and p.get("globexTraded")
            and str(p.get("cleared", "")).lower() == "futures"
            and p.get("id") is not None
        ]
        if not future_products:
            sample = [
                {k: p.get(k) for k in ("id", "name", "globex", "cleared", "globexTraded")}
                for p in products[:5] if isinstance(p, dict)
            ]
            return None, None, f"ProductSlate: no matching {symbol_code} futures product; sample={sample}"

        future_product_id = int(future_products[0]["id"])
        expiry_url = (
            "https://www.cmegroup.com/CmeWS/mvc/Settlements/Options/TradeDateAndExpirations/"
            f"{future_product_id}"
        )
        expiry_rows = _cme_get_json(sess, expiry_url, cme_headers)
        if not isinstance(expiry_rows, list):
            return None, None, f"TradeDateAndExpirations: unexpected response {type(expiry_rows).__name__}"

        now = datetime.now(timezone.utc)
        candidates = []
        for option_series in expiry_rows:
            if not isinstance(option_series, dict):
                continue
            option_product_id = option_series.get("productId")
            if not option_product_id:
                continue
            for exp in option_series.get("expirations") or []:
                if not isinstance(exp, dict):
                    continue
                exp_info = exp.get("expiration") or {}
                exp_code = exp_info.get("code") if isinstance(exp_info, dict) else None
                exp_date = _cme_expiration_date(exp_info, exp.get("label"))
                if not exp_code or not exp_date:
                    continue
                # Include monthly, weekly and daily listed series. Discard
                # expired contracts and choose the nearest remaining expiry.
                if exp_date.date() >= now.date():
                    candidates.append((exp_date, int(option_product_id), str(exp_code), option_series.get("label", "")))

        if not candidates:
            return None, None, "TradeDateAndExpirations: no future expiration with a CME month code"

        candidates.sort(key=lambda x: x[0])
        # Try the nearest expiry first; if it has no usable quote, try the next.
        for exp_date, option_product_id, exp_code, series_label in candidates[:8]:
            ts = int(time.time() * 1000)
            quote_url = (
                f"https://www.cmegroup.com/CmeWS/mvc/Quotes/Option/"
                f"{option_product_id}/G/{urllib.parse.quote(exp_code)}/ALL?_={ts}"
            )
            try:
                quote_data = _cme_get_json(sess, quote_url, cme_headers)
            except Exception as exc:
                notes.append(f"Quotes({option_product_id}/{exp_code}): {str(exc)[:100]}")
                continue

            quotes = (
                quote_data.get("quotes")
                or quote_data.get("optionContractQuotes")
                or quote_data.get("optionQuotes")
                or []
            ) if isinstance(quote_data, dict) else []
            if not quotes:
                notes.append(f"Quotes({option_product_id}/{exp_code}): empty")
                continue

            valid_quotes = [q for q in quotes if isinstance(q, dict) and parse_cme_num(q.get("strikePrice")) is not None]
            if not valid_quotes:
                notes.append(f"Quotes({option_product_id}/{exp_code}): no strike prices")
                continue

            best_q = min(valid_quotes, key=lambda q: abs(parse_cme_num(q.get("strikePrice")) - fut_price))
            strike = parse_cme_num(best_q.get("strikePrice"))
            dte_days = max((exp_date - now).total_seconds() / 86400.0 + 0.75, 0.5)
            T = dte_days / 365.0
            ivs = []
            for side, is_call in (("call", True), ("put", False)):
                side_data = best_q.get(side) or {}
                if not isinstance(side_data, dict):
                    continue
                # Last is preferable when present; Prior Settle is the fallback.
                px = parse_cme_num(side_data.get("last"))
                if px is None or px <= 0:
                    px = parse_cme_num(side_data.get("priorSettle"))
                if px and strike:
                    iv = black76_iv(px, fut_price, strike, T, is_call=is_call)
                    if iv is not None and 3.0 < iv < 250.0:
                        ivs.append(iv)

            if ivs:
                atm_iv = round(sum(ivs) / len(ivs), 2)
                label = str(series_label or "CME Options")
                return (
                    atm_iv,
                    f"CME Direct ({exp_code} · {label})",
                    f"OK (future_pid={future_product_id}, option_pid={option_product_id}, exp={exp_code}, dte={dte_days:.2f}d, K={strike})",
                )
            notes.append(f"Quotes({option_product_id}/{exp_code}): IV unavailable at K={strike}")

        return None, None, " | ".join(notes[:8]) or "CME: no usable option quotes"
    except Exception as exc:
        return None, None, f"CME Error: {str(exc)[:220]}"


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
