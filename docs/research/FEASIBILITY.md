# Ghost Environment · F0 teknik fizibilite

> Bu belge F0 karar kaydıdır. Uygulanan F1 ve F2 kapsamı ile güncel öneriler için [ürün yol haritasına](../ROADMAP.md) bakın.

20 Aralık 2026 · Şartname v0.1 · **Karar önerisi: Koşullu ilerle**

**En küçük anlamlı ürün**, bir Python projesinde sürüm çelişkisini ve eksik bağımlılıkları kanıtıyla gösteren, desteklenen dar kapsamda yeni bir ortam kurup doğrulayan yerel CLI. F1 yalnız keşif ve tanılama. F2 ilk kurulum. Şartnamedeki Python + npm MVP'si için ayrıca F3 ve temel servis kontrolleri gerekli.

[Alternatifler ve lisanslar](COMPETITORS.md) · [Deney kayıtları](POC.md) · [Destek matrisi](SUPPORT_MATRIX.md) · [Teknoloji kararı](../decisions/ADR-001.md) · [İş listesi](../../TASKS.md)

## 1. Ne kanıtlandı?

Aynı Mint 22.3 makinesinde iki farklı geçici hedefte Python 3.12.3 + uv 0.13.7 ve Node 24.20.0 + npm 11.19.0 yerel paketleri kurup beklenen sonucu verdi. Dar Python taraması seçili girdiyi JSON'a aldı, izin dışı girdileri reddetti ve hedef kurulumu bu kayıttan hazırladı. npm deneyi önceden üretilmiş kilidi kullandı. Yanlış hash, eksik paket, kilit uyuşmazlığı ve başarısız sağlık kontrolü gözlendi.

**Sınır:** Paketler deney için üretildi ve gereksinimler biliniyordu. Bu sonuç bilinmeyen bir projeyi eksiksiz keşfetmeyi, başka bir bilgisayarda çalışmayı, genel geri almayı veya hız kazancını kanıtlamıyor. Üretim CLI'si mevcut değil.

## 2. Kaynak makinede ne kaydedilmeli?

| Kanıt | Kullanım | Çelişki kararı |
|---|---|---|
| Proje tanımı, pyproject.toml, package.json, sürüm dosyaları | İstenen aralık, grup, doğrudan bağımlılık | İki zorunlu kısıt uyuşmuyorsa kullanıcıya dosya ve alanı göster |
| Ekosistem kilidi | Tam çözüm, platform, kaynak, özet | Manifest güncel değilse bloke et, otomatik yeniden çözme yapma |
| İzinli proje ortamı metaverisi | Gerçekte kurulu sürüm | Fazla paketi ayrı göster. Küresel envanteri dışa aktarma |
| README, örnek ayar ve import ipuçları | Servis, port veya eksik bildirim olasılığı | Doğrulanamayanı kullanıcıya sor, doğrudan kurma |
| Kullanıcı kararı | Gerekçeli, kapsamı belirli tercih | Orijinal dosyayı koru. Kaynak değişirse tercihi yeniden incele |

Bir gereksinim hem beyan edilmiş hem doğrulanmış olabilir. Kaynak, güven düzeyi, kapsam, platform ve doğrulama sonucunu ayrı alanlarda tut. Örneğin 3.12 isteyen bir projede 3.11 gözlenirse 3.11'i yeni gereksinim yapma.

**Dosya modeli:** ghost.toml niyeti, ghost.lock kaynak dosyaların özetlerini ve çözümün kapsamını, yerel .ghost/ işlem durumunu tutsun. Yerel ekosistem kilitlerini yeniden çözerek çift otorite oluşturma. Aynı girdi için sıralama ve serileştirme sabit olsun. Zaman ve kişisel yollar paylaşılabilir kayda girmesin. Özet değişikliği gösterir, yazara güven sağlamaz. Paylaşılan kontrol listesi yerel çalıştırma izni vermez.

## 3. Python yolunun koşulları

