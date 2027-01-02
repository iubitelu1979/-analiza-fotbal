import re, unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from playwright.sync_api import sync_playwright

TZ = ZoneInfo("Europe/Bucharest")
acum = lambda: datetime.now(TZ)
pint = lambda t: int(re.findall(r"\d+", str(t))[0]) if re.findall(r"\d+", str(t)) else 0

def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"\b(fc|cf|sc|ac|as|cd|ud|sd|rc|ca|cs|fk|sk|nk|bk|if|ik|afc|cfc)\b", "", s)
    return re.sub(r"[^a-z0-9]", "", s)

def match_team(a, b):
    x, y = norm(a), norm(b)
    return bool(x and y and (x in y or y in x or x[:5] == y[:5]))

def calc_dep(txt):
    m = re.search(r"(\d+)\s*\(\s*(\d+)\s*%\s*\)", str(txt))
    if m and int(m.group(2)) > 0:
        return round(int(m.group(1)) / (int(m.group(2)) / 100.0))
    return None

def get_stats(p):
    s = {"c1": None, "c2": None, "g1": 0, "g2": 0, "r1": 0, "r2": 0, "ag": False, "dep": None, "dep_raw": None, "dep_calc": None}
    try:
        for r in p.locator("div[data-testid='wcl-statistics'], div[class*='stat__row']").all():
            l = [x.strip() for x in r.inner_text(timeout=400).split("\n") if x.strip()]
            if len(l) >= 3 and re.search(r"\d+", l[0]) and re.search(r"\d+", l[2]):
                n1, nm, n2 = pint(l[0]), l[1].lower(), pint(l[2])
                if "cornere" in nm or "corner" in nm: s["c1"], s["c2"] = n1, n2
                elif "galbene" in nm or "yellow" in nm: s["g1"], s["g2"], s["ag"] = n1, n2, True
                elif "roșii" in nm or "red" in nm: s["r1"], s["r2"] = n1, n2
                elif "deposedări" in nm or "tackles" in nm:
                    d1, d2 = calc_dep(l[0]), calc_dep(l[2])
                    if d1 is not None and d2 is not None:
                        s["dep"] = d1 + d2
                        s["dep_raw"] = f"{l[0]} + {l[2]}"
                        s["dep_calc"] = f"{d1} + {d2} = {d1 + d2}"
    except Exception: pass
    return s

