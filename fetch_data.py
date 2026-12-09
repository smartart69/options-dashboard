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

def get_cot(symbol):
    cfg = ASSETS[symbol]
    if cfg["type"] == "disagg":
        base_url = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
        l_col, s_col = "m_money_positions_long_all", "m_money_positions_short_all"
    else:
        base_url = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
        l_col, s_col = "lev_money_positions_long", "lev_money_positions_short"

    params = urllib.parse.urlencode({
        "cftc_contract_market_code": cfg["code"],
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$limit": 12,
    })
    req = urllib.request.Request(f"{base_url}?{params}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        rows = json.loads(resp.read().decode("utf-8"))

    history = []
    for r in reversed(rows):
        long_pos = int(float(r.get(l_col, 0)))
        short_pos = int(float(r.get(s_col, 0)))
        history.append({
            "date": r["report_date_as_yyyy_mm_dd"][:10],
            "long": long_pos,
            "short": short_pos,
            "net": long_pos - short_pos,
        })
    return history

if __name__ == "__main__":
    thai_tz = timezone(timedelta(hours=7))
    output = {
        "updated_at": datetime.now(thai_tz).strftime("%Y-%m-%d %H:%M น. (เวลาไทย)"),
        "cot": {sym: get_cot(sym) for sym in ASSETS},
    }
    with open("cot_data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print("Saved cot_data.json successfully!")
