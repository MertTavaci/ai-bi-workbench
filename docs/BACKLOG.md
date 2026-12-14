# Backlog

Tek sahibi orkestra şefi (bkz. `WORKFLOW.md`). Ajanlar bu dosyayı değiştirmez; önerilerini raporlarına yazar.

**Durumlar:** `Idea` (tartışılmadı) → `Ready` (öncelikli, brief yazılabilir) → `In progress (<ajan>)` → `Review` → `Done`
**Öncelik:** P0 hemen · P1 sıradaki sprint · P2 sonra · P3 belki
**Kaynak:** `R` = review (`docs/reviews/2026-12-14-initial-review.md`), `U` = kullanıcı, `A` = ajan önerisi

## Roadmap (fazlar)

| Faz | Kapsam | Durum |
|---|---|---|
| 1 | Yükleme, profilleme, geçerlilik kuralları, onaylı temizlik | Done |
| 2 | SQL Workbench (salt-okunur doğrulama) | Done |
| 3 | Claude ile text-to-SQL, doğrulama ve onay | Done |
| 4 | Data modeling: anahtar/ilişki tespiti, star schema önerisi | Atlandı — karar bekliyor (BL-018) |
| 5 | DAX üretici, Power BI export paketi | Done (PR #1, 2026-12-14) |
| 6 | Sağlamlaştırma, dokümantasyon, demo veri seti, video | Bekliyor |

## Aktif backlog

| ID | P | Durum | Kaynak | Başlık | Not |
|---|---|---|---|---|---|
| BL-003 | P1 | Ready | R | CSV boş satırları Excel satır numarasını kaydırıyor | Doğrulandı. Kaynak satır numarasını ingestion'da sakla; Excel için de boş satır davranışını test et. |
| BL-005 | P1 | Ready | R | `run_select` tüm sonucu belleğe alıyor, timeout yok | `fetchmany(max+1)` / LIMIT sarmalama + `interrupt` ile zaman aşımı (config'te). |
| BL-006 | P1 | Ready | R | Bağımlılıkları düzelt ve sabitle | `anthropic`, `pyarrow` aktif; `plotly` kaldır ya da kullan; Python sürümü; lock. Q-03. |
| BL-007 | P1 | Ready | R | AI gizlilik metni ve varsayılanı | README "rows never sent" iddiası küçük tablolarda yanıltıcı; kategori değerleri varsayılanı. Q-02. |
| BL-013 | P1 | Ready | R | CI + ruff | GitHub Actions: pytest + ruff. Multi-agent öncesi kalite kapısı. |
| BL-009 | P2 | Ready | R | Önbellek / performans | Power BI paketi sadece indirmede üretilsin; profil sonuçları `st.cache_data`. |
| BL-010 | P2 | Ready | R | Power Query: saatli ISO metin `type date` alıyor | Tam tarih/datetime ayrımı yap; test ekle. |
| BL-015 | P2 | Ready | R | UI smoke testleri (`streamlit.testing.AppTest`) | Her sayfa boş DB ve örnek veriyle hatasız render olsun. |
| BL-018 | P2 | Idea | R | Phase 4 kararı | Data modeling yapılacak mı? Kapsam: anahtar adayları, ilişki tespiti, star schema. Q-01. |
| BL-008 | P3 | Ready | R | AI hata mesajlarını ayrıştır | Auth / rate limit / model yok / ağ için ayrı mesaj; anahtar asla gösterilmez. |
| BL-011 | P3 | Ready | R | Upload limiti | `.streamlit/config.toml` `maxUploadSize=50`; Excel'i iki kez okumayı azalt. |
| BL-012 | P3 | Ready | R | Metin varyant mantığını tekilleştir | `find_variant_groups` ≈ `find_text_variants`; private import'ları public yap. |
| BL-014 | P3 | Ready | R | `.bat` dosyalarında sabit yol | `%~dp0` kullan. |
| BL-016 | P3 | Idea | R | `_original` view adı çakışması | Sessizce atlanıyor; uyar ya da farklı sonek. |
| BL-017 | P3 | Idea | R | SQL için ayrı, kilitli DuckDB bağlantısı | `enable_external_access=false`, `lock_configuration=true`; derinlemesine savunma. |
| BL-019 | P3 | Idea | R | Virgül içeren izinli değerler | Editörde ayırıcı/kaçış. |
| BL-020 | P3 | Idea | R | Metin kolonda sayısal değiştirme "3.0" yazıyor | Tam sayıyı tam sayı olarak yaz. |

## Fikir havuzu (Idea)

| ID | Kaynak | Fikir |
|---|---|---|
| IDEA-01 | R | Metin olarak saklanan tarihleri tespit et ve onaylı dönüştür (README "Known limitations"). |
| IDEA-02 | R | Kolonlar arası kurallar (ör. bitiş ≥ başlangıç). |
| IDEA-03 | R | Gerçek yazım hataları (Istnbul) ve eş anlamlılar için AI önerisi — yine kullanıcı onaylı. |
| IDEA-04 | R | Anahtar kolona göre yakın-tekrar (near-duplicate) tespiti. |
| IDEA-05 | R | SQL sonuçlarından hızlı grafik (plotly zaten bağımlılıkta). |
| IDEA-06 | R | AI: sorgu sonucunu sade dille açıklama (sonucu uydurmadan, yalnızca dönen tabloyu özetleyerek). |
| IDEA-07 | R | `.pbip`/TMDL üretimi — ancak Power BI'da doğrulama yolu bulunursa. |
| IDEA-08 | R | Demo veri seti + kısa video (Faz 6). |

## Tamamlananlar

| ID | Tarih | Not |
|---|---|---|
| — | 2026-12-14 | İlk review yapıldı; `CLAUDE.md` ve `docs/` süreç dokümanları kuruldu. |
| — | 2026-12-14 | `karpathy-guidelines` skill'i ve `mentor` ajanı eklendi. |
| BL-001 | 2026-12-14 | Phase 5 gözden geçirildi, `da602ae` ile commit edildi. AppTest ile UI render doğrulandı; DAX Power BI'da denenmedi. |
| BL-004 | 2026-12-14 | `with_dependencies()`: seçilen ölçünün bağımlılıkları otomatik eklenir, UI bildirir. 2 yeni test. |
| BL-002 | 2026-12-14 | README: durum, Power BI bölümü, yapı, sınırlamalar, roadmap güncel. AI gizlilik cümlesi BL-007'ye bırakıldı. |
| BL-021 | 2026-12-14 | Kilitli veritabanında çökme yerine `DatabaseLocked` + anlaşılır mesaj. Alt süreçle kilidi yeniden üreten test; tarayıcıda doğrulandı. |