def scan_meci(p, url, gz, oa, mod):
    d = {"c1r": None, "c2r": None, "cg": None, "co": None, "ca": None, "g1r": None, "gtot": None, "dep": None, "dep_raw": "N/A", "dep_calc": "Fără date", "titlu": url}
    for _ in range(2 if mod > 0 else 1):
        try:
            p.goto(url, wait_until="domcontentloaded", timeout=12000)
            p.wait_for_selector("a[class*='participant__participantName']", timeout=8000)
            sc_all = p.locator("div[class*='detailScore']").first.inner_text(timeout=600)
            nums = [int(x) for x in re.findall(r"\d+", sc_all)]
            if len(nums) >= 2: d["gtot"] = nums[0] + nums[1]
            ech = p.locator("a[class*='participant__participantName']").all_inner_texts()
            ht, at = (ech[0].strip(), ech[1].strip()) if len(ech) >= 2 else ("", "")
            dt_t = p.locator("div[class*='duelParticipant__startTime']").first.inner_text(timeout=400).strip() if p.locator("div[class*='duelParticipant__startTime']").count() > 0 else ""
            if len(nums) >= 2 and ht and at: d["titlu"] = f"{dt_t[:10]} | {ht} {nums[0]}-{nums[1]} {at}".strip(" |")
            if mod in (0, 1):
                try: p.wait_for_selector("div[class*='smv__incidentsHeader'], div[class*='wcl-headerSection']", timeout=2000)
                except Exception: pass
                for h in p.locator("div[class*='smv__incidentsHeader'], div[class*='wcl-headerSection'], div[class*='incidentsHeader'], div[class*='sectionHeader']").all_inner_texts():
                    if "REPRIZA" in h.upper() or "HALF" in h.upper():
                        ns = [int(x) for x in re.findall(r"\d+", re.sub(r"1\.\s*REPRIZ[AĂ]|REPRIZA\s*1|1ST\s*HALF", "", h, flags=re.I))]
                        if len(ns) >= 2: d["g1r"] = ns[0] + ns[1]; break
                if d["g1r"] is None and d["gtot"] == 0: d["g1r"] = 0
            bs = p.locator("a:has-text('STATISTICI'), button:has-text('STATISTICI'), a:has-text('STATS'), button:has-text('STATS')").first
            if bs.count() > 0:
                bs.click(force=True)
                p.wait_for_selector("div[data-testid='wcl-statistics'], div[class*='stat__row']", timeout=7000)
                if mod in (1, 2):
                    st = get_stats(p)
                    if st["dep"] is not None:
                        d["dep"], d["dep_raw"], d["dep_calc"] = st["dep"], st["dep_raw"], st["dep_calc"]
                    if mod == 1:
                        if match_team(gz, ht): d["cg"] = st["c1"]
                        elif match_team(gz, at): d["cg"] = st["c2"]
                        if match_team(oa, ht): d["co"] = st["c1"]
                        elif match_team(oa, at): d["co"] = st["c2"]
                        b2 = p.locator("a[href*='statistici/2'], a[href*='stats/2'], a:has-text('REPRIZA 2'), button:has-text('REPRIZA 2'), a:has-text('2ND HALF'), button:has-text('2ND HALF')").first
                        if b2.count() > 0:
                            href2 = b2.get_attribute("href")
                            if href2: p.goto(href2 if href2.startswith("http") else "https://flashscore.ro" + href2, wait_until="domcontentloaded", timeout=8000)
                            else: b2.click(force=True)
                            p.wait_for_selector("div[data-testid='wcl-statistics'], div[class*='stat__row']", timeout=6000)
                            s2 = get_stats(p)
                            if s2["c1"] is not None and s2["c2"] is not None: d["c2r"] = s2["c1"] + s2["c2"]
                if mod in (0, 1):
                    b1 = p.locator("a[href*='statistici/1'], a[href*='stats/1'], a:has-text('REPRIZA 1'), button:has-text('REPRIZA 1'), a:has-text('1ST HALF'), button:has-text('1ST HALF')").first
                    if b1.count() > 0:
                        href1 = b1.get_attribute("href")
                        if href1: p.goto(href1 if href1.startswith("http") else "https://flashscore.ro" + href1, wait_until="domcontentloaded", timeout=8000)
                        else: b1.click(force=True)
                        p.wait_for_selector("div[data-testid='wcl-statistics'], div[class*='stat__row']", timeout=6000)
                        s1 = get_stats(p)
                        if s1["c1"] is not None and s1["c2"] is not None: d["c1r"] = s1["c1"] + s1["c2"]
                        if s1["ag"] or s1["r1"] > 0 or s1["r2"] > 0: d["ca"] = s1["g1"] + s1["g2"] + s1["r1"] + s1["r2"]
                        elif s1["c1"] is not None: d["ca"] = 0
                if mod == 0 or (mod == 1 and d["cg"] is not None) or (mod == 2 and d["dep"] is not None): break
        except Exception: p.wait_for_timeout(300)
    return d
def proc(v, tip, pr, total_cerut):
    vv = [x for x in v if x is not None]
    if len(vv) < total_cerut: return f"Date incomplete ({len(vv)}/{total_cerut} meciuri)"
    ok = sum(1 for x in vv if (x < pr if tip == "sub" else x > pr))
    p = (ok / total_cerut) * 100
    return f"{p:.0f}% ({ok}/{total_cerut} meciuri){' [PESTE 90%]' if p >= 90 else ''}"

