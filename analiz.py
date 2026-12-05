"""Bir ürünün fiyat geçmişine bakıp indirimin gerçek mi şişirilmiş mi olduğuna karar verir.

Geçmiş, sadece fiyatın değiştiği günleri tutar:
    [["2026-12-05", normal, kart, gold, site_indirim_orani], ...]
- normal: Gratis Kart'sız fiyat
- kart:   "Gratis Kart ile" fiyat (asıl takip edilen fiyat)
- gold:   Gold & Platinum özel fiyat
- site_indirim_orani: sitenin kendi yazdığı indirim yüzdesi

Yönetmelikteki mantık: indirimden önceki fiyat, indirimin BAŞLADIĞI günden önceki
son 10 gündeki en düşük fiyattır. Bu yüzden referans, şimdiki fiyatın başladığı
günden önceki pencereden alınır; indirim uzun sürse de karar değişmez.
"""
from datetime import date, timedelta

NORMAL, KART, GOLD, ORAN = 1, 2, 3, 4


def _tl(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _gun(s):
    return date.fromisoformat(s)


def gunluk_seri(gecmis, bugun):
    """Değişiklik kayıtlarını, ilk günden bugüne her gün için bir kayda açar."""
    if not gecmis:
        return []
    seri = []
    i = 0
    g = _gun(gecmis[0][0])
    while g <= bugun:
        while i + 1 < len(gecmis) and _gun(gecmis[i + 1][0]) <= g:
            i += 1
        seri.append((g, gecmis[i]))
        g += timedelta(days=1)
    return seri


def analiz_et(gecmis, bugun, esik=0.03, sutun=KART):
    seri = gunluk_seri(gecmis, bugun)
    if not seri:
        return {"durum": "yok"}
    bugunku = seri[-1][1]
    fiyat = bugunku[sutun]
    site_orani = bugunku[ORAN] or 0

    # Şimdiki fiyatın başladığı gün
    k = len(seri) - 1
    while k > 0 and seri[k - 1][1][sutun] == fiyat:
        k -= 1
    baslangic = seri[k][0]
    once = [(g, s[sutun]) for g, s in seri if g < baslangic]
    once10 = [f for g, f in once if g >= baslangic - timedelta(days=10)]
    once30 = [f for g, f in once if g >= baslangic - timedelta(days=30)]
    veri_gun = (baslangic - seri[0][0]).days  # fiyattan önce kaç günlük veri var

    sonuc = {
        "fiyat": fiyat,
        "site_orani": site_orani,
        "baslangic": baslangic.isoformat(),
        "veri_gun": (bugun - seri[0][0]).days,
        "min10": min(once10) if once10 else None,
        "min30": min(once30) if once30 else None,
        "max30": max(once30) if once30 else None,
        "gercek_oran": 0.0,
    }

    if not once10:
        gun = sonuc["veri_gun"]
        if gun >= 10:
            sonuc["min10"] = sonuc["min30"] = fiyat
            if site_orani >= 5:
                sonuc["durum"] = "sisirilmis"
                sonuc["aciklama"] = (f"Şişirilmiş indirim: site %{site_orani:.0f} indirim diyor ama fiyat "
                                     f"{gun} gündür aynı ({_tl(fiyat)} TL).")
            else:
                sonuc["durum"] = "normal"
                sonuc["aciklama"] = f"İndirim yok: fiyat {gun} gündür {_tl(fiyat)} TL."
            return sonuc
        sonuc["durum"] = "yeni"
        sonuc["aciklama"] = f"Veri birikiyor ({gun} gün). Karşılaştırma için en az 10 günlük geçmiş gerekiyor."
        if site_orani >= 5:
            sonuc["aciklama"] += f" Site %{site_orani:.0f} indirim diyor, henüz doğrulanamıyor."
        return sonuc

    min10, min30, max30 = sonuc["min10"], sonuc["min30"], sonuc["max30"]
    gercek_oran = (min30 - fiyat) / min30 if min30 else 0.0
    sonuc["gercek_oran"] = round(gercek_oran, 4)
    tarih = baslangic.strftime("%d.%m")
    kismi = " (öncesinde 10 günden az veri var)" if veri_gun < 10 else ""

    if fiyat <= min10 * (1 - esik) and fiyat <= min30 * (1 - esik):
        sonuc["durum"] = "gercek"
        sonuc["aciklama"] = (
            f"Gerçek indirim: {tarih} öncesindeki 30 günün en düşük fiyatı {_tl(min30)} TL idi, "
            f"şimdi {_tl(fiyat)} TL (%{gercek_oran * 100:.0f} daha ucuz){kismi}."
        )
    elif fiyat < max30 * 0.95 and fiyat > min30 * (1 - esik) and (site_orani >= 5 or max30 >= min30 * 1.15):
        sonuc["durum"] = "sisirilmis"
        sonuc["aciklama"] = (
            f"Önce zam, sonra indirim: {tarih} öncesindeki 30 günde fiyat {_tl(min30)} TL'den {_tl(max30)} TL'ye "
            f"çıkmış, şimdi {_tl(fiyat)} TL; eski en düşük fiyatın altına inmedi{kismi}."
        )
    elif site_orani >= 5:
        sonuc["durum"] = "sisirilmis"
        sonuc["aciklama"] = (
            f"Şişirilmiş indirim: site %{site_orani:.0f} indirim diyor ama fiyat ({_tl(fiyat)} TL) "
            f"{tarih} öncesindeki 10 günün en düşüğünden ({_tl(min10)} TL) ucuz değil{kismi}."
        )
    else:
        sonuc["durum"] = "normal"
        sonuc["aciklama"] = (f"İndirim yok: {tarih} öncesindeki 10 günün en düşüğü {_tl(min10)} TL, "
                             f"şimdi {_tl(fiyat)} TL{kismi}.")
    return sonuc


def en_dusuk(gecmis, bugun, gun=60, sutun=KART):
    """Son `gun` gün içindeki (bugün dahil) en düşük fiyat ve en son görüldüğü tarih."""
    pencere = [(g, s[sutun]) for g, s in gunluk_seri(gecmis, bugun)
               if g > bugun - timedelta(days=gun) and s[sutun] and s[sutun] > 0]
    if not pencere:
        return None, None
    en = min(f for _, f in pencere)
    tarih = max(g for g, f in pencere if f == en)
    return en, tarih.isoformat()


def donem_ozeti(gecmis, bugun, gun=60):
    """Arama kartlarında gösterilen 'son 60 günün en düşüğü' bilgileri."""
    kart, kart_tarih = en_dusuk(gecmis, bugun, gun, KART)
    gold, gold_tarih = en_dusuk(gecmis, bugun, gun, GOLD)
    pencere = [s[KART] for g, s in gunluk_seri(gecmis, bugun) if g > bugun - timedelta(days=gun)]
    gpencere = [s[GOLD] for g, s in gunluk_seri(gecmis, bugun) if g > bugun - timedelta(days=gun) and s[GOLD]]
    return {"min60": kart, "min60_tarih": kart_tarih, "max60": max(pencere) if pencere else None,
            "gold_min60": gold, "gold_min60_tarih": gold_tarih, "gold_max60": max(gpencere) if gpencere else None}


def gold_analizi(gecmis, bugun, esik=0.03):
    """Gold & Platinum fiyatına göre aynı karar; özet alanları 'g_' önekiyle."""
    a = analiz_et(gecmis, bugun, esik, GOLD)
    return {"g_durum": a.get("durum"), "g_aciklama": a.get("aciklama", ""), "g_gercek_oran": a.get("gercek_oran", 0),
            "g_min10": a.get("min10"), "g_min30": a.get("min30")}
