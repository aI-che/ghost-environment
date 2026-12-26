# Otomatik ortam keşfi ve Docker çıktıları · Etki analizi

**Docker çıktıları öneri aşamasında.** [Güncel yol haritası](../ROADMAP.md) esas alınır. F1 keşfi genişletildi ve F2 yerel Python kurulumu uygulandı. Aynı doğrulanmış keşif bilgisinden Dockerfile ve Compose önizlemeleri üretmeyi ayrı yetenek olarak ele al. Docker'ın kurulu olması hiçbir yerel komutun önkoşulu olmasın.

## Kullanıcının kazanacağı şey

Bir geliştirici mevcut Django projesini açtığında ilk ekran şu soruları cevaplamalı. Proje ne istiyor? Bu bilgisayarda ne gözleniyor? Hangileri çelişiyor? Hangi bilgi eksik? Hangi kararı verirsem yerel veya konteyner hedefinde ilerleyebilirim?

Örneğin bir projede Python 3.12, Django ve psycopg beyan edilmiş olsun. Django bir web uygulaması ipucudur. psycopg PostgreSQL kullanımı olasılığını yükseltir. Bu ikisi uygulamanın başlangıç komutunu, veritabanı sürümünü, adresini ya da yeni bir sunucu gereksinimini kanıtlamaz. Ghost, mevcut harici DB ile yeni geliştirme servisi arasında seçim istemeli. Var olan çalışan DB'yi yeniden oluşturmamalı.

## Rakiplere karşı yeniden değerlendirme

