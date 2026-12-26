# Ghost Environment 0.5.0-beta.3

[Kurulum ve kaldırma](BETA.md) · [Tek komutla karma kurulum](BETA2.md) · [Docker ve servisler](F4.md) · [Önceki sürüm](RELEASE.md)

## Yerel kabul

| Hedef | Genel test | npm ve karma test | Django + PostgreSQL + Node ilk başarılı kontrol |
|---|---:|---:|---:|
| [Ubuntu 24.04.5](acceptance/ubuntu-beta3.txt) | 141 | 22 | 5,87 sn |
| [Linux Mint 22.3](acceptance/mint-beta3.txt) | 141 | 22 | 7,58 sn |

KVM misafirleri x86-64, iki sanal işlemci, 2 GiB bellek ve dış ağ kapalı şekilde hazırlandı. [Başlatıcı](../tests/integration/f23/vm.py) özel init kullanıyor. uv 0.13.7, Node 24.20.0, npm 11.19.0, PostgreSQL 16.16 ve yerel wheel dosyaları önceden sağlandı. Python 3.12.3 ortamına Django 5.2.20 ile psycopg 3.3.10 kuruldu. Testler genel kullanıcı hesabında çalıştı. Süreler insan incelemesini ve araç hazırlığını dışarıda bırakıyor.

- [Gerçek karma örnek](../tests/integration/django_postgres.py) yanlış veritabanını, izin reddini ve eksik soketi engeller. Sunucu tekrar açıldığında sağlık kontrolleri geçer. Ayrı Node PostgreSQL ihtiyacı bulunan db.js, db-client.cjs ve db-client.mjs örneklerinin her birinde kod 4 ve ready=false beklenir. Gymora üzerinde işlem yapılmadı.
- [Çevrimdışı karma aktarım](../tests/integration/f23/transfer.py) her hedefe ayrı olarak hazırlanan sentetik wheel ve npm arşivini taşır. Kaynak ve hedef özetleri aynı koşu içinde eşleşir. Kod, servis verisi ve araçlar ZIP içinde taşınmaz.
- [Paket terminal testi](../tests/integration/terminal.py) ilk onay reddinde hiçbir ortam oluşturulmadığını ve aynı çağrıda üç aşamanın ayrı onayla geçtiğini doğruladı.
- Gerçek ağ kabulü beta 2 ile PyPI idna 3.10 (70.442 bayt) ve npm is-sorted 1.0.5 (2.112 bayt) kullanılarak yapıldı. İlk plan yalnız iki dosyayı aldı, tekrar sıfır bayt istedi. Beta 3'te süre bütçesi eklenen okuyucu [aynı arşivler ve yerel HTTP yanıtları](../tests/integration/fetch_replay.py) üzerinden yeniden çalıştırıldı. [Özetler](acceptance/fetch-replay.json). İkinci bir dış indirme yapılmadı.
- [Docker kabulü](../tests/integration/docker_accept.py) için üretilen üç imaj yerel tabanlardan derlendi. PostgreSQL, Python ve Node sağlıklı duruma geldi. Node → Python HTTP yanıtı ve Python → PostgreSQL soketi sınandı. SQL istemcisi app olarak bağlandı ve yönetici, veritabanı oluşturma, rol oluşturma, replikasyon ve satır güvenliğini aşma yetkilerinin kapalı olduğunu doğruladı. [Sonuçlar](acceptance/docker-beta3.txt). Test projesinin konteynerleri, ağı, birimi ve yeni imajları temizlendi. Taban imajları yerelde saklandı. Bu test küçük bir HTTP uygulaması kullanır. Gerçek Django testi ayrı KVM akışındadır.

## Performans

[Ham sonuçlar](acceptance/comparison-beta3.json) · [Ölçüm kodu](../tests/integration/compare.py) · [Yerel Devbox ayarı](../tests/integration/devbox/offline)

| Akış | Medyan | En kısa – en uzun |
|---|---:|---:|
| Manuel komut dizisi | 0,315 sn | 0,315 – 0,415 sn |
| Docker | 0,615 sn | 0,515 – 0,665 sn |
| Ghost setup | 1,181 sn | 1,137 – 1,522 sn |
| Devbox | 2,119 sn | 2,069 – 2,170 sn |

