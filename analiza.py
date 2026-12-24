import re
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from playwright.sync_api import sync_playwright

MAX_INDIRECTE_PER_ECHIPA = 5
PRAG_PROCENTUAL = 90.0
FUS_ORAR = ZoneInfo("Europe/Bucharest")

def acum_ro():
    return datetime.now(FUS_ORAR)

def ora_curenta_str():
    return acum_ro().strftime("%H:%M")

def parseaza_int(text):
    numere = re.findall(r"\d+", str(text))
    return int(numere[0]) if numere else 0

def potriveste_echipa(nume_cautat, nume_pagina):
    a = re.sub(r"[^a-z0-9]", "", nume_cautat.lower())
    b = re.sub(r"[^a-z0-9]", "", nume_pagina.lower())
    if not a or not b:
        return False
    return a in b or b in a or a[:5] == b[:5]

def extrage_minut_primul_gol(page):
    try:
        randuri = page.locator("div[class*='incident'], div[data-testid*='incident']").all()
        for r in randuri:
            txt = r.inner_text(timeout=1000).strip()
            if re.search(r"\b\d+\s*-\s*\d+\b", txt):
                m_min = re.search(r"\b(\d+)(?:\+\d+)?'", txt)
                if m_min:
                    return int(m_min.group(1))
    except Exception:
        pass
    return None

def extrage_statistici_curente(page):
    stats = {
        "cornere_1": None, "cornere_2": None,
        "faulturi_1": None, "faulturi_2": None,
        "suturi_1": None, "suturi_2": None,
        "galbene_1": 0, "galbene_2": 0,
        "rosii_1": 0, "rosii_2": 0,
        "are_galbene": False,
    }
    try:
        randuri = page.locator("div[data-testid='wcl-statistics'], div[class*='stat__row']").all()
        for r in randuri:
            linii = [x.strip() for x in r.inner_text(timeout=1000).split("\n") if x.strip()]
            if len(linii) >= 3:
                v1, nume, v2 = linii[0], linii[1].lower(), linii[2]
                if not (re.search(r"\d+", v1) and re.search(r"\d+", v2)):
                    continue
                n1, n2 = parseaza_int(v1), parseaza_int(v2)
                if "cornere" in nume:
                    stats["cornere_1"], stats["cornere_2"] = n1, n2
                elif "faulturi" in nume:
                    stats["faulturi_1"], stats["faulturi_2"] = n1, n2
                elif "total șuturi" in nume or nume == "șuturi":
                    stats["suturi_1"], stats["suturi_2"] = n1, n2
                elif "cartonașe galbene" in nume:
                    stats["galbene_1"], stats["galbene_2"] = n1, n2
                    stats["are_galbene"] = True
                elif "cartonașe roșii" in nume:
                    stats["rosii_1"], stats["rosii_2"] = n1, n2
    except Exception:
        pass
    return stats