| Mevcut çözüm | Hangi durumda yeterli? | Ghost için ölçülebilir fırsat |
|---|---|---|
| [Docker init](https://docs.docker.com/reference/cli/docker/init/) | Dil ve proje sorularıyla Dockerfile, compose.yaml, .dockerignore ve başlangıç belgesi hazırlamak. | Hedefe geçmeden önce çelişen gereksinimleri satır bazında açıklamak. Mevcut Docker dosyalarına yazmadan fark göstermek. |
| [Nix geliştirme kabuğu](https://nix.dev/tutorials/first-steps/declarative-shell) ve [flake kilidi](https://nix.dev/concepts/flakes) | Ekip paketlerini tanımlayıp Nix girdilerini sabitlemek istiyor. | Eksik belgeli projede hangi araç ve sürümlerin neden gerektiğini ortaya çıkarmak. Nix tanımlıysa yürütmeden varlığını bildir, yerel çözümü zorunlu kılma. |
| [Devbox](https://www.jetify.com/docs/devbox/quickstart) ve [Dockerfile üretimi](https://www.jetify.com/docs/devbox/cli-reference/devbox-generate-dockerfile) | Proje paketleri tanımlı ve Devbox kabuğunun Docker karşılığı isteniyor. | Kaynak ortam ile tanım arasındaki açıklanmamış farkları, servisleri ve hedefe göre engelleri göstermek. Dockerfile üretiminin tek başına ayrıştırıcı değeri düşük. |
| [Railpack](https://railpack.com/changelog/) | Desteklenen projelerde framework ve başlangıç komutu algılama. | Tahmini komutların neden önerildiğini açıklamak, kaynak ile yerel hedefi karşılaştırmak. |

Keşfin kendisi de başka araçlarda bulunuyor. Ürün iddiasını **kanıtlı keşif, açık belirsizlik ve aynı girdiden karşılaştırılabilir yerel/konteyner planları** çevresinde test et. Rakiplerle uygulamalı başarı karşılaştırması henüz yapılmadı.

## Keşif öncelikleri

| Kanıt | İlk F1 araştırması | Önerilen ek davranış |
|---|---|---|
| .python-version, pyproject, requirements | Dar sürüm alt kümesi, dosya ve kapsam | Aralık, kilit ve kurulu sürüm çelişkilerini ayrı nedenlerle göster |
| .venv | Açık seçenekle dağıtım metaverisi | Fazla paketleri gereksinim yapmadan kaynağını araştır |
| manage.py, asgi.py, wsgi.py | İncelenmiyor | Sabit dosya adlarıyla aday framework ve giriş noktası. Kod çalıştırma yok |
| package.json, package-lock.json | İncelenmiyor | F3'te Node aracı, bağımsız frontend ve yalnız derleme ihtiyacını ayır |
| Ayar ve servis ipuçları | İncelenmiyor | Yalnız izinli adlar. Sır değerleri, .env ve kullanıcı DB'si kapsam dışı |
| Dockerfile, Compose, devbox.json, flake.nix | İncelenmiyor | Önce varlık ve çakışma uyarısı. Var olan dosyayı otomatik yürütme veya değiştirme yok |

Her bulgu için kaynak, konum, kapsam, beyan/gözlem/tahmin, doğrulama, hedefe etkisi ve varsa kullanıcı kararı tutulmalı. Yerel yolları ve gözlenen sürümü taşınabilir gereksinime dönüştürme. Belirsiz alan yalnız kendisine bağlı hedefi engellesin. Örneğin Docker imajı seçilmemiş olması yerel venv hazırlığını engellememeli.

## Mimari etkisi

İlk araştırmadan sonra restore, status, rollback ve recover eklendi. [F2 yolu](../F2.md) ve mevcut keşif sözleşmesi korunmalı. Aşağıdaki Docker önerileri uygulanmadı.

| Nokta | Değişiklik önerisi | Risk ve koruma |
|---|---|---|
| scan.py ve requirements.py | Mevcut izin listesini ayrı, sınırlandırılmış algılayıcılarla genişlet | Orta. Tarama maliyeti ve sır sızıntısı. Tüm depoyu tarama, alt proje seçimini açık tut |
| inventory.py | Gözlem girdisi olarak kalsın | Düşük. Yerel paketleri Docker imajına taşımama |
| report.py | Bugünkü manifesti salt okunur girdi olarak kullan. Yeni servis ve komut bilgisi gerekiyorsa sürümlü ayrı model öner | Yüksek. Mevcut JSON ve özet sözleşmesini sessizce değiştirme. Eski örneğe regresyon testi |
| Yerel restore | F2 plan, politika, venv, günlük ve doğrulama yolunu tut | Docker bağımlılığı ekleme. Docker bulunmayan sistemde test et |
| Olası Docker çıktıları | Aynı onaylı modelden bağımsız, önce bellekte metin üreten iki çıktı | Dockerfile orta, Compose yüksek. Dosya yazımı, build, pull ve up ayrı izinler |
| CLI | Olası export dockerfile ve export compose komutları | Öneri düzeyinde. F1 komutları aynı kalmalı. Çıktı üretimi başarısını kurulum başarısı sayma |

İlk prototip için mevcut çekirdeği yeniden düzenleme. Önce sabit, onaylanmış örnek veriden çıktı dene. Veri eksiklerini ölçtükten sonra model değişikliğini ayrıca kararlaştır. Çıktı katmanını devre dışı bırakmak yerel kurulumu etkilememeli.

## Hangi koşullarda üretilebilir?

**Dockerfile:** Hedef Python imajı, işletim sistemi ve mimari, paket kaynağı ve kilidi, seçili kaynak dosyalar, çalışma dizini ve başlangıç komutu bilinmeli. Yerel Python yama sürümünden birebir imaj etiketi uydurma. Kütüphane projesinde web sunucusu varsayma. [CMD argüman dizisi](https://docs.docker.com/reference/dockerfile/) ve doğrulanmış sabit şablonlar tercih edilmeli. Repo metnini shell komutuna birleştirme. İlk deneme saf Python ile sınırlı. Native paket, özel registry ve çok aşamalı Node derlemesi ayrı araştırma.

**Derleme kapsamı:** [Docker build context](https://docs.docker.com/build/concepts/context/) için açık dosya listesi ve .dockerignore önizlemesi birlikte önerilmeli. .env, .git, .venv, .ghost, kimlik bilgileri ve DB dökümleri aktarılmamalı. Kontrolsüz COPY kullanma. [Derleme sırları](https://docs.docker.com/build/building/secrets/) ARG veya ENV içine yazılmamalı. F1 bu garantileri henüz vermiyor.

**Compose:** Tek servis için ek dosya gerekip gerekmediğini sor. Birden fazla servis için isim, imaj, port, bağımlılık grafiği, veri sahipliği, ağ ve [sır referansları](https://docs.docker.com/compose/how-tos/use-secrets/) açık olmalı. Veritabanı portunu varsayılan olarak dışarı açma. Gerekli uygulama portlarını yerel arabirimle sınırla. [service_healthy](https://docs.docker.com/compose/how-tos/startup-order/) servis hazırlığına yardımcı olur, doğru uygulama bağlantısını ayrıca doğrula. Otomatik migration veya volume silme yok.

**Mevcut dosyalar:** Dockerfile, compose.yaml ve eşdeğer adlar varsa çakışmayı göster. Otomatik birleştirme yapma. İlk aşamada yalnız önizleme. Daha sonra kullanıcı seçerse yeni dosyaya yazma ve açık fark gösterimi. Üretilen metin derlenmiş imaj veya çalışan servis kanıtı sayılmamalı.

## Yerel doğrulama deneyi

Docker CLI 29.10.2, Compose v5.8.1 ve Nix 2.35.2 sürüm bilgisi okundu. Devbox PATH üzerinde bulunamadı. Geçici HOME, boş Docker ayar dizini, kullanılmayan yerel daemon soketi, varsayılan .env yüklemesi kapalı, yalnız sentetik stdin verisi kullanıldı. Docker imajı çekilmedi, build, up ve Nix değerlendirmesi yapılmadı.

Örnek app hizmetinde yerel 8000 portu ve db için service_healthy bağı vardı. db örneğinde postgres:16 ve pg_isready yer aldı. Negatif örnekte db silindi. Sadece model tutarlılığı denendi. Gerçek kimlik bilgileri ve çalıştırılabilir Dockerfile yoktu.

| docker compose -p ghostprobe -f - config --quiet ek seçenekleri | Geçerli örnek kodu | Eksik db kodu |
|---|---:|---:|
| Yok | 0 | 1 |
| --no-interpolate | 0 | 0 |
| --no-env-resolution --no-path-resolution | 0 | 1 |
| Üç seçenek birlikte | 0 | 0 |

Bu sürümde [config](https://docs.docker.com/reference/cli/docker/compose/config/) için --no-interpolate açıkken eksik servis kaçtı. Ghost kendi servis grafiğinde eksik düğüm, döngü ve geçersiz port kontrolü yapmalı. Ardından yalnız üretilen güvenilir örneği temiz ortamda kontrollü değişkenlerle ikinci kez doğrulamalı. Kullanıcının Compose dosyalarını statik keşif sırasında CLI'ye aktarma.

## Önerilen karar sırası

1. F1 çıktısını koru. Önce otomatik keşif kalitesini ölç. Basit Python, Django + harici DB, Django + yerel DB, yalnız kütüphane, çelişkili sürüm ve eski Docker dosyası olan altı örneği elle etiketle.
2. F2 yerel restore planını koru. Docker gerektirmeyen hedefte bağımsız kabul testi kullan.
3. Ayrı onayla tek Python uygulaması için yazmasız Dockerfile ve bağlam önizlemesi dene. Başlangıç komutu eksikse çalıştırılabilir çıktı iddiasında bulunma.
4. Sonra App + PostgreSQL Compose deneyi yap. Harici DB seçildiğinde yeni DB hizmeti üretilmediğini test et.
5. Başarıyı kaç doğru gereksinim bulunduğu, yanlış öneri sayısı, elle düzeltme süresi, açıklanamayan alanlar ve mevcut dosya değişimiyle ölç. İzin dışı yazma, sır sızıntısı ve yanlış hazır sonucu için kabul eşiği sıfır. Rakiplerden anlamlı fayda sağlanmazsa üretimi ertele, keşif raporunu koru.
