# Ghost Environment · ghost-env 0.5.0-beta.4

Linux üzerinde depoyu klonladıktan sonra başlatıcıya ve iki entegrasyon testi aracına bir kez çalıştırma izni verin.

```bash
chmod +x ghost tests/integration/devbox/bin/nix tests/integration/devbox/offline
```

[Karma proje kullanımı](docs/BETA2.md) · [Beta 4 kabulü](docs/BETA4.md)

Tanımadığınız bir projede önce `./ghost explain --project PROJE` ve `./ghost risk --project PROJE` çalıştırın. Hazır bir karma projede `./ghost setup --project PROJE --offline` ile başlayın. Bağımlılık kurulumu ve uygulama doğrulaması ayrı onay ister. İndirme yalnız fetch veya setup --download ile ayrıca onaylanır.

Bir projeyi çalıştırmadan önce gereksinimlerini inceleyin, bağımlılıkları çevrimdışı ve ayrı ortamlara kurun, uygulama sağlığını ayrıca doğrulayın.

[MIT lisansı](LICENSE) · [Kurulum ve kaldırma](docs/BETA.md) · [Görev durumu](TASKS.md) · [Sistem, risk ve Docker](docs/F4.md) · [Çevrimdışı taşıma ve geçmiş](docs/F5.md)

```bash
./ghost capture --project examples/mixed
./ghost explain --project examples/mixed --only service:PostgreSQL
./ghost risk --project examples/npm
./ghost fix --project examples/mixed --dry-run
```

Bu örneklerde kod 4 bir eksikliği veya inceleme ihtiyacını belirtir. Hiçbiri proje kodunu çalıştırmaz.

[Linux Mint 22.3 ve Ubuntu 24.04.5 x86-64](docs/F23.md) üzerinde Python 3.12.3 ve uv 0.13.7 ile sınandı. Keşif standart kütüphaneyi kullanır. Kurulum ayrıca yerel uv, venv ve doğrulanmış hazır Python paketleri gerektirir. Depo kökünde ./ghost kullanın.

## Terminal örnekleri

Ghost, PostgreSQL gereksiniminin hem Python bağımlılık listesinde hem de Django ayarlarında geçtiğini gösterir. Bu aşamada veritabanı bağlantısını sınamaz.

![Ghost explain çıktısında PostgreSQL gereksiniminin iki kaynağı](docs/screenshots/explain.png)

<details>
<summary>npm betiklerini ve düzeltme planını göster</summary>

Ghost, uygulama kodunu çalıştırmadan önce incelenmesi gereken betikleri listeler.

![Ghost risk çıktısında npm betikleri ve doğrulama için üç uyarı](docs/screenshots/risk.png)

Karma projede Django sürümü sabitlenmemiş ve npm kilit dosyası eksik. Ghost, projeyi değiştirmeden dokuz adımlık bir plan sunar.

![Ghost fix çıktısında iki kurulum engeli ve dokuz adımlık plan](docs/screenshots/fix.png)

</details>

## Beta 4 kısa kullanım

| İhtiyaç | Komut |
|---|---|
| İlk kurulumdan önce iki dilin girdilerini kontrol et | `./ghost setup --offline --dry-run` |
| Kesintiye uğramış aktarımda kalan dosyaları gör | `./ghost unpack --resume --dry-run` |
| Harici PostgreSQL ile Compose planı üret | [Ayar dosyasına](docs/F4.md) `postgresql = "external"` ekleyip `./ghost export compose --dry-run` çalıştırın |

## Node.js ve karma projeler

Yerel NVM ve desteklenen npm v3 kilidi bulunan projelerde `./ghost restore --npm --dry-run` ile başlayın. Python seçimine bağlı npm kurulumu için `restore --mixed` kullanın. Her iki akış ayrı uygulama onayı ister. [F3 örnekleri, destek sınırları ve geri alma](docs/F3.md)

## Gereksinimleri açıklama

```bash
./ghost explain --project examples/mixed --only service:PostgreSQL
./ghost explain --project examples/restore --json
```

Kaynakları, yerel gözlemleri, çelişkileri ve kurulum engellerini birlikte inceleyin. İlk örneğin genel çıkış kodu 4'tür. Django ve psycopg için F2 sabitleme bilgileri eksiktir. [Açıklama rehberi ve JSON alanları](docs/EXPLAIN.md)

## Python ortamı kurma ve geri alma

```bash
./ghost restore --project examples/restore --dry-run
./ghost restore --project examples/restore
./ghost status --project examples/restore
./ghost rollback --project examples/restore --dry-run
./ghost rollback --project examples/restore
```

