import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ASSETS = {
    "GC": {"code": "088691", "type": "disagg"},
    "ES": {"code": "13874A", "type": "tff"},
    "NQ": {"code": "209742", "type": "tff"},
    "YM": {"code": "124603", "type": "tff"},
}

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
            ("Swap Dealers", ["swap_positions_long_all", "swap_positions_long"], ["swap_positions_short_all", "swap_positions_short"], ["swap_positions_spread_all", "swap_positions_spread"]),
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
    req = urllib.request.Request(f"{base_url}?{params}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        rows = list(reversed(json.loads(resp.read().decode("utf-8"))))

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

if __name__ == "__main__":
    thai_tz = timezone(timedelta(hours=7))
    cot_history = {}
    cot_detail = {}
    for sym in ASSETS:
        h, d = get_cot(sym)
        cot_history[sym] = h
        cot_detail[sym] = d

    output = {
        "updated_at": datetime.now(thai_tz).strftime("%Y-%m-%d %H:%M น. (เวลาไทย)"),
        "cot": cot_history,
        "cot_detail": cot_detail,
    }
    with open("cot_data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print("Saved cot_data.json successfully!")
