# İlk proje review'u — 2026-12-14

Kapsam: `main` (son commit `ac2518b`, Phase 3) + commit edilmemiş Phase 5 çalışması
(`modules/dax_generator.py`, `modules/powerbi_export.py`, `ui/powerbi.py`, testleri, `app.py`/`README.md` değişiklikleri).

Ortam: Python 3.14.7, duckdb 2.0.0, sqlglot 30.32, pandas 3.1.1, streamlit 1.66.1, anthropic 2.14, pyarrow 26.

## Genel durum

- Test suite: **110/110 geçiyor** (~13 sn). Testler ağ/anahtar olmadan çalışıyor (AI için sahte client).
- Mimari temiz: mantık `modules/` altında (Streamlit importu yok), `ui/` ince. DuckDB erişimi tek sınıfta.
- "Ham veri asla değişmez" ilkesi tutarlı uygulanmış: temizlik `clean` şemasına, karar logu `meta.transformations`'a
  yazılıyor ve her seferinde orijinalden yeniden oynatılıyor.
- SQL güvenliği iyi: 20 kaçış denemesi yapıldı (dosya okuma, `read_csv`, `glob`, `duckdb_settings()`,
  `meta.*`, `information_schema`, `SUMMARIZE`, çoklu statement, `getenv`) — hepsi engellendi.

## Doğrulanmış bulgular (yeniden üretildi)

| ID | Önem | Bulgu |
|---|---|---|
| BL-003 | Yüksek | CSV'deki boş satırlar Excel satır numarasını kaydırıyor. `id,score\n1,3\n\n2,99` → `99` için rapor "row 3" diyor, gerçek satır 4. Kural ihlali, temizlik kararları ve log yanlış satırı gösteriyor (değişen hücre doğru, gösterilen numara yanlış). |
| BL-004 | Yüksek | Power BI sayfasında bağımlı ölçüler tek başına seçilebiliyor: `NPS` seçilip `Promoters %`/`Detractors %` çıkarılınca, ya da `Rows MoM %` seçilip `Rows Prev Month`/`Date` çıkarılınca `.dax` dosyası Power BI'da hata veriyor. |
| BL-001 | Yüksek | Phase 5 (DAX + Power BI export) commit edilmemiş; README hâlâ "Phases 1-2 … AI not implemented" diyor ve Power BI özelliğinden bahsetmiyor. Phase 4 (data modeling) atlanmış. |

## Kod okumasıyla tespit edilen riskler (henüz yeniden üretilmedi)

| ID | Önem | Bulgu |
|---|---|---|
| BL-005 | Orta | `DatabaseManager.run_select` sonucun tamamını `.df()` ile belleğe alıp sonra 1000 satıra kesiyor; zaman aşımı yok. Büyük tablolarda `FROM t a, t b, t c` uygulamayı dondurabilir/OOM. |
| BL-006 | Orta | `requirements.txt` güncel değil: `anthropic` ve `pyarrow` yorum satırında ama kullanılıyor; `plotly` hiç kullanılmıyor; sürüm sabitleme/lock yok; Python sürümü belirtilmemiş. |
| BL-007 | Orta | README "Individual rows are never sent" diyor, ama ≤12 farklı değerli metin kolonlarının değerleri gönderiliyor ve checkbox varsayılan açık. Küçük tablolarda bu fiilen satır içeriği (ör. 10 kişilik isim kolonu). |
| BL-009 | Orta | Önbellek yok: Power BI sayfası her rerun'da CSV+Parquet+zip üretiyor; Data Explorer her rerun'da tüm tabloyu pandas'a çekip profil çıkarıyor. Büyük dosyada yavaş. |
| BL-010 | Orta | Power Query: ISO tarih ile *başlayan* metin kolonu (`2024-01-05 10:30`) `type date` olarak yazılıyor → Power BI'da dönüşüm hatası riski. |
| BL-008 | Düşük | AI hata mesajı her istisnada "credit balance and key" diyor (model bulunamadı, timeout vb. için yanıltıcı). |
| BL-011 | Düşük | Upload limiti: config 50 MB ama `.streamlit/config.toml` yok, Streamlit 200 MB'a kadar kabul edip belleğe alıyor; Excel iki kez okunuyor. |
| BL-012 | Düşük | Tekrarlı mantık: `data_cleaning.find_variant_groups` ≈ `data_profiling.find_text_variants`; cleaning, profiling'in private fonksiyonlarını (`_normalize`, `_text_columns`) import ediyor. |
| BL-014 | Düşük | `.bat` dosyaları `C:\dev\ai_bi_assistant` yolunu sabit kodluyor (`%~dp0` olmalı). |
| BL-016 | Düşük | `<tablo>_original` adında başka bir dataset varsa, temizlenmiş tablonun orijinal view'u sessizce oluşturulmuyor. |
| BL-017 | Düşük | `current_setting()` gibi metadata skaler fonksiyonları serbest. Bugün sızıntı yok; derinlemesine savunma için SQL çalıştırmayı `enable_external_access=false` + `lock_configuration=true` olan ayrı bir bağlantıya almak düşünülmeli. |
| BL-019 | Düşük | İzinli değerler virgülle ayrılıyor; virgül içeren değer tanımlanamıyor. |
| BL-020 | Düşük | Sayı aralığı kuralı olan *metin* kolonda "3" ile değiştirme "3.0" metni yazıyor. |

## Süreç / altyapı eksikleri

- BL-013: CI yok, linter/formatter (ruff) yok, pre-commit yok.
- BL-015: UI için hiç test yok (Streamlit `AppTest` ile smoke test yazılabilir).
- Commit edilmemiş iş birikmiş; multi-agent çalışmada bu çakışma riski demek (bkz. `docs/WORKFLOW.md`).

## Güçlü yanlar (korunmalı)

- İki katmanlı SQL doğrulama (SQLGlot + DuckDB `extract_statements`).
- AI SQL'i asla otomatik çalışmıyor, gönderilen prompt kullanıcıya gösteriliyor.
- Türkçe veri farkındalığı (cp1254, `İ/ı`, `;` ayırıcı, aksan/büyük-küçük harf gruplama).
- Kalıcı silme için "yazarak onayla", çöp kutusu ile geri alınabilir silme.
