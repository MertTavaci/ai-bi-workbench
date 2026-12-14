# Çalışma biçimi (multi-agent)

## Roller

**Kullanıcı (ürün sahibi)** — öncelikleri ve kapsamı belirler, kararları onaylar, merge/commit onayını verir.

**Orkestra şefi** — kullanıcının konuştuğu oturum.
- `docs/BACKLOG.md`'nin tek sahibi: madde ekler, öncelik ve durum günceller.
- İşi görevlere böler, her görev için aşağıdaki şablonla brief yazar, ajanlara dağıtır.
- Aynı dosyalara dokunan iki görevi aynı anda dağıtmaz.
- Ajan raporunu kanıt saymaz: diff'i ve test çıktısını kendisi kontrol eder (ya da Reviewer'a verir).
- Kod yazmaz; yalnızca birkaç satırlık düzeltme ve doküman güncellemesi yapabilir.

**Implementer ajan** — tek bir backlog maddesini kendi branch'inde/worktree'sinde uygular.
- Önce `CLAUDE.md` → `RULES.md` → brief'teki dosyaları okur.
- Bug ise önce testle yeniden üretir (R13).
- Kapsam dışına çıkmaz (R20). Bitince "Görev raporu" şablonunu doldurur.

**Reviewer ajan** — yazma yetkisi yok, yalnızca okur ve test çalıştırır.
- Diff'i `RULES.md`'ye ve brief'teki kabul kriterlerine karşı kontrol eder.
- Çıktısı: onay ya da numaralı bulgu listesi (dosya:satır, sorun, öneri).

**QA ajan** (gerektiğinde) — uygulamayı çalıştırıp senaryo dener, eksik testleri yazar.

**Mentor ajan** (`.claude/agents/mentor.md`) — görev bittiğinde ne yapıldığını kullanıcıya öğretir.
- Hedef kitle: istatistik mezunu, junior data analist adayı. Türkçe, önce "neden", istatistik kavramlarıyla köprü.
- Kod değiştirmez; yalnızca `docs/learning/<tarih>-<BL-xxx>-<ad>.md` notunu yazar (kişisel, git'e girmez).
- Not görsel ağırlıklıdır: önce→sonra şeması, akış şeması, tablolar; düz yazı ~250 kelimeyi geçmez.
- Orkestra şefi notun yolunu ve kısa özetini kullanıcıya iletir.

## Skill kullanımı
Implementer, Reviewer ve QA ajanları işe başlamadan `karpathy-guidelines` skill'ini yükler ve brief'e bu ilkelerle bakar:
varsayımları yaz, en basit çözüm, yalnızca gerekeni değiştir, başarıyı testle tanımla. `RULES.md` ile çelişirse `RULES.md` kazanır.

## Görev akışı

```
BACKLOG (Ready) → brief → Implementer → test yeşil → Reviewer → (düzeltme) → kullanıcı onayı → commit/merge → Mentor notu → BACKLOG (Done)
```

1. Orkestra şefi bir maddeyi `Ready`'den seçer, durumunu `In progress` + ajan adı yapar.
2. Brief yazar (şablon aşağıda) ve ajanı başlatır.
3. Implementer raporla döner. Orkestra şefi testleri çalıştırır, diff'e bakar.
4. Reviewer bulgu verirse aynı Implementer'a geri gönderilir (yeni ajan değil, bağlamı olan).
5. Kullanıcı onaylarsa commit edilir; madde `Done` olur, sonuç kısa notla backlog'a yazılır.
6. Orkestra şefi `mentor` ajanını görev ID'si ve branch/commit ile çağırır; kullanıcıya öğrenme notunun yolunu ve özetini iletir.
7. Ajanların raporlarındaki "öneriler" orkestra şefi tarafından backlog'a `Idea` ya da `Ready` olarak eklenir.

## Paralel çalışma kuralları
- Her paralel görev kendi worktree/branch'inde çalışır.
- Brief'te "dokunulacak dosyalar" listesi vardır; iki görevin listeleri kesişiyorsa sıralı yapılır.
- `modules/database_manager.py`, `config.py`, `requirements.txt` ortak dosyalardır: aynı anda yalnızca bir görev değiştirir.
- `docs/BACKLOG.md` ve `docs/DECISIONS.md`'yi yalnızca orkestra şefi değiştirir.

## Brief şablonu

```markdown
### Görev: BL-xxx — <başlık>
**Amaç:** <bir cümle: ne değişecek, neden>
**Bağlam:** <ilgili bulgu, yeniden üretme adımı, ilgili karar (D-xx)>
**Dokunulacak dosyalar:** <liste>  —  **Dokunulmayacak:** <liste>
**Kabul kriterleri:**
- [ ] <gözlemlenebilir sonuç>
- [ ] Yeni/güncellenmiş test: <hangi davranış>
- [ ] `pytest -q` yeşil
- [ ] README güncel (kullanıcıya görünen değişiklikse)
**Kapsam dışı:** <yapılmayacak şeyler>
```

## Görev raporu şablonu (ajan doldurur)

```markdown
### Rapor: BL-xxx
**Durum:** Done | Blocked (<neden>) | Partial (<eksik>)
**Değişen dosyalar:** <liste>
**Ne yapıldı:** <2-4 madde>
**Testler:** <eklenen testler> — suite: <N passed>
**Doğrulanmayanlar:** <ör. UI elle denenmedi, Power BI'da çalıştırılmadı>
**Öneriler (kapsam dışı):** <backlog adayı bulgular>
```

## Definition of Done
- Kabul kriterlerinin hepsi işaretli.
- `pytest -q` yeşil; yeni davranış testli.
- `RULES.md` ihlali yok (Reviewer onayı).
- Kullanıcıya görünen değişiklikte README güncel; yeni karar varsa `DECISIONS.md`'de.
- Doğrulanamayan kısım (UI, Power BI) raporda açıkça yazılı.
- Mentor öğrenme notu `docs/learning/` altında yazıldı.

## Backlog'a madde ekleme
Yeni fikir/öneri her zaman `docs/BACKLOG.md`'de `Idea` olarak açılır; tartışmadan doğrudan koda geçilmez.
Kullanıcı önceliklendirince `Ready` olur.
