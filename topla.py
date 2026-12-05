"""Gratis'teki tüm ürünlerin fiyatlarını kategori sayfalarından toplar.

Her ürün için data/urunler/<id>.json dosyasına sadece fiyat değiştiğinde yeni bir satır ekler,
data/index.json'a uygulamanın kullandığı özet listeyi yazar ve favori ürünlerden
gerçekten indirime girenler için telefona ntfy bildirimi gönderir.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

from analiz import analiz_et, donem_ozeti, gold_analizi, _tl

KOK = Path(__file__).resolve().parent
VERI = KOK / "data"
URUNLER = VERI / "urunler"
FAVORILER = KOK / "favoriler"
AYAR = json.loads((KOK / "config.json").read_text(encoding="utf-8"))

SITE = "https://www.gratis.com"
SAYFA_BOYU = 24
PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')

oturum = requests.Session()
oturum.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9",
})


def bugun_tr():
    return (datetime.now(timezone.utc) + timedelta(hours=3)).date()


def sayfayi_coz(html):
    """Next.js sayfasına gömülü veriden 'products' listesini çıkarır."""
    parcalar = [json.loads('"' + m.group(1) + '"') for m in PUSH_RE.finditer(html)]
    tum = "".join(parcalar)
    i = tum.find('"products":[')
    if i < 0:
        return []
    urunler, _ = json.JSONDecoder().raw_decode(tum, i + len('"products":'))
    return urunler


def getir(url, deneme=4):
    for d in range(deneme):
        try:
            r = oturum.get(url, timeout=40)
            if r.status_code == 200:
                return r.text
            print(f"  {url} -> HTTP {r.status_code}", flush=True)
            if r.status_code in (403, 429):
                time.sleep(30 * (d + 1))
        except requests.RequestException as e:
            print(f"  {url} -> {e}", flush=True)
        time.sleep(5 * (d + 1))
    return None


def kategoriyi_topla(yol, bulunan):
    sayfa = 1
    hatali = 0
    while sayfa <= 400:
        url = SITE + yol + (f"?page={sayfa}" if sayfa > 1 else "")
        html = getir(url)
        time.sleep(AYAR["istek_arasi_saniye"])
        if html is None:
            hatali += 1
            if hatali >= 3:
                break
            sayfa += 1
            continue
        urunler = sayfayi_coz(html)
        yeni = [u for u in urunler if u.get("id") and u["id"] not in bulunan]
        for u in urunler:
            if u.get("id"):
                bulunan[u["id"]] = u
        if not urunler or not yeni:
            break
        if len(urunler) < SAYFA_BOYU:
            break
        sayfa += 1
    print(f"{yol}: {sayfa} sayfa, toplam {len(bulunan)} ürün", flush=True)
    return hatali


TR_KATLAMA = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iissgguuoocc")


def aciklama_kelimeleri(html):
    """Ürün açıklamasını aramada kullanılacak benzersiz kelimelere indirger (küçük harf, Türkçe karaktersiz)."""
    metin = re.sub(r"<[^>]+>", " ", html or "").lower().translate(TR_KATLAMA)
    kelimeler = []
    for k in re.findall(r"[a-z0-9]{3,}", metin):
        if k not in kelimeler:
            kelimeler.append(k)
    return " ".join(kelimeler[:150])


def kurus(x):
    return round((x or 0) / 100, 2)


def satir(u, gun):
    p = u.get("prices") or {}
    return [gun, kurus(p.get("normalPrice")), kurus(p.get("discountedPrice")),
            kurus(p.get("promotionPrice")), p.get("discountRate") or 0]


def ntfy_gonder(baslik, mesaj, link):
    kanal = AYAR.get("ntfy_kanal")
    if not kanal:
        return
    try:
        requests.post("https://ntfy.sh/", json={
            "topic": kanal, "title": baslik, "message": mesaj,
            "click": link, "tags": ["moneybag"],
        }, timeout=20)
    except requests.RequestException as e:
        print("ntfy hatası:", e)


def main():
    gun = bugun_tr()
    gun_s = gun.isoformat()
    URUNLER.mkdir(parents=True, exist_ok=True)

    # Zamanlanmış yedek denemeler: bugünün verisi zaten varsa tekrar toplama
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and (VERI / "index.json").exists():
        meta = json.loads((VERI / "index.json").read_text(encoding="utf-8")).get("meta", {})
        if meta.get("tarih") == gun_s and meta.get("urun_sayisi", 0) >= 1000:
            print(f"{gun_s} verisi zaten toplanmış; bu deneme atlandı.")
            return

    bulunan = {}
    hatalar = 0
    for yol in AYAR["kategoriler"]:
        hatalar += kategoriyi_topla(yol, bulunan)

    if len(bulunan) < 1000:
        print(f"Sadece {len(bulunan)} ürün bulundu; site engelliyor olabilir. Veri yazılmadı.")
        sys.exit(1)

    eski_index = {}
    index_yolu = VERI / "index.json"
    if index_yolu.exists():
        eski_index = {x["id"]: x for x in json.loads(index_yolu.read_text(encoding="utf-8"))["urunler"]}

    liste = []
    aciklamalar = {}
    degisen = 0
    for uid, u in bulunan.items():
        dosya = URUNLER / f"{uid}.json"
        kayit = json.loads(dosya.read_text(encoding="utf-8")) if dosya.exists() else {"id": uid, "h": []}
        yeni = satir(u, gun_s)
        h = kayit["h"]
        if h and h[-1][0] == gun_s:
            h[-1] = yeni
        elif not h or h[-1][1:] != yeni[1:]:
            h.append(yeni)
            degisen += 1
        kayit["son"] = gun_s
        dosya.write_text(json.dumps(kayit, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        a = analiz_et(h, gun, AYAR["gercek_indirim_esigi"])
        at = u.get("attributes") or {}
        kategoriler = at.get("categories") or []
        aciklamalar[uid] = aciklama_kelimeleri(at.get("description"))
        resim = (u.get("imageUrls") or [{}])[0].get("fileUrl", "")
        # Gratis'in kendi aramasında kullandığı anahtar kelimeler ve ürün tipi bilgileri
        etiketler = []
        for parca in (at.get("keywords") or []) + kategoriler + [at.get("urunTipi"), at.get("urunTuru")]:
            if isinstance(parca, str) and parca.strip() and parca.strip() not in etiketler:
                etiketler.append(parca.strip())
        liste.append({
            "id": uid,
            "ad": at.get("displayName", ""),
            "marka": at.get("brand", ""),
            "kat": kategoriler[-1] if kategoriler else "",
            "ust": kategoriler[0] if kategoriler else "",
            "link": u.get("shareLink", ""),
            "etiket": " ".join(etiketler)[:300],
            "resim": resim.replace("_1024x1024", "_300x300") if resim else "",
            "normal": yeni[1], "kart": yeni[2], "gold": yeni[3], "oran": yeni[4],
            "stok": u.get("stockStatus", ""),
            "durum": a["durum"], "aciklama": a.get("aciklama", ""),
            "gercek_oran": a.get("gercek_oran", 0),
            "min10": a.get("min10"), "min30": a.get("min30"),
            "veri_gun": a.get("veri_gun", 0),
            **donem_ozeti(h, gun),
            **gold_analizi(h, gun, AYAR["gercek_indirim_esigi"]),
        })

    # Bu çalışmada görünmeyen ama önceden bilinen ürünleri "satışta değil" olarak tut
    for uid, x in eski_index.items():
        if uid not in bulunan:
            x["stok"] = "YOK"
            x["durum"] = "satista_degil"
            liste.append(x)

    meta = {"tarih": gun_s, "saat": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "urun_sayisi": len(bulunan), "degisen": degisen, "hatali_sayfa": hatalar}
    index_yolu.write_text(json.dumps({"meta": meta, "urunler": liste}, ensure_ascii=False,
                                     separators=(",", ":")), encoding="utf-8")
    (VERI / "aciklama.json").write_text(json.dumps(aciklamalar, ensure_ascii=False, separators=(",", ":")),
                                        encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))

    bildirimleri_gonder(liste)


def bildirimleri_gonder(liste):
    # favoriler/<id>.txt: ilk satır ürün adı; "hedef: 120" satırı varsa hedef fiyat
    favoriler, hedef = set(), {}
    for p in FAVORILER.glob("*.txt"):
        favoriler.add(p.stem)
        m = re.search(r"hedef\s*[:=]\s*([\d.,]+)", p.read_text(encoding="utf-8", errors="ignore"), re.I)
        if m:
            try:
                hedef[p.stem] = float(m.group(1).replace(",", "."))
            except ValueError:
                pass
    if not favoriler:
        return
    durum_yolu = VERI / "bildirimler.json"
    gonderilen = json.loads(durum_yolu.read_text(encoding="utf-8")) if durum_yolu.exists() else {}
    gold = AYAR.get("takip_fiyati", "gold") == "gold"
    for x in liste:
        if x["id"] not in favoriler:
            continue
        durum = x.get("g_durum") if gold else x["durum"]
        oran = x.get("g_gercek_oran", 0) if gold else x["gercek_oran"]
        fiyat = x["gold"] if gold else x["kart"]
        ref = x.get("g_min30") if gold else x["min30"]
        tur = "Gold & Platinum" if gold else "Gratis Kart"
        h = hedef.get(x["id"])
        if h is not None and fiyat and fiyat <= h:
            anahtar = f"hedef:{x['id']}"
            if gonderilen.get(anahtar) != fiyat:
                ntfy_gonder(f"Hedef fiyata indi: {x['ad'][:80]}",
                            f"{tur}: {_tl(fiyat)} TL (hedefin {_tl(h)} TL).",
                            f"{AYAR['site_adresi']}#u={x['id']}")
                gonderilen[anahtar] = fiyat
                print("Hedef bildirimi:", x["ad"])
        elif h is not None:
            gonderilen.pop(f"hedef:{x['id']}", None)
        if durum == "gercek" and oran >= AYAR["bildirim_esigi"]:
            if gonderilen.get(x["id"]) == fiyat:
                continue
            ntfy_gonder(
                f"Gerçek indirim: {x['ad'][:80]}",
                f"{tur}: {_tl(fiyat)} TL — indirim öncesi 30 günün en düşüğü {_tl(ref)} TL idi "
                f"(%{oran * 100:.0f} daha ucuz).",
                f"{AYAR['site_adresi']}#u={x['id']}",
            )
            gonderilen[x["id"]] = fiyat
            print("Bildirim:", x["ad"])
        elif durum != "gercek":
            gonderilen.pop(x["id"], None)
    durum_yolu.write_text(json.dumps(gonderilen, ensure_ascii=False, indent=0), encoding="utf-8")


if __name__ == "__main__":
    main()
