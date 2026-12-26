# Ghost Environment · Yerel Linux paketi

Linux x86-64 ve /usr/bin/python3 3.12 gerekir. Dosyaları yalnız kendi hesabınızın yazabildiği yeni bir dizinde açın. Güvenilir kaynaktaki arşiv özetiyle karşılaştırın. Paketin içinde SHA256SUMS ile listelenen dosyaları kontrol edebilirsiniz.

```bash
sha256sum -c SHA256SUMS
./ghost-env --version
./ghost-env --help
```

Kalıcı kurulum gerekmez. Aşağıdaki örneklerde PROJE yerine yerel proje dizinini yazın.

```bash
./ghost-env capture --project PROJE
./ghost-env explain --project PROJE
./ghost-env risk --project PROJE
./ghost-env setup --offline --dry-run --project PROJE
```

Karma projede Python için uv, venv, sabit requirements.txt ve wheelhouse gereklidir. NVM altında Node ve npm, v3 kilidi ve vendor dizini gerekir. ghost.verify.toml ve ghost.check.cjs uygulamanın hangi kontrollerini çalıştıracağınızı tanımlar. Ortam araçları ve proje bağımlılıkları bu pakete dahil değildir.

Her aşamanın planını inceleyin. Güvendiğiniz projelerde setup --offline ile devam edin. Bağımlılık edinimi çevrimdışı kalır. Doğrulama ayrı onayla kullanıcı kodunu çalıştırır. Bu kod ağ ve dosyalara erişebilir. Yalnız Python için restore --offline ve verify, yalnız npm için restore --npm --offline ve verify --npm kullanın.

Kurulum kesilirse status ile durumu inceleyin. recover --dry-run kurtarma planını gösterir. rollback --dry-run önceki seçimi gösterir. npm için --npm ekleyin. Yalnız bu işlemde değişen seçimleri geri alın. Proje dosyaları ve veritabanı bu işlemlerin kapsamı dışındadır.

Çalıştırıcı kabuk ayarlarını değiştirmez. Kaldırmak için yalnızca açtığınız paketin dosyalarını kaldırın. Proje içindeki .ghost ve .ghost-npm ortamları korunur. Bu yerel beta imzalanmamıştır.
