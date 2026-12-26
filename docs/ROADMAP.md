# Ghost Environment · Ürün yol haritası

**Hedef:** Geliştirici, tanımadığı bir projeyi temiz bir makinede mümkün olduğunca az elle müdahaleyle güvenle çalıştırabilsin. İlk adım otomatik keşif. Her öneri için kaynak, belirsizlik ve gerekli izin görünür olmalı. Yerel kurulum bağımsız kalır. Docker isteğe bağlı bir çıktı yoludur.

[Görevler ve kabul ölçütleri](../TASKS.md) · [Bugünkü Python kurulumu](F2.md) · [Docker araştırması](research/DISCOVERY_AND_DOCKER.md)

## Bugünkü durum

| Alan | Uygulandı | Doğrulandı | Açık veya önerilen |
|---|---|---|---|
| F1 keşif | Python beyanları ve izinli .venv metaverisi, sınırlı Django, PostgreSQL, Node.js ve başlangıç ipuçları | Yerel örneklerde dosya sınırı, sır örnekleri, çelişki ve komutların çalıştırılmaması | Genişletilmiş P0 kapsamı aşağıda. Tam dil ve servis kapsamı açık. |
| [P0 statik analiz ve sapma](P0.md) | Sınırlı import ve port ipuçları, sistem dosyası ve değişken adı kontrolü, referans ve CI fark raporu | Yerel CLI örnekleri ve geçici envanter testleri | Canlı servis kimliği, tam JS analizi, ABI uyumu ve F2 yönetilen ortam envanteri |
| [F1.5 ortak gereksinim modeli](EXPLAIN.md) | Sürümlü explain raporu, bildirim ve gözlem ayrımı, kaynağa bağlı gerekçeler ve hedef etkisi | 103 test ve 18 geriye dönük çıktı karşılaştırması | Dışa aktarma |
| F2 yerel kurulum | Hash ile sabitlenmiş yerel saf Python wheel kurulumu, plan onayı, kontrol, durum, geri dönüş ve kurtarma | [Temiz Mint 22.3 ve Ubuntu 24.04.5](F23.md) üzerinde ayrı ayrı 122 test ve kesinti senaryoları geçti | Güç kaybı ve ağ çağrılarının denetimi |
| [F2.4 uygulama doğrulaması](VERIFY.md) | Ayrı plan onayı, değişken adı, import, Django kontrolü, Python fonksiyonu ve WSGI isteği | [Django ve PostgreSQL](DJANGO_POSTGRES.md), HTTP, kesinti ve hatada seçim koruması | Harici servisler |
| [F3 npm ve karma projeler](F3.md) | NVM, sınırlı iç içe npm ağacı, ayrı seçim ve karma kontrol | [Platform testleri](BETA4.md) | Workspaces, peer ve optional bağımlılıklar |
| [F4 servis ve çıktı](F4.md) | PostgreSQL soketi, sistem gözlemi, risk, teşhis, Dockerfile ve Compose | Üç servisli Docker ve ikinci uygulamada harici PostgreSQL | Örnek dışındaki imajlar ve diğer servislerin kimlik kontrolü |
| [F5 yerel beta](BETA.md) | [Paket aktarımı ve geçmiş](F5.md), MIT zipapp | Kurulum, kaldırma, karma aktarım, kısmi aktarım kurtarma ve geri dönüş | İmzalı dış yayın ve diğer platformlar |

## Öncelik ve bağımlılık sırası

P ürün önceliği, F teslim aşamasıdır. Bir aşamada sonraki öncelikten bir önerinin bulunması, temel kabulün o özelliğe bağlı olduğu anlamına gelmez. P0 açıkları önce ele alınır. F3 için F2.3 platform önkoşulu karşılandı.

