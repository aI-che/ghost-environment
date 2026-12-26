# F2.4 · Bağımsız uygulama doğrulaması

`ghost verify` seçili Ghost Python ortamında tanımladığınız kontrolleri bir kez çalıştırır. Kurulum ve doğrulama için ayrı onay gerekir. `restore` veya `status` çıktısındaki `verified` yalnız bağımlılıkları kapsar. Doğrulama raporu o çalıştırmaya aittir. Ghost bu sonucu kalıcı olarak saklamaz ve etkin ortamı değiştirmez.

## Geçici bir örnek deneyin

Depo kökünde çalıştırın. [Deneme kodu](examples/verify/smoke.py) yerel demo paketinin sürümünü kontrol eder. [Kontrol planı](examples/verify/ghost.verify.toml) ayrıca paketin yüklenebildiğini sınar.

```bash
proje=$(mktemp -d)
cp -R examples/restore/wheelhouse examples/restore/requirements.txt "$proje/"
cp docs/examples/verify/{ghost.verify.toml,smoke.py} "$proje/"
./ghost restore --project "$proje"
./ghost verify --project "$proje" --dry-run
./ghost verify --project "$proje"
./ghost status --project "$proje"
```

Terminalde her iki planı ayrı ayrı inceleyin ve uygun bulursanız `y` yazıp Enter’a basın. İptal etmek için `n` yazın veya doğrudan Enter’a basın. Örnek dizin inceleme için kalır. JSON kullanımında `verify --dry-run --json` ile planı okuyun. İncelediğiniz tam `plan_id` değerini `verify --approve PLAN_ID --json` ile verin. Onayı otomatik olarak yeni bir plana taşımayın. Kaynak, kontrol tanımı, etkin ortam veya kurulum girdileri değişirse planı yeniden inceleyin.

## Kontrol tanımları

Proje kökündeki `ghost.verify.toml` dosyasına `schema_version = 1` ve gerekirse `files` ekleyin. Ardından her kontrolü ayrı bir `[[health_checks]]` tablosuna yazın. Her kayıtta benzersiz `id` ve `type` zorunludur. Varsayılanlar `enabled=true`, `required=true` ve `timeout=5` saniyedir. En fazla 16 kontrol, her biri 1–30 saniye, etkin kontrollerin toplamı en fazla 120 saniye olabilir.

| Tür | Alan | Başarı koşulu |
|---|---|---|
| env_present | name | Ghost sürecinde ad tanımlı. Boş değer de sayılır. |
| python_import | module | Modül yüklenir. |
| django_check | settings | Django başlatılır ve sistem kontrolleri tamamlanır. Ghost migration çağırmaz. |
| python_smoke | module, function | Parametresiz eşzamanlı fonksiyon tam olarak True döndürür. Varsayılan fonksiyon check. |
| wsgi_http | module, function, path, status | WSGI uygulaması tek GET isteğini tamamlar ve beklenen 2xx kodunu döndürür. Varsayılanlar application, /health ve 200. |

Bir WSGI uygulaması için örnek yapılandırma aşağıdadır. `app.py` içinde `application` çağrılabilir nesnesi bulunmalıdır.

```toml
schema_version = 1
files = ["app.py"]

[[health_checks]]
id = "health"
type = "wsgi_http"
module = "app"
path = "/health"
status = 200
timeout = 5
```

Ghost yalnızca 127.0.0.1 üzerinde geçici bir TCP bağlantısı kurar. Dinleme soketini kapatıp bağlantının sunucu ucunu kendi test sürecine verir. Çalışan başka bir sunucuya istek göndermez. Yönlendirme izlemez. Başlıklar dahil en fazla 64 KiB yanıt kabul eder. Yanıt gövdesini raporlamaz. Bu ölçüm üretim sunucusunu, harici servislerin kimliğini veya uygulamanın sürekli çalışmasını sınamaz.

## Sonucu yorumlama

**CI için onaylı çalıştırmada hem çıkış kodu 0 hem de `ready=true` arayın.** Bunun için en az bir zorunlu python_smoke veya wsgi_http başarılı olmalı ve tüm kontroller geçmelidir. Devre dışı bırakılan, atlanan veya başarısız isteğe bağlı bir kontrol bile hazır sonucunu engeller. Zorunlu hata kalan kontrolleri durdurur. İsteğe bağlı hatadan sonra diğer kontroller sürer. Testin kapsamını seçtiğiniz fonksiyon veya uç nokta belirler.

| Kod | Anlam |
|---|---|
| 0 | Önizleme tamamlandı (ready=false) veya onaylı kontroller geçti |
| 2 | Geçersiz girdi veya seçenek |
| 4 | Eksik kapsam, etkin ortam yok veya kontrol engellendi |
| 5 | Onay bekleniyor |
| 6 | Zorunlu kontrol başarısız oldu veya süre doldu |
| 7 | Kesinti, kilit veya kurtarma ihtiyacı |
| 8 | Plan, kaynak veya ortam bütünlüğü uyuşmazlığı |

## Güven sınırı

- Sadece güvendiğiniz paketleri ve kodu çalıştırın. **İşletim sistemi düzeyinde yalıtım yoktur.** Uygulama kullanıcı yetkileriyle dosyalara ve ağa erişebilir. Geçici dizin bu erişimi engellemez. `--offline` bu komutta reddedilir. JSON içindeki `network` Ghost'un kendi bağlantısını belirtir.
- Önizleme proje kodunu çalıştırmaz. Onaylı işlemde Ghost ayrı bir geçici dizine en fazla 128 adet açıkça listelenmiş UTF-8 Python dosyası kopyalar. Dosya başına 256 KiB, toplam 2 MiB sınırı vardır. Bağlantılar, .env dosyaları ve serbest kabuk komutları desteklenmez.
- Her Python kontrolü seçili yorumlayıcıyla `-IB` kullanır. HOME ve TMPDIR geçici dizindir. PATH sabittir. Üst sürecin ortam değerleri aktarılmaz. Django ayar modülü ayrıca tanımlanır. Uygulama çıktısı ve istisna metni rapora alınmaz. Kod içine gömülü sırları kendiniz inceleyin.
- Linux üzerinde Ghost kendi test süreç grubunu sonlandırır ve geçici dizini temizler. Ayrı bir oturum açan süreçler, dış sistemlerdeki etkiler ve zorla kapatılan Ghost sürecinin geride bırakabileceği kaynaklar bu garantinin dışındadır. Ghost uygulama verisini geri almaz.
