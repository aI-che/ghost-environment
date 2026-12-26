# Yerel beta kabulü · 0.5.0-beta.1

[Kurulum](BETA.md) · [Önceki Python kabulü](F23.md) · [Test düzeni](../tests/integration/f23/vm.py) · [Karma uygulama](DJANGO_POSTGRES.md)

## Ortamlar ve sonuçlar

| KVM x86-64 | Genel | npm | İlk karma başarı | Sonuç |
|---|---:|---:|---:|---|
| [Ubuntu 24.04.5 LTS](acceptance/ubuntu-final.txt) | 138 / 24,715 sn | 16 / 10,127 sn | 5,61 sn | Geçti |
| [Linux Mint 22.3 Xfce](acceptance/mint-final.txt) | 138 / 57,232 sn | 16 / 19,097 sn | 7,72 sn | Geçti |

Misafirler yeni dosya sistemleri, özel init, iki sanal işlemci, 2 GiB bellek ve yalnız yerel döngü arayüzüyle başlatıldı. Tam masaüstü kurulumu yapılmadı. Testler yetkisiz kullanıcıyla çalıştı. Python 3.12.3, uv 0.13.7, NVM düzeninde Node 24.20.0 ve npm 11.19.0 kullanıldı. Test hazırlığı uv, Node, npm, PostgreSQL 16.16 araçları, yerel wheel dosyaları ve gerektiğinde libpq sağladı. Django 5.2.20 ve psycopg 3.3.10 proje ortamına Ghost ile kuruldu. Test süresi ölçümleri bu hazırlığı içermez.

## Denetlenen davranışlar

- Kurulum tekrarı noop. SIGINT, SIGKILL, kilit yarışı ve dolu disk senaryolarında önceki yorumlayıcı korunuyor. Kurtarma ve geri alma sınanıyor.
- Gerçek Django WSGI isteği, PostgreSQL ve frontend kontrolü birlikte çalışıyor. Ayrı Node PostgreSQL bulgusu kod 4, yanlış veritabanı, reddedilen erişim ve eksik soket kod 6 üretiyor. Sunucu yeniden açılınca doğrulama geçiyor. Test kümesi siliniyor.
- Ana makinenin ürettiği demo wheel arşivi misafirde açılıyor. Kaynak ve hedef SHA-256 değeri `e913a6338354f29c33de3560d3e4670d8d823e6190f84e58274bd0d6607ed865`. Çevrimdışı restore ve bağımsız Python kontrolü uygulanıyor. npm aktarım testi iki geçici dizinde arşiv baytlarını karşılaştırıyor.
- [Paket kurma ve kaldırma testi](../tests/test_distribution.py) mevcut komutun ve kurulan proje ortamının korunduğunu denetliyor. Yerelde paket ile depo komutunun capture, explain, risk, fix --dry-run, doctor, diff ve services JSON çıktıları, hata akışları ve kodları üç örnekte eşleşti. Paket üzerinden ayrıca geçici karma projede kurulum, doğrulama ve iki geri alma geçti.
- [Docker üretimi](F4.md) için izinli kaynak listesi, onay, çakışma ve veritabanı tercihi test edildi. Yerel Docker Compose yapılandırma kontrolü geçti. İmaj derlenmedi, servis başlatılmadı.

## Ölçüm ve sınırlar

[Son beş örnek](acceptance/benchmark-final.json) · [Önceki beş örnek](acceptance/benchmark.json) · [Ölçüm betiği](../tests/integration/benchmark.py)

Yerel sentetik karma projede keşiften ilk başarılı doğrulamaya medyan 1,333 sn (1,212–1,367), tekrarda 0,726 sn (0,704–0,795). Her örnek yeni dizinde, araç ve paketler hazırken çalıştı. Elle düzeltme gerekmedi. İlk çalıştırmada üç, tekrarda bir ve olumsuz denemede bir otomatik test onayı verildi. Beş olumsuz denemede yanlış hazır sonucu sıfır. Yönetilen alanlar dışındaki izlenen proje dosyalarında beklenmeyen değişim sıfır. Dosya özetleri tüm sistem yazmalarını ölçmez. İnsan inceleme süresi, soğuk indirme ve başka araçlara göre hız farkı ölçülmedi.

