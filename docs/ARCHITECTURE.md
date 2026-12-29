# Mimari

## Katmanlar

```
app.py                 Streamlit giriş noktası, sayfa yönlendirme, tek paylaşılan DatabaseManager (@st.cache_resource)
ui/                    İnce sayfalar: overview, data_explorer, statistics, data_model, sql_workbench, powerbi, help_page; görünüm: style
modules/               Mantık (Streamlit yok, unit-test'li)
  data_ingestion       bytes -> DataFrame; kodlama/ayırıcı tespiti, kolon adları, sessiz dönüşüm uyarıları
  data_profiling       özet, kolon profili, metin varyantları
  interpretation       istatistik sonucunu sabit kurallarla günlük dile çevirir ("What does this mean?"); AI yok
  statistics           betimsel istatistik (IQR aykırı değer dahil), grup karşılaştırma, korelasyon, ki-kare (scipy);
                       test kolon türünden seçilir, hesaplanamayan p değeri uydurulmaz
  text_dates           metin olarak saklanan tarihleri bulur ve okur; gün/ay sırası belirsizse tahmin etmez
  data_cleaning        kararları (operations) orijinal tabloya yeniden oynatır -> (cleaned, log)
  validation           geçerlilik kuralları (aralık / izinli değerler) ve kural editörü yardımcıları
  database_manager     TÜM DuckDB erişimi (R5)
  sql_validator        SQLGlot ile tek, salt-okunur SELECT kontrolü; bilinen tablolar
  sql_engine           view yenile -> doğrula -> çalıştır -> logla
  ai_assistant         şema özeti + Claude ile text-to-SQL (opsiyonel; anahtar yoksa devre dışı)
  data_modeling        anahtar adayları ve tablolar arası ilişkiler (ad + değer kapsama, Power BI gibi
                       büyük/küçük harfe duyarsız); orphan sayısı; onaylı ilişkilerden
                       fact/dimension rolleri
  demo_data            customers / products / sales demo modeli, kasıtlı sorunlarla (sabit seed)
  dax_generator        veri şeklinden DAX ölçüleri (ID, ölçek, evet/hayır, tarih)
  powerbi_export       zip paketi: CSV, Parquet, Power Query (M), DAX, veri sözlüğü, temizlik logu,
                       onaylı ilişkiler varsa model.md (fact/dimension + Power BI ilişki ayarları)
config.py              tüm ayarlar (R7)
tests/                 pytest; modül başına bir dosya
```

Bağımlılık yönü: `ui -> modules -> config`. `modules` asla `ui`'ı import etmez.

## Veri katmanları (DuckDB: `data/workbench.duckdb`)

| Şema | İçerik | Kural |
|---|---|---|
| `raw` | Yüklenen orijinal tablolar | Asla değişmez (R1) |
| `clean` | Temizlenmiş kopyalar | Her seferinde `raw` + log'dan yeniden üretilir |
| `meta` | `datasets`, `bin`, `transformations`, `validity_rules`, `query_history`, `saved_queries`, `relationships` | Uygulama durumu |
| `main` | SQL dostu view'lar (`memnuniyet_1_5` gibi kolon adları) | SQL Workbench ve AI yalnızca bunları görür |

`main.<tablo>` temizlenmiş kopya varsa onu, yoksa orijinali okur; `main.<tablo>_original` her zaman orijinali.

## Temizlik modeli
Kararlar (`replace_text`, `rule_blank`, `rule_replace`, `missing_fill`, `rule_drop`, `missing_drop`, `dup_drop`)
`meta.transformations`'a yazılır. Her "Apply" o sekmenin kararlarını değiştirir, diğerlerini korur ve
`apply_operations` ile `raw` tablodan sıfırdan yeniden üretir. Sıra: metin değişimleri → hücre değişimleri → satır silme.
Satır numaraları Excel numarasıdır (başlık = 1. satır).

## SQL güvenliği (üç katman)
1. `sql_validator.validate_sql`: tek statement, Query tipi, içinde yazma/admin düğümü yok, tablo fonksiyonu/dosya yolu yok,
   şema öneki yok, yalnızca bilinen view'lar + CTE adları.
2. `DatabaseManager.run_select`: DuckDB `extract_statements` ile tek SELECT kontrolü.
3. Bağlantı açılırken `SET enable_external_access=false` + `SET lock_configuration=true`: ilk iki katman bir şeyi
   kaçırsa bile DuckDB dosya okuyamaz ve bu ayar SQL ile geri açılamaz. Veri yükleme `register()` ile olduğundan etkilenmez.

## SQL çalıştırma (`run_select`)
- Sonuç 2.048 satırlık parçalarla (`fetch_df_chunk`) okunur; `max_rows` (1.000) aşılınca okuma durur ve
  `truncated=True` döner. Tüm sonuç belleğe alınmaz.
- Zaman aşımı: `threading.Timer(config.SQL_TIMEOUT_SECONDS, con.interrupt)` (30 sn). Durursa kullanıcıya anlaşılır mesaj;
  zamanlayıcı kilit bırakılmadan önce `cancel()` + `join()` edilir.

## AI akışı
`schema_overview` (yapı + opsiyonel küçük kategori değerleri) → `ask_for_sql` → SQL editöre konur →
aynı validator ile kontrol edilir → kullanıcı Run'a basarsa çalışır. Prompt UI'da gösterilir.
Model: `ANTHROPIC_MODEL` env, varsayılan `claude-haiku-5-5`.

## Bilinen teknik borç
Bkz. `docs/BACKLOG.md` ve `docs/reviews/`.
