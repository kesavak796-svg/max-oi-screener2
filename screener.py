"""Max OI screener: top 100 liquid F&O stocks. Usage: python screener.py [bhavcopy.csv|zip]"""
import csv, html, io, os, sys, urllib.request, zipfile
from datetime import datetime, timedelta, timezone
from collections import defaultdict

TOP, NEAR = 100, 2.0  # number of stocks, near range %
URL = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{}_F_0000.csv.zip"

def unzip(data):
    if data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data))
        data = z.read(z.namelist()[0])
    return data.decode("utf-8-sig")

def fetch():
    day = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    error = None
    for _ in range(10):  # go back past holidays
        req = urllib.request.Request(URL.format(day.strftime("%Y%m%d")),
              headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return unzip(r.read())
        except Exception as e:
            error = e
        day -= timedelta(days=1)
    sys.exit(f"Download failed: {error}")

def screen(text):
    data = defaultdict(list); value = defaultdict(float); date = ""
    for r in csv.DictReader(io.StringIO(text)):
        date = r["TradDt"]
        if r["FinInstrmTp"] != "STO" or r["XpryDt"] <= date:
            continue
        data[r["TckrSymb"]].append(r)
        value[r["TckrSymb"]] += float(r["TtlTrfVal"] or 0)
    out = []
    for s in sorted(value, key=value.get, reverse=True)[:TOP]:
        exp = min(r["XpryDt"] for r in data[s])
        rows = [r for r in data[s] if r["XpryDt"] == exp]
        spot = float(rows[0]["UndrlygPric"])
        def top(t):
            c = [r for r in rows if r["OptnTp"] == t and float(r["OpnIntrst"] or 0) > 0]
            if not c: return None
            b = max(c, key=lambda r: float(r["OpnIntrst"]))
            k = float(b["StrkPric"])
            return k, int(float(b["OpnIntrst"])), (k - spot) / spot * 100
        ce, pe = top("CE"), top("PE")
        if not (spot > 0 and ce and pe): continue
        cn, pn = abs(ce[2]) <= NEAR, abs(pe[2]) <= NEAR
        sig = "Put + Call Near" if cn and pn else "Put Near" if pn else "Call Near" if cn else "Out of Range"
        out.append([s, exp, f"{spot:,.2f}", f"{ce[0]:g}", f"{ce[1]:,}", f"{ce[2]:+.2f}%",
                    f"{pe[0]:g}", f"{pe[1]:,}", f"{pe[2]:+.2f}%", sig])
    return date, out

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Max OI Screener</title><style>
:root{color-scheme:light dark}body{font:14px system-ui;margin:12px}div{overflow:auto}
table{border-collapse:collapse;white-space:nowrap}td,th{padding:6px 10px;border-bottom:1px solid #8885;text-align:right}
td:first-child,th:first-child{text-align:left}input,select{font:inherit;padding:6px;margin:0 6px 10px 0}</style>
<h2>Max OI Screener</h2><p>Data date: @DATE@ (EOD)</p>
<input id="q" placeholder="Symbol"><select id="s"><option value="">All signals</option><option>Put Near</option>
<option>Call Near</option><option>Put + Call Near</option><option>Out of Range</option></select>
<div><table><thead><tr><th>Symbol<th>Expiry<th>Spot<th>Max COI Strike<th>COI<th>Distance<th>Max POI Strike<th>POI<th>Distance<th>Signal</thead>
<tbody>@ROWS@</tbody></table></div><script>
function f(){for(const r of document.querySelector("tbody").rows)
r.hidden=!(r.cells[0].textContent.includes(q.value.toUpperCase())&&(!s.value||r.cells[9].textContent===s.value))}
q.oninput=s.onchange=f</script>"""

def main():
    text = unzip(open(sys.argv[1], "rb").read()) if len(sys.argv) > 1 else fetch()
    date, rows = screen(text)
    if not rows: sys.exit("No stock option data found")
    body = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows)
    os.makedirs("docs", exist_ok=True)
    with open("docs/index.html", "w", encoding="utf-8") as f:
        f.write(PAGE.replace("@DATE@", html.escape(date)).replace("@ROWS@", body))
    print(f"{date}: {len(rows)} stocks -> docs/index.html")

main()