Terminalde planı inceleyip `y` yazıp Enter’a basın. İptal etmek için `n` yazın veya doğrudan Enter’a basın. Onay işlem başına alınır. Örnek paket yerelde üretildi. İndirme gerekmez. Ghost etkin yorumlayıcı yolunu gösterir, kabuğu ve mevcut .venv dizinini değiştirmez. Geri alma önceki seçime döner ve dosyaları korur.

[Kurulum koşulları, JSON onayı ve kurtarma rehberi](docs/F2.md) · [Deneme paketi ve kilitli sürümü](examples/restore/requirements.txt)

## Bağımsız uygulama doğrulaması

Etkin Ghost Python ortamı ve ghost.verify.toml olan bir projede önce `./ghost verify --dry-run` ile planı inceleyin. Güvendiğiniz kodu çalıştırmak için `./ghost verify` ile ayrı onay verin. Kod kullanıcı yetkileriyle çalışır. Dosya ve ağ erişimi engellenmez.

Hazır sonucu için tüm kontroller geçmeli ve en az bir zorunlu Python fonksiyon testi veya yerel WSGI isteği başarılı olmalı. [Çalışan örnek, onay, JSON ve sınırlar](docs/VERIFY.md)

[Gerçek Django ve PostgreSQL ile uçtan uca test ve sonuçlar](docs/DJANGO_POSTGRES.md)

## Statik analiz ve ortam sapması

```bash
./ghost doctor --project examples/mixed --inspect-system --inspect-env
./ghost baseline --project examples/mixed --json
```

İlk komut proje ipuçlarına göre yerel dosya, TCP portu ve değişken adı varlığını kontrol eder. İkinci komut salt okunur bir referans üretir. `diff --baseline` ile aynı kapsamda karşılaştırın. [P0 kullanım örneği, CI çıkış kodları ve sınırlar](docs/P0.md).

## Salt okunur keşif

```bash
./ghost --help
./ghost capture --project examples/python
./ghost capture --project examples/python --dry-run --json
./ghost doctor --project examples/python
./ghost diff --project examples/python --json
```

Örnek projedeki demo-lib temsili bir pakettir. Capture iki kaynağı gösterir ve 0 döner. Doctor ve diff varsayılan olarak paket ortamına bakmadığı için unobserved ve kod 4 beklenir. Bu örnekle kurulum yapmayın.

Kendi projenizin .venv dağıtım metaverisini karşılaştırmak istediğinizde aşağıdaki yolu değiştirin.

```bash
./ghost doctor --project /path/to/project --inspect-venv
./ghost diff --project /path/to/project --inspect-venv --json
```

## Django, PostgreSQL, Node.js ve başlangıç komutları

```bash
./ghost capture --project examples/mixed
./ghost doctor --project examples/mixed
./ghost diff --project examples/mixed --json
```

[Karma örnek](examples/mixed/manage.py) yalnızca statik keşif içindir. Tam uygulama veya kurulabilir paket seti içermez. Capture kod 0 ile beyanları okur. Doctor ve diff kod 4 verir, çünkü Node.js sürümü ve veritabanı bağlantısı sınanmadı. Komut adaylarını çalıştırmayın.

| Bulgu | Aranan kanıt | Yorum |
|---|---|---|
| Django | Kökte desteklenen bağımlılık beyanı, kökte veya backend/ içinde manage.py | Yönetim girişinin içe aktarıldığı görülürse python manage.py runserver önerilir. |
| PostgreSQL | Django DATABASES içindeki sabit ENGINE veya Python/Node sürücüsü | postgresql, postgresql_psycopg2 ve PostGIS motorları beyan sayılır. Sürücü yalnız ipucudur. Dinamik DATABASES belirsiz kalır. |
| Node.js | Kökte, backend/ ve frontend/ içinde package.json, .nvmrc, .node-version ve kilit adları | engines.node ve packageManager gösterilir. Kilit içeriği okunmaz. Basit sayısal sürüm önekleri karşılaştırılır. Tam semver aralık çözümü yapılmaz. |
| Başlatma | package.json scripts içinde dev, start, serve, preview, start:dev ve Procfile web satırı | Betik gövdesi gizlenir. npm, pnpm, yarn ve bun tanınır. Yönetici belirtilmemişse npm tahmin edilir. Çelişki varsa script çağrısı önerilmez. |

Django ayarları manage.py ile aynı dizindeki settings.py, config/settings.py ve tek paket adından oluşan DJANGO_SETTINGS_MODULE için paket/settings.py ile sınırlıdır. Kod içe aktarılmaz. Python kaynak dosyası başına 64 KiB, Procfile için 16 KiB sınırı vardır. Procfile içinde yalnız önceden tanınan basit Django, Node, Gunicorn ve Uvicorn biçimleri gösterilir. Rastgele kabuk komutu, ek argüman ve birden çok web satırı belirsiz kabul edilir.

