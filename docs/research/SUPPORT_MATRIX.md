# F0.3 · Destek sınırları

[Deneyler](POC.md) · [Önerilen karar](../decisions/ADR-001.md)

**F0 tarihsel deney tablosu.** Güncel F2 sonuçları için [doğrulama kaydına](../../TASKS.md) bakın. Henüz yayımlanmış Ghost desteği yok. Denendi ifadesi yalnız belirtilen aracın belirtilen örnekteki davranışını anlatır.

| Ortam veya özellik | Durum | Sonraki kabul şartı |
|---|---|---|
| Mint 22.3 x86-64, Python 3.12.3 + uv 0.13.7 | İki yerel hedefte denendi | Bağımsız temiz sistem ve gerçek proje benzeri örnek |
| Sabit ve hash içeren iki saf Python wheel | Denendi | Daha büyük bağımlılık ağacı, farklı platform etiketi |
| Node 24.20.0 + npm 11.19.0, yerel tgz ve oluşturulan lock | İki yerel hedefte denendi | Registry biçimli kilit, bağımsız hedef, kaynakla birlikte kullanım |
| Sahte sır, doğrudan sembolik bağ, yanlış sürüm | Dar denemede reddedildi veya dışlandı | Üst dizin bağlantısı, yarış, alt süreç çıktısı ve günlükler |
| Linux yerel dosya kilidi ve SIGINT | Kısmi | Gerçek işlem ağacı ve kalıcı kurtarma günlüğü |
| Ubuntu 24.04 x86-64 | Planlandı | Temiz sistemde tüm akış |
| Python proje kilitleri, extras ve marker | Planlandı | Biçim ve yönetici sürümüne özgü test |
| npm workspaces, özel registry, native addon, derleme betiği | İlk kapsam dışında | Ayrı onay, kaynak ve izolasyon modeli |
| Python + Node + Django + PostgreSQL | Planlandı | Bağımsız uygulama testi ve servis izinleri |
| dpkg paket durumu | Salt okunur sorgu denendi | Farklı dağıtım ve mimari eşlemesi |
| apt değişikliği, migration, DB yönetimi | Otomasyon dışı | Manuel yönlendirme |
| Paket arşivi taşıma ve ağsız çalışma garantisi | Doğrulanmadı | Lisans, eksiksiz envanter, ağ denetimi |
| Yönetilen runtime indirme | Doğrulanmadı | Sürüm, kaynak, imza, boyut ve kaldırma testi |
| Windows, macOS, ARM, GPU, sürücüler, üretim ortamı | İlk kapsam dışında | Bağımsız tasarım kararı |