- [pip freeze](https://pip.pypa.io/en/stable/cli/pip_freeze/) envanterdir. [Requirements biçimi](https://pip.pypa.io/en/stable/reference/requirements-file-format/) seçenekler içerebilir. İlk kurulumda yalnız tam sürüm, tüm alt bağımlılıklar ve SHA-256 içeren doğrulanmış alt kümeyi kabul et. Ek index, URL, VCS, editable, iç içe dosya veya desteklenmeyen marker varsa engeli açıkla. Ham dosyayı doğrudan kurucuya aktarma.
- [Hazır paket ve hash politikası](https://pip.pypa.io/en/stable/topics/secure-installs/) kaynak derlemesini önlemeye yardım eder. [Uyumluluk etiketleri](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/) Python, ABI ve platform taşır. x86-64 tek başına yeterli değildir. libc, sürüm ve dış kütüphaneler denetlenmeli.
- [uv sync](https://docs.astral.sh/uv/concepts/projects/sync/) için kilidi değiştirmeme ile güncelliğini doğrulamayı ayır. --locked tercih edilmeli. Proje kurulumu ve derleme davranışı ayrıca sınanmadan uv.lock desteği ilan edilmemeli. F0'da uv pip install denendi.
- [venv](https://docs.python.org/3.12/library/venv.html) içindeki betikler mutlak yol içerebilir. Yeni ortamı son sürümlü yolunda oluştur. Sağlık kontrolünden sonra etkin referansı değiştir. Eski ortamı hemen silme. Yeni terminalden uygulamanın ve editörün hangi yorumlayıcıyı kullanacağını göster.
- [Python site](https://docs.python.org/3.12/library/site.html) başlangıçta .pth satırları çalıştırabilir. Salt okunur taramada hedef venv Python'unu başlatma. Güvenilir yorumlayıcının [izolasyon seçeneklerini](https://docs.python.org/3.12/using/cmdline.html) kullan. Paket içe aktarma ayrı onaylı kontrol olsun.

## 4. npm yolunun koşulları

[npm ci](https://docs.npmjs.com/cli/v11/commands/npm-ci/) kilit uyumsuzluğunda durur ve mevcut node_modules dizinini siler. İkinci kurulum testinde bu davranış iki kez gözlendi. Önce mevcut durumu doğrula. Kurulum gerekirse kullanıcı dizininden ayrı, Ghost'un sahip olduğu yeni çalışma alanı kullan. Node'un uygulama konumundan doğru modülleri çözebildiğini göstermeden başarılı sayma. Sadece dosyaları başka dizine kurmak yeterli kanıt sağlamaz.

- [Kilit kaydı](https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json/) sürümü, resolved, integrity ve bağlantıları denetle. Kilidi üreten seçeneklerin uyumluluğunu karşılaştır. [Proje .npmrc](https://docs.npmjs.com/cli/v11/configuring-npm/npmrc/) kaynak ve seçenekleri değiştirebilir. Kullanıcı token'larını kopyalama, otomatik yükleme yerine izinli ayarları kontrollü alanda oluştur.
- ignore-scripts kurulum betiklerini engeller. Açık npm run ve test çağrıları yine kod çalıştırır. Betik zorunluysa engeli bildir. [Node-API](https://nodejs.org/api/n-api.html) güvencesi tüm yerel eklentilere ve harici kütüphanelere genellenemez.
- [offline](https://docs.npmjs.com/cli/v11/using-npm/config/) ile prefer-offline ayrılmalı. [Önbellek](https://docs.npmjs.com/cli/v11/commands/npm-cache/) taşınabilir arşiv garantisi sağlamıyor. Eksik dosyaları indirmeden önce boyutu bilinmiyorsa bilinmiyor yaz. F0 gerçek proje indirme boyutu ölçmedi.

## 5. Linux ve PostgreSQL

[dpkg-query](https://manpages.ubuntu.com/manpages/noble/en/man1/dpkg-query.1.html) ile yalnız istenen paket için kurulu durum, sürüm ve mimari sorgulandı. Bu makinede libpq5 kurulu, postgresql üst paketi not-installed, postgresql-16 sorgusu eşleşmedi. Bu kayıt uzak, farklı sürümlü veya konteynerde çalışan bir sunucuyu dışlamaz. [apt-get simülasyonu](https://manpages.debian.org/bookworm/apt/apt-get.8.en.html) kilitleme yapmaz, izinler sonucu etkileyebilir. Sistem değişikliği ve otomatik purge ilk kapsam dışında.

| PostgreSQL yöntemi | Kazanç | Sorumluluk ve karar |
|---|---|---|
| Kullanıcının gösterdiği mevcut sunucu | Yeni kurulum yok | İlk tercih. Açık izinle bağlantı ve beklenen DB kontrolü. Başlatma, durdurma ve migration yok |
| Ayrı yerel geliştirme kümesi | Ayrı veri dizini ve port | [initdb](https://www.postgresql.org/docs/16/app-initdb.html) sahipliği, erişim, port, yükseltme ve saklama politikası gerekir. F4 deneyi |
| İsteğe bağlı konteyner | Sürüme bağlı imajla ayrılabilir | [Daemon yetkisi](https://docs.docker.com/engine/security/) ve [kalıcı volume](https://docs.docker.com/engine/storage/volumes/) yönetimi gerekir. Otomatik silme yok |

[pg_isready](https://www.postgresql.org/docs/16/app-pg-isready.html) yanlış kullanıcı veya DB adı ile bile sunucu durumunu gösterebilir. Önce değişken varlığı, sonra izinli sunucu yanıtı, ardından izinli uygulama bağlantısı ve [hedef veritabanı](https://www.postgresql.org/docs/16/functions-info.html) doğrulaması yap. Sonuçta yalnız eşleşmeyi bildir. Django import başarısı DB kontrolünün yerini tutmaz.

## 6. Güven, plan ve kurtarma

1. Tarama açık kökle sınırlı kalsın. .env, .git, kullanıcı kimlik bilgileri ve kayıt deposu token'ları dışarıda. Dosya boyutu, iç içe geçme ve sembolik bağlar sınırlandırılsın. Önizleme ağsız ve yazmasız olsun.
2. Yerel politika repo ayarlarından üstün olsun. Karar verilen program, argümanlar, çalışma dizini, ağ hedefi, süre ve etkilenecek yollar kullanıcıya gösterilsin. --yes yüksek riski geçmesin. Onaydan sonra girdi değişirse tekrar planla.
3. Kilit al, işlemi günlüğe kaydet ve yeni sahipli dizinde uygula. Shell metni çalıştırma. Süreç ortamı ve çıktısı sınırlı olsun. venv bir güvenlik sınırı değildir. Denetlenemeyen güvenilmeyen kodu engelle.
4. Plan başarısı ile kurulum başarısını ayır. Önerilen kodlar eksik gereksinim 4, izin 5, başarısız zorunlu kontrol 6, kurtarma 7, bütünlük ihlali 8. JSON'da işlem, hazır durumu, denenen ve atlanan kontroller ayrı olsun.
5. Önceki ortamı yeni doğrulanana kadar tut. Kullanıcı değişikliklerini silme. İşlem yarıda kaldıysa günlüğü, sahipliği ve diskteki gerçek durumu karşılaştır. Belirsiz sonucu otomatik tekrar etme. Günlükle referans geçişinin birlikte kurtarılması henüz denenmedi.

## 7. Karar kapısı

- **Şimdi:** Salt okunur F1 için koşullu ilerleme öneriyorum. İlk hedef önceden kurulu Python ile eksikleri açıklamak. F1 başlatılmadı.
- **Genişlet:** İki bağımsız temiz hedefte kurulum ve doğrulama, gerçek kesinti sonrası koruma ve mevcut yöntemlere karşı fayda ölçümü geçerse F2/F3 kapsamını genişlet.
- **Daralt veya dur:** Mevcut araçlar aynı faydayı verirse tanılama ile sınırla. Kullanıcı verisi korunamıyor veya çalıştırma sınırlandırılamıyorsa otomatik kurulumu açma.

Gerçek proje erişimi, ağdan paket indirme, sistem işlemleri, yayın ve lisans seçimi bu araştırmanın dışında kaldı.
