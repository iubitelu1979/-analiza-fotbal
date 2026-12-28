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

def get_stats(p):
    s = {"c1": None, "c2": None, "f1": None, "f2": None, "s1": None, "s2": None, "g1": 0, "g2": 0, "r1": 0, "r2": 0, "ag": False}
    try:
        for r in p.locator("div[data-testid='wcl-statistics'], div[class*='stat__row']").all():
            l = [x.strip() for x in r.inner_text(timeout=600).split("\n") if x.strip()]
            if len(l) >= 3 and re.search(r"\d+", l[0]) and re.search(r"\d+", l[2]):
                n1, nm, n2 = pint(l[0]), l[1].lower(), pint(l[2])
                if "cornere" in nm or "corner" in nm: s["c1"], s["c2"] = n1, n2
                elif "faulturi" in nm or "foul" in nm: s["f1"], s["f2"] = n1, n2
                elif "total șuturi" in nm or nm == "șuturi" or "total shots" in nm: s["s1"], s["s2"] = n1, n2
                elif "galbene" in nm or "yellow" in nm: s["g1"], s["g2"], s["ag"] = n1, n2, True
                elif "roșii" in nm or "red" in nm: s["r1"], s["r2"] = n1, n2
    except Exception: pass
    return s

def scan_meci(p, url, gz, oa):
    d = {"c1r": None, "cg": None, "co": None, "ca": None, "fg": None, "fo": None, "ft": None, "sg": None, "so": None, "st": None, "g1r": None, "gtot": None}
    for _ in range(2):
        try:
            p.goto(url, wait_until="domcontentloaded", timeout=20000)
            p.wait_for_selector("a[class*='participant__participantName']", timeout=12000)
            sc = p.locator("div[class*='detailScore__wrapper']").first.inner_text(timeout=1000)
            nums = [int(x) for x in re.findall(r"\d+", sc)]
            if len(nums) >= 2: d["gtot"] = nums[0] + nums[1]
            for h in p.locator("div[class*='smv__incidentsHeader'], div[class*='sectionHeader']").all_inner_texts():
                if "REPRIZA 1" in h.upper() or "1ST HALF" in h.upper():
                    ns = [int(x) for x in re.findall(r"\d+", re.sub(r"REPRIZA\s*1|1ST\s*HALF", "", h, flags=re.I))]
                    if len(ns) >= 2: d["g1r"] = ns[0] + ns[1]; break
            if d["g1r"] is None:
                m1 = re.search(r"(?:REPRIZA\s*1|1ST\s*HALF)[\s\S]{0,150}?(\d+)\s*[-–]\s*(\d+)", p.locator("body").inner_text(timeout=1000), re.I)
                if m1: d["g1r"] = int(m1.group(1)) + int(m1.group(2))
            ech = p.locator("a[class*='participant__participantName']").all_inner_texts()
            ht, at = (ech[0].strip(), ech[1].strip()) if len(ech) >= 2 else ("", "")
            bs = p.locator("a:has-text('STATISTICI'), button:has-text('STATISTICI'), a:has-text('STATS'), button:has-text('STATS')").first
            if bs.count() > 0:
                bs.click(force=True)
                p.wait_for_selector("div[data-testid='wcl-statistics'], div[class*='stat__row']", timeout=12000)
                p.wait_for_timeout(900)
                st = get_stats(p)
                if st["s1"] is not None or (st["c1"] is not None and (st["c1"] + st["c2"]) > 0):
                    if st["f1"] is not None and st["f2"] is not None: d["ft"] = st["f1"] + st["f2"]
                    if st["s1"] is not None and st["s2"] is not None: d["st"] = st["s1"] + st["s2"]
                    for ne, kf, ks, kc in [(gz, "fg", "sg", "cg"), (oa, "fo", "so", "co")]:
                        if match_team(ne, ht): d[kf], d[ks], d[kc] = st["f1"], st["s1"], st["c1"]
                        elif match_team(ne, at): d[kf], d[ks], d[kc] = st["f2"], st["s2"], st["c2"]
                    b1 = p.locator("a:has-text('REPRIZA 1'), button:has-text('REPRIZA 1'), a:has-text('1ST HALF'), button:has-text('1ST HALF')").first
                    if b1.count() > 0:
                        b1.click(force=True)
                        p.wait_for_timeout(1200)
                        s1 = get_stats(p)
                        if s1["c1"] is not None and s1["c2"] is not None: d["c1r"] = s1["c1"] + s1["c2"]
                        if s1["ag"] or s1["r1"] > 0 or s1["r2"] > 0: d["ca"] = s1["g1"] + s1["g2"] + s1["r1"] + s1["r2"]
                        elif s1["c1"] is not None: d["ca"] = 0
                    break
        except Exception: p.wait_for_timeout(800)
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
        for _ in range(25):
            for b in pg.locator("text=/arată meciuri/i").all():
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
            pg.evaluate("window.scrollBy(0, 1000)"); pg.wait_for_timeout(150)
        for m in meciuri.values():
            try:
                pg.goto(m["h2h"], wait_until="domcontentloaded", timeout=12000)
                pg.wait_for_selector("div.h2h__section, div[class*='h2h__section']", timeout=7000)
            except Exception: continue
            sec = pg.locator("div.h2h__section, div[class*='h2h__section']").all()
            if len(sec) < 3: continue
            lks = lambda s_el: list(dict.fromkeys([h if h.startswith("http") else baza + h for a in s_el.locator("a[href]").all() for h in [a.get_attribute("href")] if h and "mid=" in h]))
            ld, lg, lo = lks(sec[2])[:5], lks(sec[0])[:5], lks(sec[1])[:5]
            if len(ld) < 5 or len(lg) < 5 or len(lo) < 5: continue
            dd, dg, do = [scan_meci(pm, u, m["g"], m["o"]) for u in ld], [scan_meci(pm, u, m["g"], m["o"]) for u in lg], [scan_meci(pm, u, m["g"], m["o"]) for u in lo]
            tot, nz, mm = dd + dg + do, lambda arr, k: [x[k] for x in arr if x[k] is not None], lambda a: f"{min(a)} / {max(a)}" if a else "N/A"
            rnd = [["Total goluri Repriza 1 - Sub 2,5", proc(nz(tot, "g1r"), "sub", 2.5, 15)], ["Total goluri meci - Peste 0,5", proc(nz(tot, "gtot"), "peste", 0.5, 15)], ["Total cartonașe Repriza 1 - Peste 0,5", proc(nz(tot, "ca"), "peste", 0.5, 15)], ["Total cartonașe Repriza 1 - Sub 2,5", proc(nz(tot, "ca"), "sub", 2.5, 15)], ["Total cornere Repriza 1 - Sub 8,5 (Doar H2H)", proc(nz(dd, "c1r"), "sub", 8.5, 5)], [f"Total cornere meci {m['g']} - Peste 1,5 (Doar H2H)", proc(nz(dd, "cg"), "peste", 1.5, 5)], [f"Total cornere meci {m['o']} - Peste 1,5 (Doar H2H)", proc(nz(dd, "co"), "peste", 1.5, 5)], ["Total șuturi meci - Peste 7,5", proc(nz(tot, "st"), "peste", 7.5, 15)], ["Total faulturi meci - Peste 7,5", proc(nz(tot, "ft"), "peste", 7.5, 15)]]
            if any(r[1].startswith("100%") for r in rnd):
                df = pd.DataFrame([["Ora / Meci", f"{m['ora']} | {m['t']}"], ["Meciuri analizate", f"{len(dd)} directe + {len(dg)} gazde + {len(do)} oaspeți"], ["Cornere 1R Min / Max (Doar H2H)", mm(nz(dd, "c1r"))], ["Minim faulturi/meci (Doar H2H)", f"{m['g']}: {min(nz(dd,'fg')) if nz(dd,'fg') else 'N/A'} | {m['o']}: {min(nz(dd,'fo')) if nz(dd,'fo') else 'N/A'}"], ["Șuturi Min / Max (Doar H2H)", f"{m['g']}: {mm(nz(dd,'sg'))} | {m['o']}: {mm(nz(dd,'so'))}"], ["Cartonașe 1R Min / Max (Doar H2H)", mm(nz(dd, "ca"))], ["--- PROCENTAJE CERINȚE ---", "---"]] + rnd, columns=["Indicator", "Rezultat"])
                rap.append((m["t"], df))
        br.close()
    if rap:
        fn = f"Analiza_Fotbal_{acum().strftime('%Y%m%d_%H%M')}.xlsx"
        with pd.ExcelWriter(fn, engine="openpyxl") as w:
            for i, (tit, df) in enumerate(rap, 1):
                ns = re.sub(r'[\\/*?:\[\]]', '', f"{i}_{tit}")[:31]
                df.to_excel(w, sheet_name=ns, index=False); w.sheets[ns].column_dimensions["A"].width = 48; w.sheets[ns].column_dimensions["B"].width = 45
        print(f"GATA! Salvate {len(rap)} meciuri in {fn}")

if __name__ == "__main__": ruleaza()
