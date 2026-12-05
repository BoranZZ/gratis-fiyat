"""Fiyat toplamadan, kayıtlı geçmişten data/index.json'daki özet alanları yeniden hesaplar.

Uygulamaya yeni bir özet alanı eklendiğinde mevcut veriyi hemen güncellemek için kullanılır.
"""
import json
from datetime import date
from pathlib import Path

from analiz import analiz_et, donem_ozeti, gold_analizi

KOK = Path(__file__).resolve().parent
AYAR = json.loads((KOK / "config.json").read_text(encoding="utf-8"))
yol = KOK / "data" / "index.json"
veri = json.loads(yol.read_text(encoding="utf-8"))
gun = date.fromisoformat(veri["meta"]["tarih"])
for x in veri["urunler"]:
    dosya = KOK / "data" / "urunler" / f"{x['id']}.json"
    if not dosya.exists():
        continue
    h = json.loads(dosya.read_text(encoding="utf-8"))["h"]
    x.update(donem_ozeti(h, gun))
    x.update(gold_analizi(h, gun, AYAR["gercek_indirim_esigi"]))
    if x.get("durum") != "satista_degil":
        a = analiz_et(h, gun, AYAR["gercek_indirim_esigi"])
        x.update({"durum": a["durum"], "aciklama": a.get("aciklama", ""), "gercek_oran": a.get("gercek_oran", 0),
                  "min10": a.get("min10"), "min30": a.get("min30"), "veri_gun": a.get("veri_gun", 0)})
yol.write_text(json.dumps(veri, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"{len(veri['urunler'])} ürünün özeti yenilendi ({gun}).")