Temel inceleme sınırları [Python](F2.md), [npm](F3.md), [uygulama kodu](VERIFY.md) ve [paket aktarımı](F5.md) rehberlerinde. Onaylanan kullanıcı kodu yalıtılmış bir güvenlik alanında çalışmaz. Sır taraması, lisans bildirimi ve dosya özetleri tek başına güven kanıtı sağlamaz. Fiziksel güç kesintisi, diğer mimariler, Windows ve macOS sınanmadı. Bağımsız güvenlik denetimi ve dış yayın yapılmadı.

Git revizyonu alınamadı. Yerel çalıştırılabilir dosyanın SHA-256 değeri `9575baee7af08f4657542a193c8089b3de61de7390dd096b5b8bc66bc0964ab1`. Sanal makine günlükleri imaj ve araç özetlerini içerir. Aynı yerel girdiler hazırsa depo kökünde tekrar çalıştırılabilir.

```bash
cache=.ghost-test-cache
/usr/bin/python3 -IBS tests/integration/f23/vm.py ubuntu "$cache/ubuntu.tar.xz" --kernel-deb "$cache/kernel.deb" --extended "$cache"
/usr/bin/python3 -IBS tests/integration/f23/vm.py mint "$cache/mint.iso" --extended "$cache"
```

## Yayın kontrol listesi

- [x] Yerel komut adı ghost-env, MIT metni ve sürüm bilgisi doğrulandı. Arşivde yalnız başlatıcı, lisans ve 29 Python modülü var. Test imajları, uv, npm, PostgreSQL, demo bağımlılıkları ve kişisel ayarlar pakete eklenmedi.
- [x] Kullanıcı dizininde kurulum, değişmiş hedefi koruma, kaldırma ve proje ortamını koruma testleri geçti.
- [x] İki Linux hedefinde temel ve npm takımları, gerçek karma proje, kesinti, geri alma ve aktarım geçti. Hata örnekleri ve beklenen kodlar aşağıda.
- [ ] Dış dağıtım için sürüm revizyonunu sabitle, aynı paketi temiz kaynaktan yeniden üret, özetleri karşılaştır. İmza, destek ve geri çekme yöntemini belirle.
- [ ] Paylaşılacak kaynak ve örnekler için hak sahiplerini, bağımlılık bildirimlerini ve güvenlik bulgularını tekrar incele. Kullanıcının açık yayın onayını al.

| Senaryo | Beklenen davranış | Test |
|---|---|---|
| Değişmiş plan veya kullanıcı tarafından değiştirilmiş hedef | Kod 8, otomatik seçim yok | [Geçmiş](../tests/test_history.py) |
| Onaysız veya çakışan paket kurulumu | Önizleme, var olan dosya korunur | [Dağıtım](../tests/test_distribution.py) |
| npm kilit veya arşiv uyuşmazlığı, betik | Geçersiz girdi engellenir, kurulum betiği çalışmaz | [npm](../tests/integration/npm/test_npm.py) |
| Lisans bildirimi yok, arşiv yolu kapsam dışında | Aktarım reddedilir | [Aktarım](../tests/test_bundle.py) |
| Bağımsız Node veritabanı bulgusu | Kod 4, hazır sonucu yok | [Karma proje](../tests/integration/django_postgres.py) |
| Yanlış veritabanı, izin reddi veya soket yok | Kod 6, Node kontrolü atlanır | [Karma proje](../tests/integration/django_postgres.py) |
| Kilit yarışı, işlem kesintisi veya dolu disk | Önceki seçim korunur, gerekirse recover uygulanır | [Platform](../tests/integration/f23/accept.py) |
