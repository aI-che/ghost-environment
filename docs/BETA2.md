# Ghost Environment 0.5.0-beta.4 · Karma proje kullanımı

[Kurulum](BETA.md) · [Ölçüm](acceptance/comparison-beta4.json) · [Yerel sürüm kaydı](BETA4.md)

## Karma projeyi hazırlama

```bash
./ghost setup --project PROJE --offline --dry-run
./ghost setup --project PROJE --offline
```

Proje kökünde sabit [Python gereksinimleri](F2.md), [ghost.verify.toml](VERIFY.md), tek bir [npm bileşeni](F3.md) ve bileşenin yanında ghost.check.cjs gerekir. Depodaki examples/mixed yalnız keşif örneğidir. Kurulum örneğini geçici dizinde üretmek için depo kökünde aşağıdaki komutları kullanabilirsiniz.

```bash
proje=$(mktemp -d)
cp -R examples/restore/requirements.txt examples/restore/wheelhouse "$proje/"
cp docs/examples/verify/{ghost.verify.toml,smoke.py} "$proje/"
cp -R examples/npm "$proje/frontend"
./ghost setup --offline --project "$proje"
```

- Python kurulumu gerekiyorsa ilk onay öncesi npm kilidi, arşivler ve çalışma ortamı incelenir. setup ayrıca iki dildeki kontrol dosyalarını okur. Bozuk paket, eksik kontrol veya herkesin yazabildiği kritik bir girdi varsa adım durur. --json çıktısında preflight alanı riskleri ve ilgili özetleri gösterir. Bu veriler değişirse yeniden önizleme gerekir.
- Terminalde tek çağrı Python, npm ve karma kontrol sırasını izler. Her değişiklik ve uygulama testi ayrı bir `y` yanıtı gerektirir. Aynı bağımlılıklar tekrar kurulmaz. Sonuç yalnız zorunlu kontroller geçerse hazır olur.
- --dry-run sırayı ve uygulanabilir ilk adımı gösterir. Sonraki planlar önceki seçime bağlıdır. --json ile kod 5 alındığında üst düzey plan_id değerini aynı komuta --approve ile verin. Her onay tek adımı kapsar. Bir sonraki adım yeni bir kimlik döndürür. Değişen planda eski onay reddedilir.
- --offline paket edinimini kapatır. Doğrulama kullanıcı kodunu çalıştırır ve ağ erişimini sınırlamaz. Güvenilmeyen projelerde onay vermeyin. Yalnız bağımlılık kurulumu için fix --repair kullanın.
- İptalde tamamlanmış adımlar korunur. Gerekirse status ve status --npm ile inceleyin. Yalnız bu koşuda değişen seçimleri önce rollback --npm ardından rollback ile geri alın. Yarım işlemde ilgili recover önizlemesini kullanın. İşlemler tek bir atomik işlem oluşturmaz.

## Eksik paketleri edinme

Varsayılan yol çevrimdışıdır. Karma projenin kökünde ghost.fetch.toml ile eksik dosyaların kesin boyutlarını ve adreslerini belirtin. Aşağıdaki alanlar şablondur. Güvenilir kaynaktan gerçek adresleri ve bayt sayılarını doğrulayın.

```toml
[[downloads]]
file = "demo-1.0-py3-none-any.whl"
url = "https://files.pythonhosted.org/packages/aa/bb/BURAYA_60_ONALTILIK_KARAKTER/demo-1.0-py3-none-any.whl"
size = 1234

[[downloads]]
file = "demo-1.0.0.tgz"
url = "https://registry.npmjs.org/demo/-/demo-1.0.0.tgz"
size = 2345
```

```bash
./ghost fetch --dry-run --json
./ghost fetch
./ghost setup --download
```