Her yöntemde beş yeni dizin, aynı iki küçük yerel paket ve aynı sürüm beklentileri kullanıldı. Çalıştırma sırası değiştirildi. Manuel, Docker ve Devbox yolları aynı uv --target ve npm ci komutlarını ve örnek kopyalamayı içerir. Docker hazır postgres:16.16 tabanlı geçici konteynerde sunucu başlatmadan çalışır. Devbox 0.23.1 boş paket listeli yeni proje ile yerel nixpkgs 8edc0c72e3a38faf5434e40d1f19431125fe4b30 kullanır. İlk hazırlıkta Nix erişim ve uzak kaynak çözümleme sorunları yaşandı. Beş ölçümden önce yerel profil ve çevrimdışı girdi seçildi.

Ghost hazır proje dizininde sürümlü venv, bağımlılık doğrulaması, durum günlüğü, planlar ve üç otomatik test onayı ile çalıştı. Ghost bu örnekte manuel ve Docker yollarından uzun, Devbox yolundan kısa sürdü. İnsan zamanı, imaj derlemesi, uzak paket indirme ve sıfırdan araç kurma bu ölçümde yoktur. Sonuçlar genel hız iddiası sağlamaz.

## Bağımsız kod incelemesi

Kullanıcı onayıyla ayrı bir ajan 7722752 kodunu salt okunur olarak ve sonrasında beta 3 değişikliklerini statik olarak inceledi. İnceleme sonucunda aşağıdaki değişiklikler yapıldı.

| Bulgu | Düzeltme ve kalan sınır |
|---|---|
| Compose uygulaması yönetici hesabı alıyordu | Ayrı app rolü, iki farklı sır, ayrı db_data_v2 birimi, giriş ve yetki kontrolü. Eski birim otomatik taşınmaz. |
| Node kaynak uzantıları eksik taranıyordu | Ortak uzantı listesi ve tireli adlar desteklendi. Dinamik kaynakların tamamı çözülemez. |
| Kesintide eksik dosya kalabiliyordu | Aynı dizinde geçici dosya, fsync ve üzerine yazmadan bağlantı oluşturma. Çökme sonrası geçici dosya veya çoklu işlemde tamamlanmış dosyalar kalabilir. |
| Kurulum hedefi ve indirme bütçesi | Grupça yazılabilir hedef reddedilir. İndirmede boş alan ve 120 saniyelik okuma bütçesi denetlenir. DNS ve başlık alımı için kesin toplam süre garantisi yoktur. |

[Ek testler](../tests/test_hardening.py). İnceleme harici bir sertifikasyon değildir. Uygulama doğrulamasında çalıştırılan kod yerel kullanıcı yetkilerine sahiptir. Güvenilmeyen projeler ayrı işletim sistemi yalıtımı gerektirir. Yerel makinede Windows, macOS ve ARM hedefi olmadığından yalnız Linux x86-64 sınandı.

## Teslim ve imza hazırlığı

Kaynak Git kaydı `fd4c5b19f3ad425e35586b1e17780edebdc52799`. [Üretim denetimi](../tools/reproduce.py) aynı kaydın iki ayrı temiz dışa aktarımından birebir aynı paketi oluşturdu. Çalıştırılabilir dosya 216.371 bayt. SHA-256 `bfc073c66f6ae168b4ae5e0f5f2195e6318670d1ddbc328a8e92343e16ac8f04`.

```bash
/usr/bin/python3 -IBS tools/reproduce.py
(cd dist/0.5.0-beta.3 && sha256sum -c SHA256SUMS)
/usr/bin/python3 -IBS tests/integration/terminal.py
```

Uygulama [MIT](../LICENSE) lisanslıdır. Lisans metni ZIP içinde ve yanında bulunur. Test araçları, imajlar ve üçüncü taraf paketler çalıştırılabilir dosyada yoktur. Bağımlılıkların dağıtım hakları ayrıca incelenmelidir. SHA256SUMS paket ve lisansı kapsar. İleride ayrık imza atılacaksa yetkili imzacı bu dosyayı doğrulayıp kendi anahtarıyla imzalamalıdır. Anahtar oluşturulmadı, imza atılmadı, yayın yapılmadı.
