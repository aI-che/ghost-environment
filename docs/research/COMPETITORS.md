# F0.1 · Ghost hangi işi üstlenmeli?

20 Aralık 2026 · [Karar özeti](FEASIBILITY.md) · [Test sonuçları](POC.md)

**Öneri:** Mevcut bir Python + npm deposunda eksik bilgiyi açıklayan ve kurulumu doğrulayan yerel bir araçla başla. Yalnız Python kullanan ve uv.lock dosyası güncel bir ekip için önce uv'yi öner. Ortamını zaten Nix veya Dev Containers ile tanımlayan ekibe ikinci bir ortam tanımı dayatma.

## Karşılaştırma yöntemi

Aynı soruyu her araca uyguladım. Çalışan ancak eksik belgelenmiş bir depodan hangi bilgiyi alabiliriz? Hedefte neleri yeniden kurabiliriz? Hangi ek kararlar gerekir? Aşağıdaki özellikler bağlantılı belgelere dayanıyor. Maliyet, entegrasyon için mühendislik tahmini. Süre veya ücret ölçümü değil. Yalnız uv ve npm yerel kurulum testine girdi. Bir özelliğin incelenen sayfada bulunmaması, üründe olmadığı anlamına gelmez.

| Araç ve kaynak | Girdi, keşif ve tekrarlanabilirlik | İzolasyon, kontrol ve kurtarma sınırı | Ghost için karar ve maliyet |
|---|---|---|---|
| [Docker init](https://docs.docker.com/reference/cli/docker/init/) ve [Dev Containers](https://containers.dev/supporting.html) | Proje sorularından Dockerfile ve Compose başlangıcı. [İmaj özeti](https://docs.docker.com/build/building/best-practices/) sabitlenebilir. Uygulama paketlerinin kilidi ayrıca gerekir. | Sistem kütüphaneleri ve servisler için güçlü seçenek. Yaşam döngüsü komutları çalışabilir. Yeniden oluşturma [kalıcı volume](https://docs.docker.com/engine/storage/volumes/) verisini eski hâline getirmez. | Zaten tanımlıysa kullanıcının bu akışını göster. Daemon, imaj, mimari ve veri yönetimi nedeniyle otomatik entegrasyon yüksek. |
| [Nix](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-develop) | Tanımlı derleme ortamını kabukta açar, profilde kaydedebilir. Mevcut geliştirme ortamını modellemek için tarif gerekir. | Sistem araçları ve kütüphaneleri de kapsayabilir. Profili geri seçmek harici DB değişikliğini geri almaz. | Nix kullanan ekipte mevcut tarifi doğrula. Yeni Nix kurulumu ve tarif üretimi yüksek. |
| [Devbox](https://www.jetify.com/docs/devbox/cli-reference/devbox-init) | Belgelenen init boş devbox.json açar. Paketler eklenir. [Çıktılar](https://www.jetify.com/docs/devbox/cli-reference/devbox-generate) arasında devcontainer ve Dockerfile var. | Nix tabanlı proje kabuğu. Mevcut ortamdan gerekli uygulama paketlerini seçme ve doğrulama ayrıca incelenmeli. | Tanımı varsa kaynak olarak tanı. JSON okuma düşük, Nix yönetimi yüksek. |
| [devenv](https://devenv.sh/tasks/) | Bildirimsel ortam ve görevler. [1.4 duyurusu](https://devenv.sh/blog/2025/02/13/devenv-14-generating-nix-developer-environments-using-ai/) mevcut proje için yapay zekâ ile üretim örneği içeriyor. Güncel kullanılabilirliği sınanmadı. | Görev durum komutu başarılıysa görev atlanabiliyor. Durum komutu da kod çalıştırır. | Tekrar kurulum karşılaştırması için iyi aday. Nix ifadelerini güvenilmeyen depoda değerlendirme. Yüksek. |
| [mise](https://mise.jdx.dev/cli/prepare.html) | Deneysel prepare, kilit ve kurulu çıktıların zamanını karşılaştırarak kurulum çalıştırabilir. [mise lock](https://mise.jdx.dev/cli/lock.html) araç sürümü, URL ve sağlama toplamlarını kaydeder. | Runtime ve görev yönetiminde yakın rakip. Dosya zamanı, çalışan uygulama veya eksiksiz paket kümesi kanıtı sağlamaz. | İlk karşılaştırma adayı. [Sürüm sabitleme](https://mise.jdx.dev/cli/use.html) mevcutsa oku. Otomatik görev çağırma. Orta. |
| [asdf](https://asdf-vm.com/manage/configuration.html) | .tool-versions dizin ve alt dizinlerde sürüm seçer, birden fazla sürüm olabilir. | Dil yöneticileri ve eklentiler için ayrı güven kararı gerekir. Uygulama kilitlerinin doğruluğunu ayrıca denetle. | Salt okunur sürüm ipucu düşük, eklenti çalıştırma yüksek. |
| [direnv](https://direnv.net/) | Dizin bazlı kabuk değişkenleri ve kullanıcı izni. | .envrc yürütülebilir. Kabuk durumunu değiştirmek kurulu paketleri geri almaz. | Dosyanın varlığını belirt, içeriğini yükleme. Düşük. |
| [Pixi](https://pixi.sh/latest/reference/cli/pixi/init/) | environment.yml içe aktarımı ve [kilitli kurulum](https://pixi.sh/latest/reference/cli/pixi/install/). Kanal dönüşümü ve bazı pip URL sınırlamaları var. | Farklı hedef platformların kilitlenmesi ve Conda/PyPI ekosistemleri için güçlü. npm uygulaması ayrıca sınanmalı. | Conda kullanan projelerde öncelikli alternatif. Dönüştürme yüksek. |
| [Conda](https://docs.conda.io/projects/conda/en/latest/commands/export.html) | Geçmişten kullanıcının açıkça seçtiği gereksinimleri veya kesin paket listesini dışa aktarabilir. | Platformlar arası niyet ile belirli platformun kesin çıktısı farklı. Geçmişte açıkça eklenen paket gereksiz de olabilir. | Capture için en yakın örneklerden. İçe aktarım orta. |
| [uv](https://docs.astral.sh/uv/concepts/projects/sync/) | --locked güncellik ister. --frozen güncellik kontrolünü atlar. Standart sync fazladan paketleri kaldırabilir. | Proje Python ortamı ve [önbellek](https://docs.astral.sh/uv/concepts/cache/). Kullanıcı ortamını hedefleme. | Python için ilk altyapı adayı. Basit hazır paketler düşük, proje derleme ve gruplar orta. |
| [Ansible](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html) | Açık görevler, değişiklik önizlemesi ve fark raporu. | Check desteği olmayan modül bilgi vermeyebilir. Sonraki görevler önceki sonuçlara bağlı olabilir. | Sistem değişikliklerini yönetmeye ihtiyaç duyan ekip için alternatif. Yetki ve modül yönetimi yüksek. |
| [pip freeze](https://pip.pypa.io/en/stable/cli/pip_freeze/), [pylock.toml](https://packaging.python.org/en/latest/specifications/pylock-toml/), [npm lock](https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json/) | Kurulu paket envanteri, standart Python kilidi ve npm bağımlılık ağacı farklı kanıt türleri. | Birden fazla platform, kaynak, alt bağımlılık ve bütünlük bilgisi korunmalı. Uygulama sağlığını ayrıca doğrula. | Yerel kilidi esas al. Özetini ve hangisinin kullanıldığını sakla. Tam biçim desteği orta-yüksek. |
| [Cloud Native Buildpacks](https://buildpacks.io/docs/for-buildpack-authors/concepts/lifecycle-phases/) | Algılama aşamasında uygun buildpack seçilip derleme planı üretilir. | Algılayıcılar çalıştırılabilir programlardır. İmaj üretme hedefi var. | Keşif tasarımına örnek. Salt okunur taramada yürütme yok. Yüksek. |

Şartnamedeki “Repomanifest” adı için bu işleve sahip tekil ürün kimliği doğrulanamadı. Bu nedenle standart manifest ve kilit biçimleri karşılaştırıldı.

## Platform ve ağ kararı

- Mint x86-64 üzerinde doğrulanmış dar kapsamı [matris](SUPPORT_MATRIX.md) gösteriyor. [Docker Desktop Linux tablosunda](https://docs.docker.com/desktop/setup/install/linux/) Ubuntu girdisi bulunması Mint testi yerine geçmiyor.
- Docker için imaj katmanları ve derleme girdileri, Nix ailesi için hedefe ait gerekli store girdileri, Conda/Pixi için platform paketleri, mise/asdf için araç arşivleri ayrıca hazırlanmalı. Bunlar çevrimdışı deneme önkoşulları. Bu ürünlerde çevrimdışı başarı ölçülmedi.
- Python ve npm yerel dosyaları ile çalıştı. [npm cache](https://docs.npmjs.com/cli/v11/commands/npm-cache/) kalıcı dağıtım deposu olarak garanti edilmiyor. Yeni hedefte boş önbellek ayrıca denenmeli.

## Lisans ve bakım taraması

İlk bağlantı ana projenin lisansına veya deposuna, ikinci bağlantı görülen bir sürüm kaydına gider. Bunlar bakım sinyali, destek süresi veya güvenlik güncelleme garantisi vermiyor. Sürümler test edilen araç sürümleriyle karıştırılmamalı.

| Bileşen | Ana proje lisansı | Görülen sürüm veya belge |
|---|---|---|
| [moby/moby](https://github.com/moby/moby) | Apache-2.0 | [29.10.2](https://github.com/moby/moby/releases) |
| [devcontainers/cli](https://github.com/devcontainers/cli) | MIT | [GitHub Releases üzerinden sürüm doğrulanmadı](https://github.com/devcontainers/cli/releases) |
| [NixOS/nix](https://github.com/NixOS/nix) | LGPL-2.1 | [GitHub Releases üzerinden sürüm doğrulanmadı](https://github.com/NixOS/nix/releases) |
| [jetify-com/devbox](https://github.com/jetify-com/devbox) | Apache-2.0 | [0.17.5](https://github.com/jetify-com/devbox/releases) |
| [cachix/devenv](https://github.com/cachix/devenv) | Apache-2.0 | [2.2.1](https://github.com/cachix/devenv/releases) |
| [jdx/mise](https://github.com/jdx/mise) | MIT | [2026.12.14](https://github.com/jdx/mise/releases) |
| [asdf-vm/asdf](https://github.com/asdf-vm/asdf) | MIT | [0.20.0](https://github.com/asdf-vm/asdf/releases) |
| [direnv/direnv](https://github.com/direnv/direnv/blob/master/LICENSE) | MIT | [2.37.1](https://github.com/direnv/direnv/releases) |
| [prefix-dev/pixi](https://github.com/prefix-dev/pixi) | BSD-3-Clause | [0.76.2](https://github.com/prefix-dev/pixi/releases) |
| [conda/conda](https://github.com/conda/conda/blob/main/LICENSE) | BSD-3-Clause | [26.11.0](https://github.com/conda/conda/releases) |
| [astral-sh/uv](https://github.com/astral-sh/uv) | Apache-2.0 veya MIT | [0.14.0](https://github.com/astral-sh/uv/releases) |
| [ansible/ansible](https://github.com/ansible/ansible) | GPL-3.0 veya sonrası | [2.22.1](https://github.com/ansible/ansible/releases) |
| [pypa/pip](https://github.com/pypa/pip) | MIT | [GitHub Releases üzerinden sürüm doğrulanmadı](https://github.com/pypa/pip/releases) |
| [npm/cli](https://github.com/npm/cli/blob/latest/LICENSE) | Artistic-2.0 | [11.21.3](https://github.com/npm/cli/releases) |

Bu inceleme Moby ile Docker Desktop'ı, Conda ile kanal içeriklerini veya uv ile indirdiği Python dağıtımlarını aynı lisans altında varsaymıyor. Dağıtımdan önce seçili sürüm, üçüncü taraf bildirimleri, paketlerin yeniden dağıtım hakları ve imza kaynağı tek tek kontrol edilmeli. İlk denemede araçlar sisteme kurulu hâliyle çağrıldı.

## Yatırım kararı

Aynı projeyi README + uv + npm, mise + uv + npm ve Ghost önerisiyle karşılaştır. Çelişkili sürüm, fazladan kurulu paket, eksik DB ve bozuk kilit ekle. Ölçütler doğru teşhis, yanlış hazır sonucu, kullanıcı dosyası değişimi, süre ve müdahale sayısı. Mevcut araçlar eşdeğer sonuç verirse yalnız tanılama katmanını değerlendir. Otomatik keşfin benzersiz olduğu kanıtlanmadı.