fetch yalnız paket edinir. setup --download eksik paket planını kurulumun başına ekler. --offline ile birlikte kullanılamaz. Gerekli adres ya da boyut bilinmiyorsa otomatik arama yoktur. Python adı küçük harfli, tireleri alt çizgiye dönüştürülmüş saf wheel gerektirir. SHA-256 requirements kaydından gelir. npm için v3 kilidindeki registry adresi ve SHA-512 gerekir. file: bağımlılıkları uzak adrese çevrilmez.

Onay öncesinde istek yapılmaz. Mevcut dosya bozuksa üzerine yazılmaz. Adres yönlendirmeleri, boyutu belirsiz ve aktarım sırasında sıkıştırılmış yanıtlar reddedilir. Dosya sınırı 32 MiB, toplam 128 MiB, en fazla 128 indirme kaydı. Tüm içerikler bellekte doğrulandıktan sonra yeni dosyalar oluşturulur. Disk hatasında kısmi dosyaları elle inceleyin. İstekler paket adını ve adresinizi ilgili sunucuya açıklar. İlk HTTPS denemesinde iki gerçek paket alındı. Beta 3 okuma döngüsü bu dosyalarla çevrimdışı sınandı. İndirme adımı boş alanı denetler ve veri aktarımı boyunca toplam 120 saniyelik bütçeyi kontrol eder. DNS ve yanıt başlıklarında kesin bir bitiş garantisi yoktur.

## Risk, düzeltme ve farklar

```bash
./ghost risk --json
./ghost fix --dry-run
./ghost fix --repair --dry-run
./ghost fix --repair
./ghost history --json
./ghost snapshot --to ONCEKI_KIMLIK --json
./ghost snapshot --npm --to ONCEKI_NPM_KIMLIGI --json
```

Risk raporu ayrı indirme, Docker bağlamı, bilinen girdilerde sembolik bağ veya herkese yazılabilir dosya, alt bileşende özel ayar ve betiklerde hassas komut ipuçlarını bildirir. Değer ve betik gövdelerini raporlamaz. Sezgisel uyarılar bütün saldırıları kapsamaz. fix --repair sadece kilitli yerel bağımlılıkları mevcut kurulum kurallarıyla hazırlar. Kaynaklara, sistem servislerine veya veritabanına müdahale etmez. Bozuk ortam ve eksik arşivler otomatik değiştirilmez. Uygulama çalıştırılmaz.

snapshot --to aynı geçmişteki eski seçimden etkin seçime eklenen, kaldırılan veya sürümü değişen paketleri gösterir. Python dağıtım adları ve npm kurulum yolları kullanılır. Her iki ağaç doğrulanır. Aynı sürümde içerik farkı paket listesinde gösterilmez. [Çevrimdışı aktarım](F5.md) aynı arşive hem wheel hem npm dosyalarını alır. Kaynakları, doğrulama dosyalarını ve kilitleri ayrıca taşıyın.

## Karma Docker çıktısı

[F4 örneğinin](F4.md) kök ayarlarında health belirtin. Ardından ghost.export.toml sonuna ekleyin.

```toml
[node]
entry = "server.cjs"
files = ["server.cjs"]
port = 3000
health = "/health"
```

Node bileşen kökünde en fazla 32 açıkça seçilmiş cjs veya mjs dosyası desteklenir. Uygulama PORT üzerinde dinlemeli ve Python servisine API_URL üzerinden erişmelidir. İki port farklı olmalıdır. export dockerfile iki hedef üretir. Derlerken --target app veya --target frontend seçin. export compose --dry-run yapılandırmayı gösterir. export compose onayla ghost-container oluşturur. PostgreSQL için kök ayarlarında postgresql=true ve keşif kanıtı gerekir. Hazırlık sırası db → app → frontend. Node aşaması yerel arşivleri ve yeniden üretilen kilidi kullanır. npm betikleri kapalıdır. Temel imajların bulunması ve sistem kütüphanelerinin uygunluğu kullanıcıya bağlıdır. Üretilen model Compose tarafından kabul edildi. Üç imajın derlenmesi ve servislerin birlikte çalışması geçici örnekte geçti. [Veritabanı sırları ve geçiş sınırları](F4.md)