| Sıra | Aşama | Beklenen kullanıcı sonucu |
|---|---|---|
| P0.1 Keşif | F1, F3, F4 | Dosyalar ve statik import ipuçları, izinli envanter, sistem kütüphaneleri, servisler, portlar, başlangıç adayları ve gerekli değişken adları otomatik bulunur. |
| P0.2 Açıklama | F1–F4 | Gereksinimin nereden geldiği, güven düzeyi, çelişkiler ve bilinmeyenler görünür. Kullanıcı yalnız sonucu değiştiren kararları verir. |
| P0.3 Fark ve sapma | F1–F4 | İstenen, gözlenen ve son onaylanan durum karşılaştırılır. CI makinece okunabilir fark ve çıkış kodu alır. |
| P0.4 Yerel kurulum | F2–F4 | Python ve ardından npm için yalnız onaylı işlemler yürür. Zorunlu uygulama kontrolü ayrı izinle geçmeden hazır sonucu verilmez. |
| P1.1 Dockerfile | F3 | Aynı keşiften Dockerfile ve .dockerignore önizlemesi alınır. |
| P1.2 Compose | F4 | Onaylı servisler, bağımlılık sırası, portlar ve sağlık kontrolleri gösterilir. |
| P1.3 Teşhis | F4 | Önerilen `ghost fix --dry-run` neden, çözüm, etki, izin ve geri alma sınırını gösterir. |
| P1.4 Risk raporu | F4 | Betik, dış kaynak, yetki, sır ve bütünlük riskleri tek raporda toplanır. P0 güvenlik engelleri ilk günden uygulanır. |
| P2.1 Taşınabilir paket | F4–F5 | Lisans ve platform uyumu kanıtlanan paketler başka hedefe ağsız taşınır. Mevcut yerel wheel dizini bu garantiyi sağlamaz. |
| P2.2 Geçmiş ve snapshot | F5 | Yönetilen sürümler karşılaştırılır ve seçili sağlam kayda dönülür. Mevcut son sürüme dönüş korunur. |
| P3 Diğer çıktılar ve arayüz | F5 sonrası değerlendirme | Talep ve bakım maliyeti ölçülür. Yeni çıktılar veya masaüstü ancak kanıtlanmış ihtiyaca göre seçilir. |

**Örnek karar:** psycopg bulunduğunda olası PostgreSQL gereksinimini göster. Django ayarındaki ENGINE daha güçlü kanıt sağlar. Bu bilgiler sürüm, açık port veya yeni yerel sunucu gerektiğini kanıtlamaz. Harici DB doğrulanırsa Compose'a ikinci bir DB ekleme. Eksik imaj seçimi yalnız Docker çıktısını engellesin.

## Mimari etki analizi ve öneri

**Uygulanan karar.** [Ortak model](EXPLAIN.md) bellekte oluşturulur. Python beyanları, izinli gözlemler ve hedefe özel kararlar ayrı tutulur. Python ve npm kurulumları kendi doğrulanmış bildirimlerini kullanır. Yeni explain çıktısı mevcut JSON sözleşmelerini değiştirmez. Aşağıdaki koruma ölçütleri sonraki geliştirmelerde de geçerlidir.

| Mevcut modül | Yeniden kullanım ve olası değişiklik | Risk ve koruyucu test |
|---|---|---|
| scan.py, discovery.py, node.py | Sınırlı dosya okumalarını ve mevcut algılayıcıları koru. Statik import, ayar adı ve port kanıtı ekle. | Yanlış eşleme, sır sızıntısı, aşırı tarama. Sahte sır ve yanıltıcı importlarla test et. Ağ ve süreç başlatma varsayılan kapalı. |
| requirements.py, inventory.py | Beyan ve gözlemleri ayrı kayıtlar olarak ortak görünüme aktar. | Fazla paket alt bağımlılık olabilir. Otomatik ekleme veya silme olmasın. Eksik erişim bilinmiyor kalsın. |
| report.py, cli.py | Mevcut JSON ve Python özetini koru. Sürümlü fark raporu ve hedefe özel engeller ekle. | Eski tüketiciler bozulabilir. Sabit F1 örneklerinde eski alanlar ve digest eşleşsin. |
| policy.py, restore.py, installer.py | Karşılaştırma sonrası mevcut F2 kurulum yolunda ortak modelin Python koşulları kullanılıyor. | Tahmin kurulum yetkisine dönüşmesin. Girdi değişikliği onayı geçersiz kılsın. Docker olmadan restore geçsin. |
| state.py | Yerel geçmişi koru. Sapma için izinli referans kaydını kurulum günlüğünden ayır. | Şema değişikliği kurtarmayı bozabilir. Eski günlük okunmalı, bozuk veya kullanıcıca değiştirilmiş kayıt otomatik geri yüklenmemeli. |
| Olası çıktı üreticileri | Ortak görünümü salt okunur tüketerek önce bellekte metin üret. | Dosyaya yazma, imaj çekme, build ve up ayrı izin ister. Kullanıcı dosyalarının üzerine yazma. |

