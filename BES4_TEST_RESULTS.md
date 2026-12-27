# BES 4.0 — ilk doğrulama raporu

Çalıştırma: `python bes4.py --days 27 --end 2026-12-27`.
Veriler: Bitget halka açık API'si, 30 Kasım–26 Aralık 2026 UTC (27 tam gün),
öncesinde 70 gün market 1h ısınma. 7 altcoinde 648 saat, toplam 4.536
test mumu; ayrıca gerçek mark, index, funding ve 30 günlük OI serisi.
Güncel lot ve birinci risk kademesi kullanılmıştır.
**27 kod testi başarılı. GitHub Actions süresi harcanmadan yerel çalıştı.**

| Sanal başlangıç | Maliyet | İşlem | Net K/Z | Son bakiye |
|---:|---|---:|---:|---:|
| 20 USDT | Normal | 0 | 0 | 20 |
| 20 USDT | 2x | 0 | 0 | 20 |
| 1000 USDT | Normal | 0 | 0 | 1000 |
| 1000 USDT | 2x | 0 | 0 | 1000 |

Normal ve stres son %30'luk ayrı pencerede de sıfır işlem.
24 aday sinyal oluştu. 11'i geçmiş gün sayısı yetersizliği, 10'u
negatif/düşük maliyet sonrası beklenti, 2'si stop mesafesi filtresiyle
reddedildi. Sonuç, başlangıç sermayesi büyütülerek düzelmedi.
Long yönü için 60 günlük geriye bakan pencere içindeki gözlenen koşullu
gün sayısı 0–2; gereken en az 10. Short yönü için 43–53 gün
ve geçmiş 24 saatlik ortalama yönlü hareket yaklaşık -%1,50 ile -%0,49
arasındaydı (gelecek tahmini veya garanti değildir).

Sonuç: stratejinin filtreleri çalıştı, ancak kazanç avantajı kanıtlanmadı.
İşlem yokken PF veya kazanma oranı hesaplanmaz. Dönem önceki araştırma
fiyatlarıyla çakışır ve bağımsız uzun dönem doğrulaması değildir.
Gerçek emir verilmedi veya borsaya stop gönderilmedi.
