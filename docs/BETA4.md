# Ghost Environment 0.5.0-beta.4

[Kurulum](BETA.md) · [Karma proje](BETA2.md) · [Aktarım ve kurtarma](F5.md) · [Docker](F4.md) · [Görevler](../TASKS.md)

## Yerel kabul

| Ağsız KVM · Linux x86-64 | Genel | npm ve karma | Django + PostgreSQL + Node ilk başarı |
|---|---:|---:|---:|
| [Ubuntu 24.04.5](acceptance/ubuntu-beta4.log) | 145 | 24 | 5,58 sn |
| [Linux Mint 22.3](acceptance/mint-beta4.log) | 145 | 24 | 7,77 sn |

İki hedefte de Python 3.12.3, uv 0.13.7, Node 24.20.0 ve npm 11.19.0 kullanıldı. Özel init ile açılan temiz misafirlerde araçlar ve paket dosyaları önceden sağlandı. [Gerçek karma örnekte](../tests/integration/django_postgres.py) PostgreSQL 16.16 ve Django 5.2.20 kullanıldı. Süreler araç hazırlığını ve insan incelemesini içermez.

- Her platformda 169 otomatik testin yanı sıra kesinti, kilit yarışı, dolu disk ve geri alma sınandı. Yanlış veritabanı, eksik soket, erişim reddi ve bağımsız Node veritabanı ihtiyacı uygulamanın hazır sayılmasını engelledi. [Karma aktarımda](../tests/integration/f23/transfer.py) her misafirin kaynak ve hedef özetleri eşleşti.
- [Ön denetim](../tests/integration/npm/test_beta.py) bozuk npm paketi, eksik kontrol dosyası, herkese yazılabilir dosya ve eski onayı ilk Python kurulumundan önce durdurdu. [Terminal testi](../tests/integration/terminal.py) paket üzerinde ilk onay reddini ve üç onayla tek çağrıyı sınadı.
- [Arşiv testleri](../tests/test_bundle.py) v1 uyumluluğunu, v2 paket türleri ve bildirim özetlerini, yarım aktarımın devamını ve değiştirilmiş girdilerin reddini sınadı. [Kayıtlı iki gerçek paket](../tests/integration/fetch_replay.py) yeniden indirilmeden okundu. Bu sürümde dış paket sunucularına istek yapılmadı.
- [Compose kabulünde](acceptance/docker-beta4.log) önce PostgreSQL, Python ve Node çalıştı. Uygulama rolünde yönetici yetkisi bulunmadığı SQL ile doğrulandı. İkinci bir proje aynı test ağına bağlanıp yalnız uygulamasını başlattı. Sağlık isteği aynı veritabanına TCP erişimini sınadı. Test ilk veritabanı konteynerinin kimliğini korudu ve oluşturduğu kaynakları temizledi. Gerçek uzaktaki bir veritabanı, TLS ve üretim ayarları sınanmadı.

## Tekrarlanabilir paket

Kaynak kaydı `03ecda7f4f0bc9735f8dcf34a81e4dcd28dcdacf`. Çalıştırıcı 223.198 bayt, SHA-256 değeri `bd7c9017d7b466679d3b7a019532063a2e69c0c8ee5c7beb4ac939b7faf7fb52`. [Üretim denetimi](../tools/reproduce.py) birbirinden bağımsız iki temiz kaynak kopyasından aynı dosyayı oluşturur. [Arşiv üreticisi](../tools/portable.py) çalıştırıcı, lisans, kısa rehber, Git kaydı ve dosya özetlerini tek dizinde toplar.

```bash
/usr/bin/python3 -IBS tools/portable.py
/usr/bin/python3 -IBS tools/portable.py --write
```

İlk komut arşivi iki kez bellekte üretip özetini gösterir. İkincisi yeni bir arşiv yazar, mevcut dosyanın üzerine yazmaz. REVISION dosyası değiştiğinde arşivin özeti değişir. Araç yalnız güvendiğiniz Git kaynaklarında çalıştırılmalıdır.

Yerel paket imzasızdır ve yayımlanmadı. [Önceki bağımsız inceleme](BETA3.md) beta 3 koduna aittir. Windows, macOS, ARM ve Gymora doğrulanmadı. Uygulama kodu ayrı onayla kullanıcının dosya ve ağ yetkilerine erişebilir. Otomatik lisans envanteri yeniden dağıtım haklarını kanıtlamaz.

## Performans

[Beşer ölçüm](acceptance/comparison-beta4.json) · [Karşılaştırma betiği](../tests/integration/compare.py)

| Yöntem | Medyan | Aralık |
|---|---:|---:|
| Manuel komut dizisi | 0,315 sn | 0,314–0,415 sn |
| Docker | 0,666 sn | 0,565–0,866 sn |
| Ghost setup | 1,146 sn | 1,124–1,252 sn |
| Devbox | 2,170 sn | 2,169–2,320 sn |

Her yöntem aynı küçük yerel paketlerle, yeni dizinlerde ve dönüşümlü sırada çalıştı. Manuel, Docker ve Devbox aynı komut dizisini çalıştırdı. Docker hazır bir imajda geçici konteyner açtı. Devbox 0.23.1 yerel Nix ile hazır araçları kullandı. Ghost ayrı ortam, ön denetimler, bütünlük kontrolü, günlük ve otomatik test onaylarını içerdi. [Önceki sürümde](BETA3.md) Ghost medyanı 1,181 saniyeydi. Bu küçük farktan genel hız artışı sonucu çıkarılamaz. Ölçüm imaj derleme, araç indirme veya insanın planı inceleme süresini içermez.
