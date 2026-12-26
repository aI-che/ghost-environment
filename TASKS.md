# Ghost Environment · İlerleme listesi

[Ürün yol haritası ve etki analizi](docs/ROADMAP.md) · [F0 kararı](docs/research/FEASIBILITY.md) · [Rakipler](docs/research/COMPETITORS.md) · [Deneyler](docs/research/POC.md) · [Destek](docs/research/SUPPORT_MATRIX.md) · [ADR](docs/decisions/ADR-001.md)

**Yerel beta** · [ghost-env 0.5.0-beta.4](docs/BETA.md) · [Kabul kayıtları ve sınırlar](docs/BETA4.md) · [MIT](LICENSE)

[F2](docs/F2.md) ve [F2.3](docs/F23.md) temelinden sonra [F3](docs/F3.md), [F4](docs/F4.md) ve [F5](docs/F5.md) için aşağıdaki beta kapsamı uygulandı. Yayın yapılmadı.

## Beta 4 · Güncel teslim

| İş | Kanıt |
|---|---|
| Karma kurulumdan önce npm, doğrulama ve girdi riskleri | [Kurulum rehberi](docs/BETA2.md) ve [olumsuz testler](tests/integration/npm/test_beta.py) |
| Kısmi arşiv aktarımını sürdürme, lisans dosyası özetleri ve v1 okuma | [Aktarım sınırları](docs/F5.md) ve [testler](tests/test_bundle.py) |
| Harici PostgreSQL, servis sırası, sağlık ve port kontrolü | [Compose örneği](docs/F4.md) ve [iki projeli kabul](tests/integration/docker_accept.py) |
| Mint ve Ubuntu, gerçek karma uygulama, sürüm ve performans | [Beta 4 kabul raporu](docs/BETA4.md) |
| Taşınabilir CLI, MIT, yerel Git ve paket özetleri | [Üretici](tools/portable.py) ve [kısa rehber](docs/PORTABLE.md) |

## Açık kararlar ve sınırlar

- **Platformlar** — Linux x86-64 doğrulandı. Hazır hedef bulunmadığı için Windows, macOS ve ARM doğrulanmadı.
- **Güven ve dağıtım** — İmza anahtarı seçimi, dış güvenlik denetimi ve yayın ayrı karar gerektirir. Yerel arşiv imzasızdır. Bağımlılıkların yeniden dağıtım hakları tek tek incelenmelidir.
- **Gerçek proje ve servisler** — Gymora için ayrı izin yok. Harici veritabanı denemesi kontrollü Docker ağıyla sınırlı. Üretim veritabanı erişimi, TLS ve veri taşıma doğrulanmadı.
- **Gelecek kapsamı** — Native paketler, npm workspaces, peer ve optional bağımlılıklar, başka servisler ve olası arayüzler [yol haritasında](docs/ROADMAP.md) izlenir.

[Geçmiş test ve aşama kayıtları](docs/HISTORY.md)

## Uygulanan işler ve açık doğrulama

✓ uygulanan kapsamı gösterir. Test kanıtı alttaki kayıttadır. F1 ve F2 yerel yolu P0 kapsamındadır. F2.3 kabul kapsamı Linux x86-64 ile sınırlıdır.

