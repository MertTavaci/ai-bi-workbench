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
| 4 | Data modeling: anahtar/ilişki tespiti, star schema önerisi | Done (D-14: BL-033…036, 2026-12-21) |
| 5 | DAX üretici, Power BI export paketi | Done (PR #1, 2026-12-14) |
| 6 | Sağlamlaştırma, dokümantasyon, demo veri seti, video | Kısmen: sağlamlaştırma Done (PR #3); demo veri seti Done (BL-034), video bekliyor (IDEA-08) |

## Aktif backlog

| ID | P | Durum | Kaynak | Başlık | Not |
|---|---|---|---|---|---|
| BL-027 | P2 | Idea | U | Gerçek API ile AI doğrulaması | Gerçek anahtarla bir soru, prompt gösterimi ve en az bir hata mesajı (ör. geçersiz anahtar). API, Claude Pro'dan ayrı faturalanır. |
| BL-028 | P3 | Idea | U | Repo public kontrolü | Örnek Excel dosyası repodan çıkarıldı; testler uydurma anket verisi kullanıyor. API anahtarı/token bulunmadı. Commit e-postasını GitHub noreply adresine geçirmeyi değerlendir. README ekran görüntüleri eklendi (2026-12-28). GitHub About ve topics eklendi (2026-12-28). |

## Fikir havuzu (Idea)

| ID | Kaynak | Fikir |
|---|---|---|
| IDEA-02 | R | Kolonlar arası kurallar (ör. bitiş ≥ başlangıç). |
| IDEA-04 | R | Anahtar kolona göre yakın-tekrar (near-duplicate) tespiti. |
| IDEA-05 | R | SQL sonuçlarından hızlı grafik (önce `st.bar_chart` vb. yerleşik grafikler; plotly D-12 ile kaldırıldı, geri eklemek R16 gerektirir). |
| IDEA-06 | R | AI: sorgu sonucunu sade dille açıklama (sonucu uydurmadan, yalnızca dönen tabloyu özetleyerek). |
| IDEA-07 | R | `.pbip`/TMDL üretimi — ancak Power BI'da doğrulama yolu bulunursa. |
| IDEA-08 | R | Demo veri seti + kısa video (Faz 6). Sohbetteki tasarım: customers / products / sales; kasıtlı sorunlar: yazım varyantları, tekrar satırlar, boş revenue, quantity 0 / -2 / 99, orphan `C999` ve `P099`. Faz 4 yapılırsa onunla birlikte. |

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
| BL-025 | 2026-12-15 | DAX satış ölçüleri: Total <kolon>, Total Orders, Average Order Value, gelir MoM; kolonlar adından seçilir, varsayımlar ölçüde yazılı. 2 review turu. Power BI'da denenmedi (BL-026). (PR #6) |
| BL-029 | 2026-12-15 | CSV'de ondalık virgül (`12,5`, `1.234,50`) sayı okunur; tüm değerler sayıysa ve not ile. Excel'de metin saklanan sayılar kapsam dışı. |
| IDEA-03 | 2026-12-16 | Yazım hatası önerisi: benzerlik (difflib, config'te eşik) + insan onayı; allowed values kuralı varsa yön onu izler. AI kullanılmadı, veri dışarı gitmez. Eş anlamlılar (Online/Internet) kapsam dışı. |
| BL-030 | 2026-12-16 | Binlik nokta (`2.500`): dosyada ondalık virgül kanıtı varsa binlik okunur (Int64) + not; yoksa değer korunur, uyarı verilir. |
| BL-023 | 2026-12-16 | Excel'de boş hücre: tam sayı hücreleri Int64, TRUE/FALSE hücreleri boolean kalır (önceden 1.0 ve 1.0/0.0). Karar ham okumadaki hücre tipine göre. |
| BL-024 | 2026-12-16 | TRUE/FALSE kolonunda boşluk doldurma: TRUE/FALSE, Evet/Hayır, Yes/No, 1/0 kabul edilir; kolon boolean kalır. |
| BL-032 | 2026-12-16 | TRUE/FALSE kolonunda allowed values: liste (Evet/Hayır, True/False, 1/0) TRUE/FALSE'a çevrilip karşılaştırılır; değiştirme/doldurma değeri de kurala uymalı. |
| BL-031 | 2026-12-16 | 19 basamaktan uzun tam sayı: yüklemede kolon metin olarak kalır ve uyarı çıkar (eskiden DuckDB'den yuvarlanmış ondalık dönüyordu); Power BI paketi bu durumda da üretilir. |
| BL-022 | 2026-12-20 | Büyük tablo: ölçüldü, hesaplar 200 bin satırda <1 sn; yük tarayıcıya giden tablolardaydı. 500'den fazla kural ihlali kolon başına, 500'den fazla tekrar grubu tek seçimle karara bağlanır; önizleme tabloları en fazla 1.000 satır. |
| BL-018 | 2026-12-21 | Faz 4 kararı verildi (D-14); iş BL-033…036 olarak bölündü. |
| BL-033 | 2026-12-21 | Data Model sayfası, anahtar adayları; Power BI gibi büyük/küçük harfe duyarsız tekillik. (PR #15) |
| BL-034 | 2026-12-21 | İlişki tespiti (ad uyumu + %80 değer kapsama, orphan sayısı ve örnekleri) ve tek tıkla demo veri (IDEA-08'in veri kısmı). |
| BL-035 | 2026-12-21 | Önerilen ilişkiyi onayla/reddet/geri al; kararlar `meta.relationships`'te kalıcı, reddedilen tekrar önerilmez, tablo silinince kararları da silinir. |
| BL-036 | 2026-12-21 | Onaylı ilişkilerden fact/dimension/snowflake rolleri; Power BI paketine `model.md` (roller, ilişkiler, kardinalite, tek yön filtre, oluşturma adımları). Faz 4 tamamlandı. |
| BL-037 | 2026-12-28 | DAX: bağlı tablolarda ölçü adları model genelinde tekil (`Total Rows (sales)`), sayısal ID kolonunun ortalaması yok, ID sayımında boşlar sayılmaz (DISTINCTCOUNTNOBLANK). |
| BL-026 | 2026-12-28 | Power BI Desktop'ta doğrulandı: demo modelin 21 ölçüsü, 3 ilişkisi ve üç Power Query betiği; uydurma ankette 14 ölçü (NPS, top-box, Evet %, TRUE %). Hepsi SQL ile aynı. Power BI'ın harf büyüklüğünü ve sondaki boşluğu ayırt etmediği görüldü. Elle yapıştırma ve ilişkilerin kendiliğinden kurulması denenmedi. |
| BL-038 | 2026-12-28 | TRUE/FALSE pay ölçüsü Power BI'da hata veriyordu (`COUNT` bu tipi kabul etmiyor); `COUNTA` oldu. BL-026 sırasında bulundu. |
| BL-039 | 2026-12-28 | UI gözden geçirme: 8 sekme 6'ya indi (temizlik sekmeleri önde), sekme başına sorun sayısı kartları, seçilen tablo sayfalar arasında hatırlanır, yükleme sonrası yeni tablo seçilir ve aynı dosya iki kez yüklenemez, Approve sonrası sekme zıplamaz, Overview'da adımlar + demo düğmesi, indirme düğmesi üstte, mavi tema. |
| BL-040 | 2026-12-28 | Excel'de karışık tipli kolon (sayı + metin, tarih + sayı) artık yükleniyor: kolon metin olarak kalır, uyarı farklı hücrelerin satırlarını söyler. Önceden büyük dosyada DuckDB hata veriyor, küçük dosyada uyarısız metne dönüyordu. |
| BL-042 | 2026-12-28 | Kullanıcı geri bildirimi: yardım ve veri konumu Overview'den ayrı **Help** sayfasına taşındı; Duplicates'te tüm gruplara tek tıkla aynı karar; Text check'te düzeltilmiş değerin satırı Rules'ta silinmek istenirse uyarı + onay (ters sırada da haber verir). |
| BL-043 | 2026-12-28 | Statistics sayfası: tüm kolonların özeti, tek kolon (histogram, kutu grafiği, Q-Q), iki kolon (test türü veriden seçilir), korelasyon matrisi. Kural dışı değerler çıkarılabilir; tekrar satır ve yazım varyantı uyarısı. Data Explorer > Columns'taki eski istatistik tabloları buraya taşındı (D-15). |
| BL-044 | 2026-12-28 | Kullanıcı geri bildirimi: toplu seçim düğmeleri karar tablosunun altına alındı, Missing ve Rules'a da eklendi. Değer isteyen seçenekler (Fill, Replace) toplu yok; Text check'te düzeltilmiş değerler toplu silmeye girmez. |
| BL-045 | 2026-12-28 | Statistics'i herkes için anlaşılır yapma (kullanıcı geri bildirimi): her terimde soru işareti + tek cümle, grup grafiği sıralı çubuk oldu, histogramda çan eğrisi, Q-Q uzman bölümünde, Correlations neden bazı kolonları almadığını söylüyor. Hata düzeltildi: güven aralığının alt ucu 1 ondalığa yuvarlanıyordu (3,36 yerine 3,4). |
| BL-046 | 2026-12-29 | Yeni görünüm (kullanıcı geri bildirimi): her sayfanın kendi rengi ve simgesi, menü ve seçenekler düğme biçiminde, sorun kartları 0 ise yeşil, değilse turuncu, lacivert koyu tema ve yeni açık tema. Yardım yazıları ve soru işaretleri küçültüldü. Görünüm tek yerde: `ui/style.py`. |
| BL-047 | 2026-12-29 | Aero görünümü (kullanıcı isteği): arkada sayfa renginde yumuşak ışık, cam paneller, parlak düğmeler; koyu ve açık tema. Yalnız CSS (`ui/style.py`); tablolar ve grafikler düz zeminde kalır, bulanıklık filtresi yok (yavaş). |
| BL-048 | 2026-12-29 | Sade modern görünüm: kullanıcı Aero'yu (BL-047) "Windows 7 gibi" bulup geri çevirdi. Nötr gri zemin, ince çizgiler, tek parça seçim çubuğu, siyah/beyaz ana düğme; renk yalnız sayfa simgesi, sekme çizgisi ve sorun sayılarında. Statistics bölüm seçeneklerinin altındaki açıklamalar kaldırıldı. |
| BL-049 | 2026-12-29 | Açık/koyu tema geçişi: sağ üstte System / Light / Dark (Streamlit'in kendi menüsü, diğer maddeleri gizli). Renkler tarayıcıda `light-dark()` ile seçilir; grafikli sayfa tema değişince yeniden çizilir (`follow_theme`). |
| BL-050 | 2026-12-29 | "What does this mean?": Statistics'te One column ve Two columns sonuçlarını dört soruyla açıklar (ne demek, ne kadar emin olabilirim, ne demiyor, sırada ne var). Sabit kurallar, AI ve internet yok (`modules/interpretation.py`). Tek bir satır Pearson'ı 0,2'den fazla değiştiriyorsa o satırı ve onsuz sonucu söyler. Correlations bölümünde henüz yok. |
| BL-051 | 2026-12-29 | BL-050 hatası: puan kolonlarında (1-5 gibi) karar sıralama testinden, cümle ortalamadan geliyordu; ikisi ters düşünce yanlış grubu "en yüksek" gösteriyordu. Artık sıralama testinin öne koyduğu grubu söyler, ortalama ters yöndeyse uyarır. p = 0,049 ve 0,051 artık aynı "5" olarak yazılmaz. Bilinen sınır: yan yana iki uç satır, tek satır kontrolüne takılmaz. |
| BL-052 | 2026-12-29 | "What does this mean?" Correlations bölümünde de var: kaç çift gerçekten ilişkili (düzeltilmiş p ile), en güçlü aynı yönlü ve ters yönlü çift, çok çift karşılaştırınca şansla çıkanlar, en güçlü çiftte tek satırın etkisi (yalnız Pearson). |
| BL-041 | 2026-12-29 | Excel'de sayı + TRUE/FALSE karışık kolon: pandas TRUE'yu uyarısız 1 yapıyordu (`1, 0, TRUE, 5` -> `1, 0, 1, 5`). Artık hücreler dosyadaki gibi, metin olarak kalır ve uyarı satırı söyler (BL-040 ile aynı yol). Yalnız TRUE/FALSE ya da yalnız sayı olan kolonlar değişmedi. |
| BL-053 | 2026-12-29 | Metin olarak saklanan tarihler (IDEA-01): Data Explorer'da **Dates** sekmesi ve kartı. Gün/ay sırası ancak bir değer kanıtlıyorsa seçili gelir, yoksa kullanıcı seçer. Tarih olmayan değerler onaydan önce listelenir, temiz kopyada boş kalır ve loglanır. Excel'in gün ile ayı yer değiştirmiş olabileceği durumda uyarı. Türkçe ay adları okunur. |
| BL-055 | 2026-12-29 | Büyük tabloda (541.909 satır, UCI Online Retail) kullanıcı geri bildirimi: metin düzeltmeleri satır satır değil farklı değerler üzerinden (15,4 sn → 0,5 sn altı); sayfa çalışırken bekleme ekranı ve tıklama engeli; Text check'te saklanan yazımda fazla boşluk kalmaz, fazla boşluklar ␣ ile görünür; sık geçen değer yazım hatası sayılmaz (Austria / Australia); Correlations'ta Pearson ile Spearman çok ayrışırsa uyarı, "-0.00" yok. |