Kapsam tek proje ve sabit alt dizinlerdir. backend/ altındaki Python paketlerini ayrıca değerlendirmek için --project ile o dizini seçin. Tüm monorepo, özel ayar modülü ve dolaylı bağımlılık keşfi yapılmaz. .env okunmaz. settings.py ve package.json içerikleri statik olarak incelenir. Parola, bağlantı metni ve ham script gövdeleri rapora eklenmez.

Üç komutta da bulgu varsa JSON çıktısına discovery eklenir. findings içinde kind, detail, source ve confidence bulunur. declared açık beyan, inferred ipucu anlamındadır. commands altındaki argv ve cwd olası çağrıyı ve dizini belirtir. requires_approval daima true olur. issues keşif belirsizliklerini içerir. Python manifesti ve SHA-256 özeti bu ek alanları kapsamaz. Node projesinde boş Python manifesti görülebilir. Hiçbir adayın çalışması, güvenilirliği veya servis erişimi doğrulanmış sayılmaz.

## Keşif komutlarının okuma sınırı

- capture her zaman önizleme üretir. --dry-run açıkça belirtilebilir. --json taşınabilir manifest ve lock_preview içerir. Özet yalnız normalize edilmiş beyanları kapsar. Tam kilit, indirilebilir paket garantisi veya kaynak güveni sağlamaz. Sunulan paket adları özel olabilir, paylaşmadan önce inceleyin.
- doctor karşılaştırma ve öneri, diff karşılaştırma sunar. Keşif komutları çevrimdışı çalışır. Ağ, kurulum, uygulama testi ve proje betiği çalıştırma adımı yok.
- Geçerli dizin varsayılan köktür. Linux /proc gereklidir. Üst dizine geçiş, kök dosya sistemi, HOME olarak belirtilen dizin, bazı özel dizinler ve sembolik bağlantılar reddedilir. Normal proje girdisi başına 256 KiB, 4096 bağımlılık, dizin başına 8192 kayıt sınırı vardır.
- Kök düzeyinde .python-version, pyproject.toml içindeki project.requires-python ve project.dependencies, requirements.txt, requirements-dev.txt ve requirements-test.txt incelenir. Üç kapsam birlikte değerlendirilir. ghost.toml için yalnız schema_version=1 tanınır. Ek alanlar ve varlığı tespit edilen diğer kilitler doğrulanmamış sayılır.
- Sayısal sürümlerde ==, >=, <=, >, < ve virgülle birleştirilen koşullar desteklenir. .python-version içindeki 3.12 ifadesi 3.12.x serisidir. Tek satırdaki SHA-256 beyanları okunur, paket dosyası doğrulanmaz. Koşullu bağımlılıklar, extras, doğrudan URL, devam satırları, karmaşık sürümler ve dinamik tanımlar kısmi rapor üretir.
- Varsayılan Python gözlemi başlatıcının yorumlayıcısıdır. --inspect-venv doctor, diff, baseline ve explain ile geçerlidir. .venv/pyvenv.cfg ve .venv/lib/pythonX.Y/site-packages/*.dist-info/METADATA okunur. En fazla 1024 dağıtım, metaveri başına 1 MiB ve toplam 16 MiB. Gizli ayarlar, .env, setup.py ve sanal ortam programları yüklenmez. Eksik veya farklı dizilimdeki .venv için kod 2 döner.

| Çıktı | Anlam |
|---|---|
| match / mismatch | Gözlenen sürüm beyanlarla uyumlu / uyumsuz |
| conflict | Kaynaklardaki desteklenen sürüm koşulları çelişiyor |
| missing / unobserved | İncelenen yerel envanterde kayıt yok / envanter okunmadı |
| unresolved | Yetersiz veya desteklenmeyen kanıt |
| undeclared | Bildirilmemiş kayıt, alt bağımlılık olabilir |
| unspecified | Python sürüm koşulu yok |

Çıkış kodları 0 istenen kapsamda rapor tamamlandı, 2 geçersiz girdi veya erişim sorunu, 4 eksik gözlem, çelişki veya belirsizlik. Keşif raporları uygulamanın çalıştığını kanıtlamaz. Docker çıktıları ayrı onaylıdır. Sistem servisleri otomatik yönetilmez. F2 komutlarının ek çıkış kodları kurulum rehberinde açıklanıyor.

## Testler ve kararlar

```bash
PYTHONPATH=src /usr/bin/python3 -BS -m unittest discover -s tests -v
```

[Ürün yol haritası](docs/ROADMAP.md) · [Görevler](TASKS.md) · [F0 araştırması](docs/research/FEASIBILITY.md) · [Keşif ve Docker önerisi](docs/research/DISCOVERY_AND_DOCKER.md) · [Teknoloji seçimi](docs/decisions/ADR-001.md)
