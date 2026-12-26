# Ghost explain · Bir gereksinim neden görünüyor?

```bash
./ghost explain --project examples/mixed
./ghost explain --project examples/mixed --only service:PostgreSQL
./ghost explain --project examples/mixed --only runtime:frontend:node --json
./ghost explain --project examples/restore --only package:demo
```

İlk örnekte iki farklı kaynak PostgreSQL'e işaret eder. requirements.txt içindeki psycopg bir sürücü ipucudur. config/settings.py içindeki DATABASES.ENGINE açık bir beyandır. İkisi aynı kayıtta görünür. Bağlantı denenmediği için sunucunun hazır olduğu veya yeni bir veritabanı gerektiği sonucuna varılmaz.

Karma örnekte Django ve psycopg sürüm aralığıyla bildirilmiştir. F2 her ikisi için de tam sürüm ve tek SHA-256 ister. Bu nedenle ilk üç komut 4 döner. Son örnekte demo paketinin bildirimi geçerlidir. Dosyaları sınamak için ayrıca `./ghost restore --project examples/restore --dry-run` kullanın.

## Çıktıyı okuma

- `--only` kayıt kimliğini tam ve büyük/küçük harfe duyarlı eşleştirir. Tüm kimlikler için filtresiz raporu açın. Boşluk içeren kimliği tırnak içine alın. Filtre yalnız gösterilen kayıtları değiştirir. Özet, engeller ve çıkış kodu projenin tamamına aittir.
- `--inspect-venv` izinli .venv metaverisini, `--inspect-system` ilgili kütüphane dosyalarını ve TCP dinleyicilerini, `--inspect-env` değişken adlarının varlığını ekler. [Keşif sınırları](P0.md) geçerlidir. Ortam değerleri ve betik gövdeleri aktarılmaz. Modül ve dosya adları özel olabileceğinden raporu paylaşmadan önce inceleyin.
- Kod 0, açıklama sırasında bilinen bir engel bulunmadığını gösterir. Belirsizlikler kalabilir. Kod 4, Python bildirim engeli, çelişki, gözlenen uyumsuzluk veya inceleme gerektiren sorun bulunduğunu gösterir. Kod 2 geçersiz girdi veya bilinmeyen kimliktir. Hiçbiri uygulamanın başladığını göstermez.
- `explain` salt okunur. Proje betiği, uygulama, paket kurucu veya servis çalıştırmaz. Plan onayı vermez. Gözlenen .venv yorumlayıcısı ve Ghost'un kurulum için kullanacağı Python farklı olabilir.

## JSON şeması 1

| Alan | Yorum |
|---|---|
| platform | Analizi yapan işletim sistemi, mimari ve Python çalışma zamanı etiketi. Başka hedef için uyumluluk garantisi yoktur. |
| requirements[].id | Tür, varsa bileşen ve ad. Portlarda listen ve connect ayrı kimliklerdir. |
| scopes, role, constraints | Kapsamlar, kullanım biçimi ve kaynaklardaki desteklenen sürüm koşulları. |
| evidence, confidence | Her kaynağın konumu, kapsamı ve kanıtı. declared açık beyan, inferred ipucu, observed_only yalnız yerel gözlem. Güçlü kanıt eklendiğinde önceki ipucu korunur. |
| observation, status | Gözlemin kaynağı ve sonucu. Bir paket koşuluyla eşleşme ile bütünlük denetimi ayrı değerlendirilir. |
| pin | Python paketi için bildirilmiş kesin sürüm ve SHA-256 veya seçilememe nedeni. Gözlenen sürüm buraya taşınmaz. |
| conflicts, uncertainties, reasons | Çelişki, eksik bilgi ve bunların Türkçe açıklamaları. Otomasyonlar sabit kodları okumalıdır. |
| related | Örneğin import:yaml ile package:pyyaml arasında olası eşleşme. Yetki vermez. |
| impact | python_restore, application, container için kayıt düzeyinde etki. outside_scope yerel paket seçimine katılmaz. pinned dosyanın doğrulandığını göstermez. |
| summary, issues, diagnostics | Tüm proje sayıları, çelişkiler, incelenecek kimlikler ve kayda bağlanamayan sorunların açıklamaları. |
| targets | Yerel kurucunun Python sürümü ve bildirim engelleri. Gerçek ön kontrol yapılmadı, uygulama sınanmadı, konteyner üretilmedi. |

## Ortak model ve uyumluluk

[model.py](../src/ghost_env/model.py) kaynak beyanlarını birleştirir, Python koşullarını ve sabitleme kararını taşır. [analysis.py](../src/ghost_env/analysis.py) keşfi, gözlemleri ve hedef etkilerini birleştirir. Çalışma sırasında üretilen kayıtlar yalnız bellekte tutulur. JSON bir kurulum girdisi olarak geri yüklenmez.

Capture önceki Python manifestini bu modelden üretir. Doctor ve diff aynı koşullarla gözlemleri karşılaştırır. Baseline yalnız eski şemanın alanlarını seçer. Restore güvenilir Python alt kümesini yeniden okur ve aynı bildirim denetimini uygular. Kurulum için JS taraması, yerel gözlem ya da Docker gerekmez. Yerel kurulum yine dosya, kaynak, kilit ve kullanıcı onayı denetimlerinden geçer.

Çelişki örnekleri arasında kesişmeyen sayısal Python koşulları, aynı sürüm için farklı SHA-256 değerleri, aynı alt projedeki farklı Node sürüm sabitlemeleri ve paket yöneticileri vardır. Farklı alt projelerin Node sürümleri birleştirilmez. Tam semver çözümü, dinamik yapılandırma, ABI doğrulaması, gerçek servis testi ve Docker çıktısı bu sürümde yoktur.
