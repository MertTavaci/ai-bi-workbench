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
| 6 | Sağlamlaştırma, dokümantasyon, demo veri seti, video | Kısmen: sağlamlaştırma Done (PR #3); demo veri seti ve video bekliyor (IDEA-08) |

## Aktif backlog

| ID | P | Durum | Kaynak | Başlık | Not |
|---|---|---|---|---|---|
| BL-022 | P2 | Idea | A | Büyük tablolarda Data Explorer performansı | Profil her rerun'da yeniden hesaplanıyor; Power BI paketi sayfa ilk açıldığında üretiliyor (indirmede değil). Kesilen SQL sonucunun akışı sonraki sorguya kadar açık kalıyor (gözlenen sorun yok). |
| BL-023 | P3 | Idea | A | Excel'de aradaki boş satır tam sayı kolonu ondalığa çeviriyor | Eskiden beri var; CSV artık yazılı metne bakıp Int64 kullanıyor, Excel aynı yaklaşımı alabilir. |
| BL-024 | P3 | Idea | A | Evet/hayır kolonunda boşları değerle doldurma | Şimdilik anlaşılır bir mesajla engelleniyor (çökme yok); true/false girişi desteklenebilir. |
| BL-018 | P2 | Idea | R | Phase 4 kararı | Data modeling yapılacak mı? Kapsam: anahtar adayları, ilişki tespiti, star schema. Q-01. |

## Fikir havuzu (Idea)

| ID | Kaynak | Fikir |
|---|---|---|
| IDEA-01 | R | Metin olarak saklanan tarihleri tespit et ve onaylı dönüştür (README "Known limitations"). |
| IDEA-02 | R | Kolonlar arası kurallar (ör. bitiş ≥ başlangıç). |
| IDEA-03 | R | Gerçek yazım hataları (Istnbul) ve eş anlamlılar için AI önerisi — yine kullanıcı onaylı. |
| IDEA-04 | R | Anahtar kolona göre yakın-tekrar (near-duplicate) tespiti. |
| IDEA-05 | R | SQL sonuçlarından hızlı grafik (önce `st.bar_chart` vb. yerleşik grafikler; plotly D-12 ile kaldırıldı, geri eklemek R16 gerektirir). |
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
| BL-013 | 2026-12-14 | GitHub Actions: ruff + pytest her PR'da; ruff E/F/W/I (satır uzunluğu hariç). (PR #3) |
| BL-006 | 2026-12-14 | requirements.txt tam sürümle sabit (D-12), plotly kaldırıldı. CI Linux'ta kurulumu doğruladı. (PR #3) |
| BL-014 | 2026-12-14 | `.bat` dosyaları `%~dp0`. (PR #3) |
| BL-003 | 2026-12-14 | CSV'de aradaki boş satırlar yerinde tutulur + uyarı; tipler korunur (Int64). Review 3 gerilemeyi yakaladı, düzeltildi. (PR #3) |
| BL-011 | 2026-12-14 | `.streamlit/config.toml` 50 MB (testle config'e bağlı); Excel tek açılış. (PR #3) |
| BL-005 | 2026-12-14 | Sonuç 2.048 satırlık parçalarla okunur, 1.000 satır dolunca durur (tüm sonuç belleğe alınmaz), 30 sn zaman aşımı. Tarayıcıda doğrulandı. (PR #3) |
| BL-017 | 2026-12-14 | DuckDB'de dış dosya erişimi kapalı ve kilitli (3. savunma hattı). (PR #3) |
| BL-007 | 2026-12-14 | Kategori değerleri varsayılan kapalı (D-13), README dürüst; limit config'te. (PR #3) |
| BL-008 | 2026-12-14 | AI hata türleri anlamlı mesajlara eşlenir; hata metni asla gösterilmez. (PR #3) |
| BL-010 | 2026-12-14 | Saatli ISO metin `type datetime`; tek bozuk değer tarihi bozmaz. (PR #3) |
| BL-009 | 2026-12-14 | Power BI paketi tam hash'li önbellekte; profil çalıştırma başına bir kez. Kalanı BL-022. (PR #3) |
| BL-015 | 2026-12-14 | AppTest smoke testleri: 4 sayfa × boş/dolu, SQL çalıştırma, önbellek. (PR #3) |
| BL-012 | 2026-12-14 | Varyant gruplama tek fonksiyonda (`data_profiling.variant_groups`). (PR #3) |
| BL-016 | 2026-12-14 | `_original` soneki rezerve. (PR #3) |
| BL-019 | 2026-12-14 | Tırnaklı değer virgül içerebilir; hatalı tırnak açık hata verir. (PR #3) |
| BL-020 | 2026-12-14 | Değiştirme değeri `3`, `3.0` değil. (PR #3) |