| ID | Önkoşul | İş ve kabul testi | Geri alma sınırı |
|---|---|---|---|
| F0.1 ✓ | Şartname | Alternatif, lisans ve teknik kaynak taramasını kaydet | Yalnız belgeler |
| F0.2 ✓ | Geçici deney izni | İki yerel hedefte Python ve npm ile olumlu ve olumsuz sonuçları kaydet | Geçici örnek kökleri temizlendi |
| F0.3 ✓ | F0.1–2 | Kapsam ve teknoloji kararını kullanıcıyla kesinleştir | Uygulama yok |
| F1.1 ✓ | F0.3 | Kök sınırı ve statik tarama. Sahte sır, aşırı büyük dosya, sembolik bağ ve dinamik yapılandırma denemelerinde dış erişim ve kod çalıştırma olmasın | Proje yazımı yok |
| F1.2 ✓ | F1.1 | Python sürümü, requirements ve pyproject kanıtları. Eksik, fazla, çelişkili ve çözümsüz ayrı raporlansın | Yalnız bellek |
| F1.3 ✓ | F1.2 | doctor, diff, capture önizleme ve JSON. Aynı girdide aynı çıktı, ağ ve yazma yok. Bilinmeyen şema reddedilsin | Kalıcı çıktı ayrı onaylı işlem |
| Keşif ✓ | F1.3 | Django, PostgreSQL, Node.js ve başlangıç komutlarını kaynak ve güven düzeyiyle raporla. Karma örnek, çelişki, gizlilik ve çalıştırmama testleri | Tarama yalnız bellekte |
| F2.1 ✓ | F1 kabulü | Onaylı kayıt, plan, yerel politika, kilit, günlük. Değişen girdi eski onayı geçersiz kılsın | Önceki kayıt korunur |
| F2.2 ✓ | F2.1 ✓ | uv ile yeni sürümlü venv. Tam hash ve uyumlu wheel zorunlu. Eksik pakette çevrimdışı dur | Yalnız yeni sahipli ortam |
| F2.3 ✓ | F2.2 ✓ | Temiz Mint ve Ubuntu hedeflerinde kontrol, ikinci çalıştırmada kurulum yok. SIGINT, SIGKILL, disk dolması ve iki işlem yarışını sına | Eski ortam aktif kalır, belirsiz durumda manuel kurtarma |
| F1.4 ✓ · P0.1 Keşif | F1.3, mevcut keşif | Statik import, değişken adı, port ve başlangıç ipuçlarını etiketli örneklerle karşılaştır. Sır değeri, kod çalıştırma ve ağ erişimi sıfır. | Bellekteki bulguları bırak. |
| F1.5 ✓ · P0.2 Açıklama | F1.4, tasarım kararı | Her bulguda kaynak, güven, çelişki ve belirsizlik görülsün. Aynı girdide F1 Python özeti değişmesin. | Yeni görünümü kapat, eski çıktıyı koru. |
| F1.6 ✓ · P0.3 Sapma | F1.5 | Onaylı referansa göre eksik, fazla, sürümü farklı ve incelenemeyen paketler ayrı gösterilsin. CI JSON ve çıkış kodu aynı sonucu versin. | Salt okunur karşılaştırma. Referans kaydı ayrı izinli. |
| F2.4 ✓ · P0.4 Uygulama doğrulaması | F2.2, F1.6, F2.3 ✓ | Ayrı onaylı Python fonksiyon testi ve yerel WSGI isteği. Eksik veya başarısız kontrolde hazır sonucu verilmez. | Önceki seçim korunur. Ghost kendi test süreç grubunu ve geçici kopyasını temizler. |
| F3.1 ✓ · P0.4 npm | F2.4 | Kilit ve kaynak doğrulansın, betikler varsayılan kapalı olsun. Kullanıcı node_modules işareti korunsun, uygulama doğru paketleri bulsun. | Yalnız yeni yönetilen alan. |
| F3.2 ✓ · P0.4 Karma proje | F3.1 | Python ve npm sırası doğrulansın. Eksik zorunlu serviste hazır sonucu verilmesin. | Kullanıcı DB ve ayarları korunur. |

[P0 kapsamı](docs/P0.md) sınırlı statik ipuçları ve izinli sistem gözlemlerini içerir. [F1.5 ortak model ve açıklamalar](docs/EXPLAIN.md) uygulandı. F4.1 yerel Django default PostgreSQL bağlantısını sınar.

## Beta kapsamı ve devam işleri