**Alternatifler.** Her hedef için ayrı tarama daha hızlı başlayabilir ancak farklı kaynak öncelikleri ve tutarsız raporlar üretir. Tüm çekirdeği tek seferde değiştirmek F1 sözleşmesi ve F2 geri dönüşü açısından en yüksek riski taşır. Önerilen kademeli ortak görünüm ek eşleme maliyeti getirir. Karşılaştırma deneyinde farklılık varsa yeni tüketiciyi kapatıp eski akışla devam et. Kalıcı şema ve mimari geçiş için ayrı karar al.

## Olası ek çıktılar

| Aday | Yeniden kullanılabilecek bilgi | Ek bakım ve karar ölçütü |
|---|---|---|
| Dev Container | Compose hedefleri, portlar, uygulama dizini | Editör gereksinimleri ile konteyner içi kullanıcı ve dosya izinlerini test etmek gerekir. Tekrarlanan ekip kurulumu talebinde önce bu seçeneği değerlendirin. |
| Devbox | Araç sürümleri ve sistem paketleri | Doğru Nix paket eşlemesini ve kilidi hedef başına doğrulamak gerekir. Performans testindeki hazır araçlar otomatik paket seçimini sınamaz. |
| Nix | Araçlar ve doğrulanmış bağımlılık girdileri | Platforma özgü bağımlılıklar, güncellemeler ve lisans bakımı ayrı test matrisi gerektirir. |
| CI | JSON, çıkış kodları ve yerel örnekler | Mevcut komutlar doğrudan kullanılabilir. Otomatik iş akışı üretimi için sağlayıcı seçimi ve sır politikası gerekir. |

**P3 değerlendirmesi.** Dev Container için Docker çıktısı ve editör gereksinimleri, Devbox için doğrulanmış paket eşlemeleri, Nix için platform ve sabitleme maliyeti ölçülsün. CI iş akışı üretimi P3 kapsamındadır. Mevcut CI'ın okuyabileceği JSON fark raporu P0 kapsamındadır. Masaüstü arayüzü ancak CLI kullanımında tekrarlanan anlaşılabilirlik veya onay sorunları görülürse prototiplensin. Ayrı bir analiz motoru kurulmasın.

## Başarı nasıl ölçülecek?

F1'de başlangıç verisi topla, F2–F4'te her hedef için tekrarla, F5'te sonuçları yayıma hazırla. Basit Python, Django + harici DB, Django + ayrı geliştirme DB'si, karma Node projesi, çelişkili sürüm ve eksik servis örnekleri kullan. Çalışması beklenmeyen örneklerde doğru engelleme ölçülür.

| Ölçüt | Tanım | Kabul yaklaşımı |
|---|---|---|
| İlk başarılı çalıştırma süresi | Temiz hedefte kaynak hazırken ilk kullanıcı işleminden bağımsız uygulama kontrolü geçene kadar duvar saati. Onay bekleme dahil. | README ve mevcut araç akışına göre medyan, aralık, başarısızlık ve zaman aşımı ayrı gösterilir. |
| Manuel müdahale | Girilen komut, seçim, onay, elle dosya düzeltme ve yeniden deneme sayısı. Sırların değerleri kaydedilmez. | Zorunlu güvenlik onaylarını ayrı say. Gereksiz müdahaleler azalmalı. |
| Yanlış hazır | Zorunlu kontrol başarısız, atlanmış veya engelliyken verilen hazır sonucu. | Her hedefte sıfır. Bir olay bile sürümü durdurur. |
| İzinsiz değişiklik | Onay kapsamı dışındaki dosya, paket, servis veya veri değişimi. | Her hedefte sıfır. Önce/sonra kayıtları ve kullanıcı işaret dosyalarıyla doğrula. |

Aynı kaynak revizyonu ve aynı bağımsız kontrolle README, mise + uv + npm ve Ghost akışlarını karşılaştır. Boş ve dolu önbellek sonuçlarını ayır. Her kombinasyonda beş tekrar planla. Araç kurulumu ve kaynak hazırlığını ayrıca bildir. Başarısız denemeleri dışlama. Ölçülemeyen sonuçları bilinmiyor işaretle. [Beta 4 ölçümü](BETA4.md) küçük bir çevrimdışı örnekte manuel komutları, Docker, Ghost ve Devbox akışlarını karşılaştırdı. mise ayrıca ölçülmedi.
