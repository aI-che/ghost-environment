# Önceki aşamaların kayıtları

Bu belgede her sonuç ilgili sürümün kapsamını gösterir. [Güncel görevler](../TASKS.md)

## Beta 3 görevleri

| Adım | Doğrulanan yerel kapsam | Sınırlar |
|---|---|---|
| 1 · Karma kabul | Gerçek Django ve PostgreSQL, Node, olumsuz durumlar ve tekrar | Geçici örnek. Gymora kullanılmadı |
| 2 · Tek komut ve indirme | setup, ayrı adım onayları, gerçek PyPI ve npm aktarımı, tekrar indirmeme, çevrimdışı kurulum | Kaynak, kilit ve boyut gerekir. Son okuyucu sürümü kayıtlı paketlerle ayrıca sınandı |
| 3 · Docker | Üç imaj derlendi. HTTP zinciri, gerçek rol sorgusu, servis sağlığı ve temizleme geçti | Yalnız yerel deneme. Eski DB birimi otomatik taşınmaz |
| 4 · Risk ve onarım | Kod çalıştırmadan risk incelemesi, onaylı yerel onarım, karma ZIP, Python ve npm sürüm farkı | Kaynak kodunu veya sistem servislerini otomatik değiştirmez |
| 5 · Karşılaştırma | Manuel, Docker, Devbox ve Ghost için beşer koşu | Kullanıcının son seçimiyle yerel testlerle sınırlı. Windows, macOS ve ARM doğrulanmadı |
| 6 · Sürüm hazırlığı | Git kaydı, iki temiz üretim, ayrı ajanla salt okunur inceleme, MIT ve SHA256SUMS | Dış denetim sertifikası yok. İmza atılmadı ve yayın yapılmadı |

## Beta 2 görevleri (önceki sürüm)

| Adım | Sonuç | Açık sınır |
|---|---|---|
| 1 ✓ Karma kabul | Geçici Django, PostgreSQL ve Node uygulaması, Mint ve Ubuntu üzerinde 160 test ve ek senaryolar geçti | Gymora kullanılmadı |
| 2 Kısmi | setup, onaylı fetch, çevrimdışı kurulum ve doğrulama, terminalde onay reddi geçti | İndirme için kesin adres ve boyut gerekli. Gerçek ağ sınanmadı |
| 3 Kısmi | İki Docker hedefi ve üç servisli Compose modeli doğrulandı | İmaj derleme ve servis çalıştırma açık |
| 4 ✓ Sınırlı kapsam | Hassas betik ve dosya riskleri, yerel bağımlılık onarımı, karma ZIP aktarımı ve paket sürümü farkları | Genel kod, hizmet ve sistem onarımı yok |
| 5 Kısmi | Yerel manuel, Docker ve Ghost için beşer ölçüm | Devbox, Windows, macOS ve ARM hedefleri yok |
| 6 Kısmi | Yerel Git, iki temiz üretim, MIT bildirimi, imzaya hazır SHA256SUMS | Bağımsız güvenlik incelemesi ve imza bekliyor. Yayın yapılmadı |

## F2 doğrulama kaydı

- 73 test geçti. Linux Mint 22.3 x86-64, Python 3.12.3, uv 0.13.7. Git deposu tanınmadığından revizyon bilgisi yok.
- Aynı makinedeki iki geçici kopyada önizleme, plan onayı, gerçek çevrimdışı kurulum, demo 1.0 içe aktarımı, değişikliksiz ikinci restore ve geri alma geçti. Ayrıca 1.0 → 2.0 → 1.0 ve ilk seçim öncesine dönüş test edildi.
- Hatalı paket, eksik alt bağımlılık, değişen onay girdileri, bozuk durum, değiştirilmiş ortam, iki işlem yarışı ve zaman aşımı sınandı. SIGINT ve SIGKILL denemeleri gerçek CLI işlem akışının günlük sonrası duraklatılmış kurulum adımında yapıldı. Disk alanı ve kayıt yazma hataları benzetildi.
- [F2.3](F23.md) için iki ayrı ağsız KVM misafirinde 122 testin tamamı geçti. Gerçek venv alt süreciyle SIGINT, SIGKILL, kilit yarışı, 128 MiB tmpfs üzerinde ENOSPC, kurtarma ve geri dönüş sınandı. Fiziksel güç kaybı ve ağ çağrılarının bağımsız denetimi kapsam dışı.

## P0 doğrulama kaydı

89 test geçti. Referans kapsamı, kayıp .venv, paket ekleme ve kaldırma, sürüm değişimi, değişken adı ve varlığı, servis ve port ipuçları, kısmi gözlem, CI çıktısı ve F1 özetinin korunması sınandı.

## F1.5 doğrulama kaydı

103 test geçti. Üç örnekte capture, doctor, diff, baseline, restore --dry-run ve status için değişiklik öncesi ve sonrası JSON ve çıkış kodları karşılaştırıldı. 18 sonuç aynı kaldı. Tekil kayıt filtresi, kaynak güveni, farklı hash değerleri, Node alt proje ayrımı, yerel envanter ve F2 sabitleme kararları ayrıca sınandı. Testler yerel Mint makinesinde yürütüldü.

## F2.4 doğrulama kaydı

- 122 farklı test geçti. Kısıtlı ortamda 118 test geçti. Atlanan dört HTTP testi ayrıca 127.0.0.1 izniyle geçti. Beklenen yanıt, yönlendirme, yanıt ortasında hata ve zaman aşımı sınandı.
- Eski onay, kaynak değişimi, gizli değerlerin aktarılmaması, erken çıkış, gerçek SIGINT ve etkin ortamın korunması sınandı. Üç örnekte yedi mevcut komutun JSON çıktıları ve çıkış kodları değişmedi.
- Geçici örnekte yerel restore, verify ve status çalıştı. Django kurulu olmadığında kontrolün başarısız olduğu sınandı. [Gerçek Django ve PostgreSQL testi](DJANGO_POSTGRES.md) iki geçici projede geçti. Veritabanı durduğunda hazır sonucu verilmedi, yeniden başlatma sonrası doğrulama geçti. Django ve PostgreSQL deneyi F2.3 platform koşularından ayrıdır.

## F3 ilk yerel doğrulama

- NVM Node.js 24.20.0 ve npm 11.19.0 ile 12 F3 testi ve 122 eski test geçti. Ayrı npm ve karma örneklerinde kurulum, noop, doğrulama ve npm geri alma sınandı.

## Beta 1 değerlendirmesi

- F3 kurulumunda kilitli alt bağımlılıklar ve tek bir npm bileşeni destekleniyor. Gerçek Django, PostgreSQL ve Node örneği ile olumsuz durumlar [kabul raporunda](ACCEPTANCE.md).
- F4.D yalnız seçilmiş Python dosyaları ve isteğe bağlı tek bir PostgreSQL servisiyle sınırlı. Harici veritabanı yapılandırması otomatik üretilmez. F4.R risk taraması bilinen desenleri kapsar.
- F4.2 için yalnız seçili arşivler ve lisans bildirimi denetlenir. F5.A aktarım kabulü saf Python örneğine aittir. F5.B geçmişi seçimler ile girdi ve dosya ağacı özetlerini gösterir. Paket bazında geçmiş farkı ve kullanıcı dosyalarının kopyası kapsam dışıdır.
- F5.1 yerel beta değerlendirmesidir. F5.2 dış dağıtım ayrı bir yayın kararı gerektirir. F5.C adayları [yol haritasında](ROADMAP.md) değerlendirildi.
