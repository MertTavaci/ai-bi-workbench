# Katı kurallar

Bu kurallar pazarlık konusu değildir. Bir kuralı değiştirmek gerekiyorsa önce kullanıcı onayı alınır ve
`docs/DECISIONS.md`'ye kayıt düşülür. Review eden ajan her değişikliği bu listeye karşı kontrol eder.

## Veri bütünlüğü
- **R1.** `raw` şemasındaki tablolar yüklendikten sonra **asla** değiştirilmez. Temizlik yalnızca `clean` şemasına yazar
  ve her seferinde orijinalden, karar logunu yeniden oynatarak üretilir.
- **R2.** Kullanıcı görmeden ve onaylamadan hiçbir veri değişmez. Her değişiklik `meta.transformations`'a loglanır.
- **R3.** Kalıcı silme her zaman ayrı ve açık onay ister (yazarak onay). Varsayılan, geri alınabilir yoldur (çöp kutusu).
- **R4.** Analitik sonuç **uydurulmaz**. Doğrulanmamış çıktı (DAX, Power Query, AI açıklaması) açıkça
  "doğrulanmadı" diye işaretlenir.

## Mimari
- **R5.** DuckDB'ye erişim **yalnızca** `modules/database_manager.py` üzerinden. Başka hiçbir dosya `duckdb.connect` yapmaz.
- **R6.** `modules/` içinde Streamlit importu yok; mantık burada ve unit-test'li. `ui/` ince kalır: sadece
  widget, session state, modül çağrısı.
- **R7.** Ayarlanabilir her değer `config.py`'de. Sihirli sayı/yol kod içine gömülmez.
- **R8.** SQL içinde kullanıcıdan gelen isimler `quote_ident` ile, değerler parametre (`?`) ile. String birleştirme ile
  değer gömülmez.

## SQL ve AI güvenliği
- **R9.** Kullanıcının ya da AI'ın yazdığı her SQL `sql_validator.validate_sql` + `run_select`'in DuckDB kontrolünden
  geçer. Bu iki katmandan biri asla kaldırılmaz veya gevşetilmez.
- **R10.** AI'ın ürettiği SQL **asla otomatik çalışmaz**; editöre konur, kullanıcı okuyup Run'a basar.
- **R11.** AI'a yalnızca yapı (tablo/kolon adı, tip, satır sayısı) ve kullanıcının açıkça izin verdiği küçük kategori
  değerleri gider. Gönderilen prompt UI'da gösterilir. Dışarıya gönderilen veri kapsamını genişleten her değişiklik
  önce `DECISIONS.md`'ye yazılır ve kullanıcı onayı alır.
- **R12.** API anahtarı ve `.env` asla commit edilmez, loglanmaz, hata mesajında gösterilmez.

## Test ve kalite
- **R13.** `modules/` altındaki her davranış değişikliği test ile gelir. Bulunan bir bug önce onu yakalayan bir testle
  yeniden üretilir, sonra düzeltilir.
- **R14.** Testler ağa, API anahtarına, Power BI'a ihtiyaç duymaz (sahte client / saf fonksiyon).
- **R15.** Suite yeşil olmadan hiçbir iş "bitti" sayılmaz.
- **R16.** Yeni bağımlılık eklemek: `requirements.txt` güncellenir ve `DECISIONS.md`'ye gerekçe yazılır.

## Türkçe veri
- **R17.** Türkçe veri birinci sınıf vatandaştır: cp1254 kodlaması, `;` ayırıcı, `İ/ı` büyük-küçük harf, ondalık virgül.
  Metin işleyen her yeni özellik Türkçe örnekle test edilir.

## Git ve iş birliği
- **R18.** Commit/push yalnızca kullanıcı (ya da onun açık talimatıyla orkestra şefi) istediğinde.
- **R19.** Bir görev = bir backlog ID'si = bir branch. Branch adı: `bl-<id>-<kisa-ad>` (ör. `bl-003-csv-row-numbers`).
- **R20.** Ajan, görevinin kapsamı dışındaki dosyalara dokunmaz. Kapsam dışı bir sorun görürse düzeltmez,
  raporunda "öneri" olarak yazar (orkestra şefi backlog'a ekler).
- **R21.** Kullanıcıya görünen bir özellik ya da sınırlama değiştiyse `README.md` aynı değişiklikte güncellenir.