P0 önce gelir. Yerel kurulum Docker gerektirmez. Her yeni işlemin izin, kaynak, bütünlük ve sır koruması kendi kabul şartıdır. P1 risk raporunu beklemez.

| Görev | Bağımlılık | Kabul ölçütü | Geri alma sınırı |
|---|---|---|---|
| F4.1 ✓ · P0.1–3 Sistem ve servis | F3.2 | Sistem kütüphanesi, izinli servis ve port gözlemleri rapora girsin. Bildirilmeyen servis adayı, açık port, yanlış DB ve erişim eksikliği ayrı gösterilsin. | Salt okunur. Sistem değişikliği ve migration yok. |
| F3.D ✓ · P1.1 Dockerfile | F1.5, F3.2, P0 kabulü | Dockerfile ve .dockerignore önizlemesi üret. Sır, .ghost ve kullanıcı ortamları bağlam dışında kalsın. Yerel restore bağımsız geçsin. | Mevcut dosya korunur. Sadece onaylı yeni çıktı geri alınır. |
| F4.D ✓ · P1.2 Compose | F3.D, F4.1 | Eksik servis, döngü, port ve sağlık kontrolü doğrulansın. Harici DB seçildiğinde ikinci DB oluşmasın. | Önizleme veya onaylı yeni dizin. Servis ve veri birimi değişmez. |
| F4.T ✓ · P1.3 Teşhis | F4.D, F1.6 | Önerilen ghost fix --dry-run neden, izin, etki ve çözüm sırası göstersin. Yazma, indirme ve çalıştırma olmasın. | Plan atılır. |
| F4.R kısmi · P1.4 Risk | F4.T, P0 politikası | Betik, dış kaynak, yetki, sır ve bütünlük her plan için değerlendirilsin. Risk raporu kapalıyken temel engeller sürsün. | Rapor atılır, politika korunur. |
| F4.2 ✓ · P2.1 Paketleme | F4.R | Platform, desteklenen paket türü, lisans bildirimi ve içerik özetleri doğrulansın. Eksik veya uyumsuz arşivde ağ denemesi olmasın. | Yalnız Ghost deneme paketi. |
| F5.A ✓ · P2.1 Çevrimdışı hedef | F4.2 | Arşiv ikinci temiz makinede ağ kapalıyken kurulup bağımsız kontrolden geçsin. | Önceki yönetilen ortama dön. |
| F5.B ✓ · P2.2 Geçmiş | F5.A, F2.3 | Snapshot farklarını göster. Bozuk kaydı veya sonradan kullanıcı değişikliği içeren hedefi otomatik değiştirme. | Yalnız Ghost kaynakları. Sistem ve kullanıcı verileri dışarıda. |
| F5.1 ✓ · Beta değerlendirmesi | F4.1, yayıma alınacak özelliklerin kabulü | Dört ürün ölçütünü raporla. Temiz kurulum ve kaldırma, komut adı, lisans ve güvenlik incelemesi tamam olsun. | Kullanıcı verisini koru. |
| F5.2 · Yayın | F5.1 ve yayın onayı | Sürüm bütünlüğü ve destek listesi doğrulansın. | Geri çekme dağıtılmış kopyaları kaldırmaz. |
| F5.C · P3 Keşif çalışması | F5.1 ve doğrulanmış ihtiyaç | Dev Container, Devbox, Nix ve CI çıktıları için kapsama ve bakım karşılaştırması yap. Masaüstü için kullanıcı ihtiyacını ayrıca ölç. | Ayrı prototip. Ana CLI değişmez. |

F1–F5 için gerekli yeni izinler ilgili işten önce belirlenir. F0'daki yerel örnek izni gerçek proje veya sistem değişikliği kapsamına taşınmaz.

[F1 kullanım ve testleri](README.md) · [Keşif ve Docker etki analizi](docs/research/DISCOVERY_AND_DOCKER.md) · [Docker çıktı sınırları](docs/F4.md)
