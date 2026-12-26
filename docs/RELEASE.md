# 0.5.0-beta.2 · Yerel kabul ve sürüm kaydı

[Komutlar](BETA2.md) · [Görev durumu](../TASKS.md) · [Önceki kabul](ACCEPTANCE.md)

## Kabul

| Ağsız KVM, x86-64 | Genel test | npm ve karma test | İlk gerçek karma başarı | Arşiv aktarımı |
|---|---:|---:|---:|---|
| [Mint 22.3](acceptance/mint-beta2.txt) | 138 | 22 | 7,88 sn | Geçti |
| [Ubuntu 24.04.5](acceptance/ubuntu-beta2.txt) | 138 | 22 | 5,70 sn | Geçti |

Her hedefte 160 testin yanında [kesinti, ENOSPC, kurtarma ve geri alma](../tests/integration/f23/accept.py), [Django, PostgreSQL ve Node](../tests/integration/django_postgres.py) ve [karma aktarım](../tests/integration/f23/transfer.py) ayrı çalıştı. Önceden hazırlanan araçlar Python 3.12.3, uv 0.13.7, Node 24.20.0, npm 11.19.0 ve PostgreSQL 16.16. Django 5.2.20 ve psycopg 3.3.10 yerel wheel deposundan kuruldu. İlk yerel örnek 5,99 sn sürdü. Gymora kullanılmadı. VM'lerde özel init ve yalnız loopback kullanıldı.

Aktarımda sentetik MIT paketleri kullanıldı. Her VM için ayrı npm tar dosyası üretildiği için iki koşunun özetleri farklıdır. Her koşuda kaynak ve hedef özeti eşleşti. Python ve npm aynı ZIP içinden açıldı, çevrimdışı kurulum ve bağımsız kontrol geçti. Örnek uygulama kaynakları ve araçlar bağımlılık arşivine dahil değildir.

[CLI terminal testi](../tests/integration/terminal.py) dağıtım dosyasında onay reddini ve üç onayla tek çağrıyı doğrular. [Yeni testler](../tests/integration/npm/test_beta.py) indirme taklidi, bozuk veri, yanlış kaynak, eski onay, yerel onarım, alt proje, risk, npm paket farkı ve üç servisli çıktıyı içerir. Compose yapılandırması yerel docker compose config ile doğrulandı. Gerçek PyPI ve npm ağı, karma Dockerfile derlemesi ve servislerin başlatılması doğrulanmadı.

## Performans

[Ham sonuçlar](acceptance/comparison-beta2.json) · [Yöntem](../tests/integration/compare.py)

| Yol | Medyan | En kısa – en uzun |
|---|---:|---:|
| Manuel komut dizisi | 0,315 sn | 0,314 – 0,415 sn |
| Docker | 0,916 sn | 0,615 – 2,320 sn |
| Ghost setup | 1,282 sn | 1,183 – 1,325 sn |
| Devbox | Ölçülmedi | Yerel araç bulunamadı |

Beş turda sıra değiştirildi. Her yol aynı küçük demo wheel ve tgz ile iki dilin sürüm kontrolünü çalıştırdı. Manuel komutlar otomatik yürütüldü. uv --target ve npm ci kullanan yollar kaynak kopyalamayı içerir. Docker mevcut postgres:16.16 imajında sunucuyu başlatmadan salt okunur bağlanmış yerel araçlarla yeni ağsız konteyner açtı. İlk hazırlık denemesinde libexpat eksikti, beş ölçümden önce yerel kopya sağlandı. Ghost hazır proje dizininde sürümlü venv, npm alanı, kilit ve bütünlük kontrolleri, kayıt ve otomatik test onaylarıyla çalıştı. Bu örnekte Ghost en uzun süreyi aldı. İnsan zamanı, imaj oluşturma ve indirme dahil değildir. Sonuçlar gerçek projelere genellenemez. Windows, macOS ve ARM için uygun çalışma hedefi yoktu.

## Kaynak ve bütünlük

- Kaynak kaydı `7722752a4103be423fae1c99f21f320a51600c4c`. Git deposu yerel oluşturuldu. Önceki çalıştırılabilir dosya dist/ghost-env konumunda korundu.
- Yeni dosya `dist/0.5.0-beta.2/ghost-env`, 213439 bayt. SHA-256 `7eb5324039523b5588b9ef99955dff4f2845dee9edf9e9b95792b620cfe5ad80`.
- [Yeniden üretim](../tools/reproduce.py) Git arşivinden iki bağımsız geçici dizine yalnız kaynak modüllerini, üretim aracını ve MIT metnini çıkarır. Üretilen dosyalar yerel paketle birebir eşleşti. Test önbelleği, araç ikilileri, örnek paketler ve proje bilgileri dahil edilmez.

```bash
/usr/bin/python3 -IBS tools/reproduce.py
(cd dist/0.5.0-beta.2 && sha256sum -c SHA256SUMS)
/usr/bin/python3 -IBS tests/integration/terminal.py
```

## Güvenlik ve imza hazırlığı

Geliştirme sırasında paket içeriği, ağ yolları, kaynak sınırlaması, onayların ayrılması, arşiv doğrulama, betik ve süreç başlatma noktaları incelendi. Kurulum için shell komut dizisi kullanılmaz. Onaylanan uygulama kodu kullanıcı yetkisine sahiptir. Dosya sistemi ve ağ yalıtımı sağlanmaz. Önceden yüklenen araçlara, seçilen paket kaynaklarına ve onaylanan uygulama koduna güven gerekir. İndirme ve aktarımda yazım hatası kısmi çıktı bırakabilir. İşlem günlüğü projeyi tümüyle geri yüklemez.

[MIT metni](../LICENSE) uygulama paketinin içinde doğrulandı. Bağımlılık arşivlerinin lisans etiketleri ile bildirimleri filtrelenir. Dağıtım hakları için ayrıca inceleme gerekir. Harici veya bağımsız inceleyici kullanılmadı. Uygun yerel bağımsız tarayıcı bulunamadı. Bağımsız incelemede ağ çıkışı ve kötü niyetli girdiler, eşzamanlı dosya değişimleri, kullanıcı kodunun yetkileri, bağımlılık kaynakları ve imza zinciri ele alınmalı.

SHA256SUMS ayrık imza için hazırlandı. İmza atılmadı ve anahtar oluşturulmadı. İleride yetkili imzacı kendi doğrulanmış anahtarıyla özet dosyasını imzalayabilir. Kullanıcılar anahtar parmak izini ayrı bir kanaldan doğrulayıp önce imzayı, sonra paket özetini kontrol etmelidir. Yayın yapılmadı.