def ruleaza():
    ora_s, rap, sl = acum().strftime("%H:%M"), [], chr(47)
    baza = "https:" + sl + sl + "www.flashscore.ro"
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True)
        ctx = br.new_context(viewport={"width": 1280, "height": 900}, timezone_id="Europe/Bucharest")
        ctx.route("**/*", lambda r: r.abort() if r.request.resource_type in ["image", "font", "media", "stylesheet"] else r.continue_())
        pg, pm = ctx.new_page(), ctx.new_page()
        pg.goto(baza + sl, wait_until="domcontentloaded", timeout=20000)
        pg.wait_for_selector("div[id^='g_1_']", timeout=20000)
        meciuri = {}
        for _ in range(65):
            for b in pg.locator("text=/arată meciuri|show more/i").all():
                try: b.click(force=True, timeout=150)
                except Exception: pass
            for el in pg.locator("div[id^='g_1_']").all():
                try:
                    idm = el.get_attribute("id")
                    if not idm or idm in meciuri: continue
                    ln = [x.strip() for x in el.inner_text(timeout=250).split("\n") if x.strip()]
                    mo = re.search(r"\b(\d{2}:\d{2})\b", ln[0]) if len(ln) >= 3 else None
                    if not mo or mo.group(1) < ora_s: continue
                    hf = el.locator("a").first.get_attribute("href")
                    if hf:
                        full = hf if hf.startswith("http") else baza + hf
                        h2h = (full.split("?")[0].rstrip(sl) + sl + "h2h" + sl + "total" + sl + "?" + full.split("?", 1)[1]) if "?" in full else (full.rstrip(sl) + sl + "h2h" + sl + "total" + sl)
                        meciuri[idm] = {"ora": mo.group(1), "g": ln[1], "o": ln[2], "t": f"{ln[1]} - {ln[2]}", "h2h": h2h}
                except Exception: pass
            pg.evaluate("window.scrollBy(0, 500)"); pg.wait_for_timeout(350)
        for m in meciuri.values():
            try:
                pg.goto(m["h2h"], wait_until="domcontentloaded", timeout=10000)
                pg.wait_for_selector("div.h2h__section, div[class*='h2h__section']", timeout=6000)
            except Exception: continue
            sec = pg.locator("div.h2h__section, div[class*='h2h__section']").all()
            if len(sec) < 3: continue
            lks = lambda s_el: list(dict.fromkeys([h if h.startswith("http") else baza + h for a in s_el.locator("a[href]").all() for h in [a.get_attribute("href")] if h and "mid=" in h]))
            ld6, lg, lo = lks(sec[2])[:6], lks(sec[0])[:5], lks(sec[1])[:5]
            if len(ld6) < 3 or len(lg) < 5 or len(lo) < 5: continue
            ld = ld6[:5]
            dd = [scan_meci(pm, u, m["g"], m["o"], 1) for u in ld]
            dd6 = dd + ([scan_meci(pm, ld6[5], m["g"], m["o"], 2)] if len(ld6) == 6 else [])
            dg = [scan_meci(pm, u, m["g"], m["o"], 0) for u in lg]
            do = [scan_meci(pm, u, m["g"], m["o"], 0) for u in lo]
            tot, nz, mm = dd + dg + do, lambda arr, k: [x[k] for x in arr if x[k] is not None], lambda a: f"{min(a)} / {max(a)}" if a else "N/A"
            nd, nt = len(dd), len(tot)
            rnd = [["Total goluri Repriza 1 - Sub 2,5", proc(nz(tot, "g1r"), "sub", 2.5, nt)], ["Total cartonașe Repriza 1 - Sub 2,5", proc(nz(tot, "ca"), "sub", 2.5, nt)], ["Total cornere Repriza 1 - Sub 8,5 (Doar H2H)", proc(nz(dd, "c1r"), "sub", 8.5, nd)], ["Total cornere Repriza 2 - Peste 1,5 (Doar H2H)", proc(nz(dd, "c2r"), "peste", 1.5, nd)], [f"Total cornere meci {m['g']} - Peste 1,5 (Doar H2H)", proc(nz(dd, "cg"), "peste", 1.5, nd)], [f"Total cornere meci {m['o']} - Peste 1,5 (Doar H2H)", proc(nz(dd, "co"), "peste", 1.5, nd)]]
            if any(r[1].startswith("100%") for r in rnd):
                info = [["Ora / Meci", f"{m['ora']} | {m['t']}"], ["Meciuri analizate", f"{len(dd)} directe + {len(dg)} gazde + {len(do)} oaspeți"], ["Maxim cornere Repriza 1 (Doar H2H)", str(max(nz(dd, "c1r"))) if nz(dd, "c1r") else "N/A"], ["Minim cornere Repriza 2 (Doar H2H)", str(min(nz(dd, "c2r"))) if nz(dd, "c2r") else "N/A"], ["Cartonașe 1R Min / Max (Doar H2H)", mm(nz(dd, "ca"))], ["--- PROCENTAJE CERINȚE ---", "---"]] + rnd
                dep_rows = [["", ""], ["--- DEPOSEDĂRI ULTIMELE 6 H2H ---", "Deposedări câștigate -> Total calculat"]] + [[x["titlu"], f"{x['dep_raw']} -> {x['dep_calc']}"] for x in dd6]
                df = pd.DataFrame(info + dep_rows, columns=["Indicator", "Rezultat"])
                rap.append((m["t"], df))
        br.close()
    if rap:
        fn = f"Analiza_Fotbal_{acum().strftime('%Y%m%d_%H%M')}.xlsx"
        with pd.ExcelWriter(fn, engine="openpyxl") as w:
            for i, (tit, df) in enumerate(rap, 1):
                ns = "".join(c for c in f"{i}_{tit}" if c not in "\\/*?:")[:31]
                df.to_excel(w, sheet_name=ns, index=False); w.sheets[ns].column_dimensions["A"].width = 48; w.sheets[ns].column_dimensions["B"].width = 48
        print(f"GATA! Salvate {len(rap)} meciuri in {fn}")

if __name__ == "__main__": ruleaza()
