# Kararlar (ADR günlüğü)

Her kayıt kısa: bağlam, karar, sonuç. Bir kararı değiştirmek için eskisini silme; yeni kayıt aç ve eskisine
"Yerini aldı: D-xx" yaz. Bu dosyayı yalnızca orkestra şefi günceller.

| ID | Tarih | Karar | Gerekçe |
|---|---|---|---|
| D-01 | 2026-11 | Veritabanı DuckDB, tek dosya, tek `DatabaseManager` | Yerel, kurulumsuz, analitik SQL; erişimi tek yerde tutmak güvenlik ve test kolaylığı sağlar. |
| D-02 | 2026-11 | Ham veri değişmez; temizlik ayrı şema + yeniden oynatılabilir log | Her değişiklik görünür, geri alınabilir ve denetlenebilir olsun. |
| D-03 | 2026-11 | Geçerlilik kuralları kodda değil, tablo başına veritabanında | Her şirket kendi kolonları için "geçerli"yi tanımlar. |
| D-04 | 2026-11 | SQL yalnızca okuma; SQLGlot + DuckDB çift kontrol | Kullanıcı ve AI SQL'i aynı kapıdan geçer; `SELECT` bile dosya okuyabilir (tablo fonksiyonları). |
| D-05 | 2026-11 | AI yalnızca şema yapısını görür, SQL'i otomatik çalıştırmaz | Gizlilik ve "insan onayı" ilkesi; uygulama anahtarsız da tam çalışır. |
| D-06 | 2026-11 | AI testleri sahte client ile | Suite ağsız, anahtarsız, maliyetsiz çalışsın. |
| D-07 | 2026-12 | Power BI çıktısı .pbix/.pbip değil, zip paketi (CSV/Parquet + M + DAX + sözlük) | .pbix üretimi güvenilir değil; manuel import adımları README'de. DAX Power BI'da doğrulanmadı olarak işaretli. |
| D-08 | 2026-12-14 | Multi-agent çalışma: orkestra şefi + implementer/reviewer ajanlar, `docs/` süreç dokümanları | Bkz. `WORKFLOW.md`. |
| D-09 | 2026-12-14 | Kod/UI/README İngilizce, süreç dokümanları Türkçe | Portfolyo uluslararası; ekip içi iletişim Türkçe. |
| D-10 | 2026-12-14 | Kod yazan ajanlar `karpathy-guidelines` skill'ini kullanır (MIT, `.claude/skills/`) | Aşırı karmaşıklığı ve kapsam dışı değişikliği önlemek; `RULES.md` önceliklidir. |
| D-11 | 2026-12-14 | Her görev sonunda `mentor` ajanı junior analist seviyesinde öğrenme notu yazar (`docs/learning/`) | Kullanıcı yapılan her işi anlayarak ilerlesin; notlar portfolyo/mülakat hazırlığına da kaynak. |
| D-12 | 2026-12-14 | Bağımlılıklar `requirements.txt`'de tam sürümle (`==`) sabit; Python ≥3.12, CI 3.14; `plotly` kaldırıldı | Q-03'ün cevabı. Tek dosya, lock aracı yok (en basit çözüm); kullanılmayan bağımlılık tutulmaz. |
| D-13 | 2026-12-14 | AI'a kategori değerleri gönderme kutusu varsayılan **kapalı** | Q-02'nin cevabı. R11: dışarı giden veri için açık izin; küçük tablolarda bu değerler gerçek kişisel veri olabilir. |
| D-14 | 2026-12-21 | Faz 4 (data modeling) yapılıyor; sıfırdan, dört küçük adımda: anahtar adayları (BL-033), ilişki tespiti + demo veri (BL-034), ilişki onayı ve `meta` altında saklama (BL-035), star schema önerisi + Power BI paketine ilişki dokümantasyonu (BL-036) | Q-01'in cevabı. Kullanıcı küçük işler bittikten sonra başlatmayı seçti; portfolyoda modelleme junior analist mülakatlarının temel konusu. |
| D-15 | 2026-12-28 | `scipy` eklendi; ayrı bir Statistics sayfası var | Kullanıcı istedi ve kurulumu onayladı. p değeri ve güven aralığı için t, F, ki-kare dağılımları gerekir; elle yazmak hataya açık, scipy standarttır. `statsmodels` eklenmedi (şimdilik gerek yok). Grafikler Streamlit'in içindeki Vega-Lite ile, yeni grafik kütüphanesi yok. Ortalama için varsayılan Welch testi; puanlarda (1-5 gibi) sıra testi öne çıkar; test, normallik ön testine göre seçilmez. İkili karşılaştırma Holm: scipy'nin Games-Howell'i çift başına ~0,6 sn sürüyor. |

## Açık sorular (karar bekliyor)