def analizeaza_partida_trecuta(context, url_meci, titlu_meci, nume_gazda_curenta, nume_oaspete_curent):
    p = context.new_page()
    date = {
        "meci": titlu_meci,
        "min_primul_gol": None,
        "cornere_1r_tot": None,
        "cornere_meci_gazda": None,
        "cornere_meci_oaspete": None,
        "cartonase_1r_tot": None,
        "faulturi_gazda": None,
        "faulturi_oaspete": None,
        "suturi_gazda": None,
        "suturi_oaspete": None,
    }
    try:
        p.goto(url_meci, wait_until="domcontentloaded", timeout=35000)
        p.wait_for_selector("a[class*='participant__participantName']", timeout=25000)
        p.wait_for_timeout(1200)
        date["min_primul_gol"] = extrage_minut_primul_gol(p)

        echipe_meci = p.locator("a[class*='participant__participantName']").all_inner_texts()
        home_trecut = echipe_meci[0].strip() if len(echipe_meci) >= 2 else ""
        away_trecut = echipe_meci[1].strip() if len(echipe_meci) >= 2 else ""

        btn_stats = p.locator("a:has-text('STATISTICI'), button:has-text('STATISTICI'), a:has-text('Statistici')").first
        if btn_stats.count() > 0:
            btn_stats.click()
            p.wait_for_selector("div[data-testid='wcl-statistics'], div[class*='stat__row']", timeout=25000)
            p.wait_for_timeout(800)
            st_meci = extrage_statistici_curente(p)

            for nume_echipa, cheie_f, cheie_s, cheie_c in [
                (nume_gazda_curenta, "faulturi_gazda", "suturi_gazda", "cornere_meci_gazda"),
                (nume_oaspete_curent, "faulturi_oaspete", "suturi_oaspete", "cornere_meci_oaspete")
            ]:
                if potriveste_echipa(nume_echipa, home_trecut):
                    date[cheie_f] = st_meci["faulturi_1"]
                    date[cheie_s] = st_meci["suturi_1"]
                    date[cheie_c] = st_meci["cornere_1"]
                elif potriveste_echipa(nume_echipa, away_trecut):
                    date[cheie_f] = st_meci["faulturi_2"]
                    date[cheie_s] = st_meci["suturi_2"]
                    date[cheie_c] = st_meci["cornere_2"]

            btn_1r = p.locator("a:has-text('REPRIZA 1'), button:has-text('REPRIZA 1')").first
            if btn_1r.count() > 0:
                btn_1r.click()
                p.wait_for_timeout(2500)
                p.wait_for_selector("div[data-testid='wcl-statistics'], div[class*='stat__row']", timeout=25000)
                st_1r = extrage_statistici_curente(p)
                if st_1r["cornere_1"] is not None and st_1r["cornere_2"] is not None:
                    date["cornere_1r_tot"] = st_1r["cornere_1"] + st_1r["cornere_2"]
                if st_1r["are_galbene"] or st_1r["rosii_1"] > 0 or st_1r["rosii_2"] > 0:
                    date["cartonase_1r_tot"] = st_1r["galbene_1"] + st_1r["galbene_2"] + st_1r["rosii_1"] + st_1r["rosii_2"]
                elif st_1r["cornere_1"] is not None:
                    date["cartonase_1r_tot"] = 0
    except Exception:
        pass
    finally:
        p.close()
    return date
def calculeaza_procent_conditie(valori, tip, prag):
    valori_valide = [v for v in valori if v is not None]
    if not valori_valide:
        return "Date insuficiente"
    n = len(valori_valide)
    if tip == "sub":
        reusite = sum(1 for v in valori_valide if v < prag)
    else:
        reusite = sum(1 for v in valori_valide if v > prag)
    procent = (reusite / n) * 100
    eticheta = " [PESTE 90%]" if procent >= PRAG_PROCENTUAL else ""
    return f"{procent:.0f}% ({reusite}/{n} meciuri){eticheta}"

def construieste_url_h2h(url_meci, baza_url):
    full = url_meci if url_meci.startswith("http") else baza_url + url_meci
    slash = chr(47)
    if "?" in full:
        parte1, parte2 = full.split("?", 1)
        return parte1.rstrip(slash) + slash + "h2h" + slash + "total" + slash + "?" + parte2
    return full.rstrip(slash) + slash + "h2h" + slash + "total" + slash

