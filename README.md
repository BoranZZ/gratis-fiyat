# Gratis Fiyat Takibi

Gratis'teki ~13.700 ürünün fiyatını her gün 09:17'de toplar, geçmişini saklar ve indirimlerin gerçek mi şişirilmiş mi olduğunu gösterir.

**Uygulama:** https://boranzz.github.io/gratis-fiyat/

## Nasıl karar veriliyor?
Bir ürünün şimdiki fiyatı hangi gün başladıysa, o günden **önceki 30 günün en düşük fiyatı** referans alınır.
- **Gerçek indirim:** şimdiki fiyat bu referansın en az %3 altında.
- **Şişirilmiş indirim:** site indirim diyor ama fiyat referansın altına inmemiş, ya da fiyat önce yükseltilip sonra eski seviyesine "indirilmiş".
- **Veri birikiyor:** henüz 10 günlük geçmiş yok.

Takip edilen fiyat "Gratis Kart ile" fiyatıdır; kartsız ve Gold & Platinum fiyatları da kaydedilir.

## Bildirimler
- **Uygulama içi:** yıldızladığın ürünler gerçek indirime girince sayfanın üstünde görünür (bu cihazda saklanır).
- **Telefon:** telefonuna **ntfy** uygulamasını kur, `gratis-boran-942b046e` kanalına abone ol. Bir ürünün sayfasında "📱 Telefon bildirimini aç" → GitHub'da **Commit changes**. Ürün %5 veya daha fazla gerçek indirime girince bildirim gelir.

## Dosyalar
- `topla.py` – toplayıcı · `analiz.py` – indirim kararı · `index.html` – uygulama
- `data/urunler/<id>.json` – her ürünün fiyat geçmişi (sadece değiştiği günler)
- `data/index.json` – uygulamanın okuduğu güncel özet
- `favoriler/<id>.txt` – telefon bildirimi açık ürünler
- `config.json` – kanal adı, eşikler, kategoriler

## Yayın notu
`index.html` her değiştiğinde içindeki `SURUM` ve `surum.txt` aynı yeni değere çekilir. Ana ekran uygulaması eski sürümdeyse kullanıcıya "Güncelle" düğmesi gösterilir; listeler cihazda kalır, silinmez.
