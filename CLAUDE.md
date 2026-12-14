# AI-Assisted BI Workbench — agent giriş noktası

Bu dosya her Claude oturumunda otomatik yüklenir. Kısa tutulur; ayrıntı `docs/` altındadır.

## Proje
Streamlit + DuckDB ile yerel çalışan BI aracı: CSV/Excel yükleme, profilleme, onaylı temizlik, salt-okunur
SQL Workbench, Claude ile text-to-SQL, DAX ve Power BI export paketi. Portfolyo projesi; tek kullanıcı, yerel.

## Önce bunları oku (sırayla)
1. `docs/RULES.md` — katı kurallar. İhlal eden değişiklik kabul edilmez.
2. `docs/WORKFLOW.md` — roller (orkestra şefi / ajanlar), görev akışı, Definition of Done.
3. `docs/ARCHITECTURE.md` — modül sınırları, veri katmanları.
4. `docs/BACKLOG.md` — iş listesi, öncelikler, durumlar. Görevler buradaki ID ile anılır (`BL-xxx`).
5. `docs/DECISIONS.md` — alınmış kararlar. Bir kararı değiştirmek yeni bir kayıt gerektirir.

## Skill'ler ve ajanlar (`.claude/`)
- `karpathy-guidelines` skill'i: kod yazan, review eden ya da refactor eden her ajan işe başlamadan yükler
  (önce düşün, en basit çözüm, cerrahi değişiklik, doğrulanabilir hedef). Çelişkide `docs/RULES.md` önceliklidir.
- `mentor` ajanı: her tamamlanan görevden sonra kullanıcıya ne yapıldığını öğretir, notu `docs/learning/`'e yazar.

## Komutlar
```
.venv\Scripts\python -m pytest -q          # tüm testler (ağ ve API anahtarı gerekmez)
.venv\Scripts\python -m streamlit run app.py
```

## Dil
Kod, yorumlar, UI metinleri, README ve commit mesajları **İngilizce**. `docs/` altındaki süreç dokümanları ve
kullanıcıyla konuşma **Türkçe**.