def ruleaza():
    ora_start = ora_curenta_str()
    print(f"=== Pornire analiză la ora {ora_start} (ora României) ===")
    rapoarte_meciuri = []
    slash = chr(47)
    baza_url = "https:" + slash + slash + "www.flashscore.ro"

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, timezone_id="Europe/Bucharest")
        context.route("**/*", lambda route: route.abort() if route.request.resource_type in ["image", "font", "media"] else route.continue_())
        page = context.new_page()

        print("Deschid Flashscore...")
        page.goto(baza_url + slash, wait_until="domcontentloaded", timeout=35000)
        page.wait_for_selector("div[id^='g_1_']", timeout=35000)

        try:
            page.locator("#onetrust-accept-btn-handler").click(timeout=2000)
        except Exception:
            pass

        print("Scanez toată pagina și deschid toate competițiile ('arată meciuri')...")
        meciuri_dict = {}

        for pas in range(25):
            try:
                butoane = page.locator("text=/arată meciuri/i").all()
                for btn in butoane:
                    try:
                        btn.click(timeout=300)
                        page.wait_for_timeout(250)
                    except Exception:
                        continue
            except Exception:
                pass

            for el in page.locator("div[id^='g_1_']").all():
                try:
                    id_m = el.get_attribute("id")
                    if not id_m or id_m in meciuri_dict:
                        continue
                    linii = [x.strip() for x in el.inner_text(timeout=400).split("\n") if x.strip()]
                    if len(linii) < 3:
                        continue
                    m_ora = re.search(r"\b(\d{2}:\d{2})\b", linii[0])
                    if not m_ora:
                        continue
                    ora = m_ora.group(1)
                    if ora < ora_start:
                        continue
                    gazde, oaspeti = linii[1], linii[2]
                    href = el.locator("a").first.get_attribute("href")
                    if not href:
                        continue
                    meciuri_dict[id_m] = {
                        "ora": ora, "gazde": gazde, "oaspeti": oaspeti,
                        "titlu": f"{gazde} - {oaspeti}",
                        "url_h2h": construieste_url_h2h(href, baza_url)
                    }
                except Exception:
                    continue

            page.evaluate("window.scrollBy(0, 700)")
            page.wait_for_timeout(350)

        meciuri_azi = list(meciuri_dict.values())
        print(f"Meciuri eligibile colectate după ora {ora_start}: {len(meciuri_azi)}\n")

        for idx, m in enumerate(meciuri_azi, 1):
            print(f"[{idx}/{len(meciuri_azi)}] Deschid H2H: {m['ora']} | {m['titlu']}")
            try:
                page.goto(m["url_h2h"], wait_until="domcontentloaded", timeout=35000)
                page.wait_for_selector("div.h2h__section, div[class*='h2h__section']", timeout=25000)
                page.wait_for_timeout(1200)
            except Exception:
                print("  -> Sărit: pagina H2H nu s-a încărcat în 25 secunde.")
                continue

            try:
                butoane_mai_multe = page.locator("a:has-text('Arată mai multe meciuri'), button:has-text('Arată mai multe meciuri')").all()
                if len(butoane_mai_multe) >= 3:
                    butoane_mai_multe[-1].click(timeout=2000)
                    page.wait_for_timeout(1500)
            except Exception:
                pass

            sectiuni = page.locator("div.h2h__section, div[class*='h2h__section']").all()
            if len(sectiuni) < 3:
                sectiuni = page.locator("div:has(> div:has-text('ULTIMELE MECIURI')), div:has(> div:has-text('MECIURI DIRECTE'))").all()

            if len(sectiuni) < 3:
                print(f"  -> Sărit: nu am găsit cele 3 tabele H2H (găsite: {len(sectiuni)}).")
                continue

            randuri_gazde = sectiuni[0].locator("a[href]").all()[:MAX_INDIRECTE_PER_ECHIPA]
            randuri_oaspeti = sectiuni[1].locator("a[href]").all()[:MAX_INDIRECTE_PER_ECHIPA]
            randuri_directe = sectiuni[2].locator("a[href]").all()

            def extrage_linkuri(elemente_a):
                rez = []
                vazute = set()
                for a in elemente_a:
                    try:
                        href = a.get_attribute("href")
                        if not href or "mid=" not in href or href in vazute:
                            continue
                        vazute.add(href)
                        txt = a.inner_text(timeout=500).replace("\n", " ").strip()
                        url_full = href if href.startswith("http") else baza_url + href
                        rez.append((url_full, txt))
                    except Exception:
                        continue
                return rez

            linkuri_directe = extrage_linkuri(randuri_directe)
            linkuri_gazde = extrage_linkuri(randuri_gazde)
            linkuri_oaspeti = extrage_linkuri(randuri_oaspeti)

            if len(linkuri_directe) < 2:
                print(f"  -> Sărit: doar {len(linkuri_directe)} meci(uri) directe.")
                continue

            print(f"  -> Analizez {len(linkuri_directe)} directe + {len(linkuri_gazde)} gazde + {len(linkuri_oaspeti)} oaspeți...")

            date_directe = [analizeaza_partida_trecuta(context, u, t, m["gazde"], m["oaspeti"]) for u, t in linkuri_directe]
            date_gazde = [analizeaza_partida_trecuta(context, u, t, m["gazde"], m["oaspeti"]) for u, t in linkuri_gazde]
            date_oaspeti = [analizeaza_partida_trecuta(context, u, t, m["gazde"], m["oaspeti"]) for u, t in linkuri_oaspeti]
            toate_meciurile = date_directe + date_gazde + date_oaspeti

            goluri_valide = [x for x in toate_meciurile if x["min_primul_gol"] is not None]
            info_gol_rapid = f"Min. {min(goluri_valide, key=lambda x: x['min_primul_gol'])['min_primul_gol']} ({min(goluri_valide, key=lambda x: x['min_primul_gol'])['meci']})" if goluri_valide else "Fără gol înregistrat"

            c1r_h2h = [x["cornere_1r_tot"] for x in date_directe if x["cornere_1r_tot"] is not None]
            corn_meci_gazda_h2h = [x["cornere_meci_gazda"] for x in date_directe if x["cornere_meci_gazda"] is not None]
            corn_meci_oaspete_h2h = [x["cornere_meci_oaspete"] for x in date_directe if x["cornere_meci_oaspete"] is not None]
            fg_h2h = [x["faulturi_gazda"] for x in date_directe if x["faulturi_gazda"] is not None]
            fo_h2h = [x["faulturi_oaspete"] for x in date_directe if x["faulturi_oaspete"] is not None]
            sg_h2h = [x["suturi_gazda"] for x in date_directe if x["suturi_gazda"] is not None]
            so_h2h = [x["suturi_oaspete"] for x in date_directe if x["suturi_oaspete"] is not None]
            cart1r_h2h = [x["cartonase_1r_tot"] for x in date_directe if x["cartonase_1r_tot"] is not None]

            cart1r_toate = [x["cartonase_1r_tot"] for x in toate_meciurile if x["cartonase_1r_tot"] is not None]
            sut_gazda_toate = [x["suturi_gazda"] for x in (date_directe + date_gazde) if x["suturi_gazda"] is not None]
            sut_oaspete_toate = [x["suturi_oaspete"] for x in (date_directe + date_oaspeti) if x["suturi_oaspete"] is not None]
            fault_gazda_toate = [x["faulturi_gazda"] for x in (date_directe + date_gazde) if x["faulturi_gazda"] is not None]
            fault_oaspete_toate = [x["faulturi_oaspete"] for x in (date_directe + date_oaspeti) if x["faulturi_oaspete"] is not None]

            tot_m = len(toate_meciurile)
            fara_gol_10 = sum(1 for x in toate_meciurile if x["min_primul_gol"] is None or x["min_primul_gol"] > 10)
            proc_fara_gol_10 = (fara_gol_10 / tot_m) * 100 if tot_m else 0
            eticheta_10 = " [PESTE 90%]" if proc_fara_gol_10 >= PRAG_PROCENTUAL else ""
            rez_fara_gol_10 = f"{proc_fara_gol_10:.0f}% ({fara_gol_10}/{tot_m} meciuri){eticheta_10}"

            sut_g_str = f"{min(sg_h2h)} / {max(sg_h2h)}" if sg_h2h else "N/A"
            sut_o_str = f"{min(so_h2h)} / {max(so_h2h)}" if so_h2h else "N/A"
            cart_1r_str = f"{min(cart1r_h2h)} / {max(cart1r_h2h)}" if cart1r_h2h else "N/A"
            corn_1r_str = f"{min(c1r_h2h)} / {max(c1r_h2h)}" if c1r_h2h else "N/A"

            randuri_procente = [
                ["Total cartonașe Repriza 1 - Peste 0,5", calculeaza_procent_conditie(cart1r_toate, "peste", 0.5)],
                ["Total cartonașe Repriza 1 - Sub 2,5", calculeaza_procent_conditie(cart1r_toate, "sub", 2.5)],
                ["Total cornere Repriza 1 - Sub 8,5 (Doar H2H)", calculeaza_procent_conditie(c1r_h2h, "sub", 8.5)],
                [f"Total cornere meci {m['gazde']} - Peste 1,5 (Doar H2H)", calculeaza_procent_conditie(corn_meci_gazda_h2h, "peste", 1.5)],
                [f"Total cornere meci {m['oaspeti']} - Peste 1,5 (Doar H2H)", calculeaza_procent_conditie(corn_meci_oaspete_h2h, "peste", 1.5)],
                ["Fără gol înainte de minutul 10", rez_fara_gol_10],
                [f"Total șuturi {m['gazde']} - Peste 7,5", calculeaza_procent_conditie(sut_gazda_toate, "peste", 7.5)],
                [f"Total șuturi {m['oaspeti']} - Peste 7,5", calculeaza_procent_conditie(sut_oaspete_toate, "peste", 7.5)],
                [f"Total faulturi {m['gazde']} - Peste 7,5", calculeaza_procent_conditie(fault_gazda_toate, "peste", 7.5)],
                [f"Total faulturi {m['oaspeti']} - Peste 7,5", calculeaza_procent_conditie(fault_oaspete_toate, "peste", 7.5)],
            ]

            tabel = pd.DataFrame([
                ["Ora / Meci", f"{m['ora']} | {m['titlu']}"],
                ["Meciuri analizate", f"{len(date_directe)} directe + {len(date_gazde)} gazde + {len(date_oaspeti)} oaspeți"],
                ["Cel mai rapid gol (Toate)", info_gol_rapid],
                ["Cornere 1R Min / Max (Doar H2H)", corn_1r_str],
                ["Minim faulturi/meci (Doar H2H)", f"{m['gazde']}: {min(fg_h2h) if fg_h2h else 'N/A'} | {m['oaspeti']}: {min(fo_h2h) if fo_h2h else 'N/A'}"],
                ["Șuturi Min / Max (Doar H2H)", f"{m['gazde']}: {sut_g_str} | {m['oaspeti']}: {sut_o_str}"],
                ["Cartonașe 1R Min / Max (Doar H2H)", cart_1r_str],
                ["--- PROCENTAJE CERINȚE ---", "----------------------------------------"],
            ] + randuri_procente, columns=["Indicator", "Rezultat"])

            print("\n" + tabel.to_string(index=False) + "\n" + "=" * 70)

            are_100 = any(r[1].startswith("100%") for r in randuri_procente)
            if are_100:
                rapoarte_meciuri.append((m["titlu"], tabel))

        browser.close()

    if rapoarte_meciuri:
        nume_fisier = f"Analiza_Fotbal_{acum_ro().strftime('%Y%m%d_%H%M')}.xlsx"
        with pd.ExcelWriter(nume_fisier, engine="openpyxl") as writer:
            for idx, (titlu, df) in enumerate(rapoarte_meciuri, 1):
                nume_sheet = re.sub(r'[\\/*?:\[\]]', '', f"{idx}_{titlu}")[:31]
                df.to_excel(writer, sheet_name=nume_sheet, index=False)
                ws = writer.sheets[nume_sheet]
                ws.column_dimensions["A"].width = 48
                ws.column_dimensions["B"].width = 45
        print(f"\nGATA! Salvate {len(rapoarte_meciuri)} meciuri în: {nume_fisier}")
    else:
        print("\nNu s-au găsit meciuri cu cel puțin un procentaj de 100%.")

if __name__ == "__main__":
    ruleaza()
