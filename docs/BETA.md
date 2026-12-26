# Ghost Environment 0.5.0-beta.4 · Yerel kullanım

[MIT](../LICENSE) · [Kabul kanıtı](BETA4.md) · [Komut rehberi](../README.md)

Arşivden kullanım için içindeki [kısa rehberi](PORTABLE.md) izleyin. Aşağıdaki komutlar yerel paket bulunan depo kökü içindir. Git kopyasında dist dizini yoksa doğrudan ./ghost kullanabilir veya aşağıdaki kurulum aracını çalıştırabilirsiniz. Paket Linux x86-64 üzerinde /usr/bin/python3 3.12 ve /proc gerektirir. Python modülleri ve lisans tek çalıştırılabilir ZIP dosyasındadır. Sistem paketlerine ve kabuk ayarlarına dokunulmaz.

```bash
(cd dist/0.5.0-beta.4 && sha256sum -c SHA256SUMS)
./dist/0.5.0-beta.4/ghost-env --version
./dist/0.5.0-beta.4/ghost-env capture --project examples/mixed --json
./dist/0.5.0-beta.4/ghost-env restore --project examples/restore --offline --dry-run
```

Depodaki ./ghost aynı komutları destekler. Özet dosyasını güvenilir bir kopyayla karşılaştırın. Yerel özet bütünlük kontrolü sağlar, yayıncı imzası içermez.

## İsteğe bağlı kurulum

Kendi hesabınıza ait mevcut bir dizin seçin. Sembolik bağlantılar, grup veya diğer kullanıcılar için yazılabilir hedefler ve root kullanımı reddedilir. Aşağıdaki araç kaynak ağacından paketi yeniden üretir. İlk komutun hedefini, SHA-256 değerini ve boyutunu inceleyin. İkinci komutta PLAN_ID yerine ilk çıktının plan_id değerini yazın.

```bash
/usr/bin/python3 -IBS tools/distribute.py install --bin-dir "$HOME/.local/bin"
/usr/bin/python3 -IBS tools/distribute.py install --bin-dir "$HOME/.local/bin" --approve PLAN_ID
"$HOME/.local/bin/ghost-env" --version
```

Var olan komutun üzerine yazılmaz. PATH içinde bu dizin varsa ghost-env kullanılabilir. Kurulum ve kaldırma sırasında paketi değiştirmeyin. Kaldırma için aynı kaynak sürümünü kullanın ve yeni plan kimliğini inceleyin.

```bash
/usr/bin/python3 -IBS tools/distribute.py uninstall --bin-dir "$HOME/.local/bin"
/usr/bin/python3 -IBS tools/distribute.py uninstall --bin-dir "$HOME/.local/bin" --approve PLAN_ID
```

Kaldırma yalnızca aynı içeriğe sahip çalıştırılabilir dosyayı hedefler. Ortamlar, proje dosyaları, aktarılan arşivler ve veritabanları korunur. [Geri alma](F5.md) bir önceki yönetilen ortamı seçer. Disk alanını otomatik boşaltmaz.

## İlk projede izlenecek sıra

1. capture ve explain ile kaynakları inceleyin. doctor, services, risk ve fix --dry-run ile eksikleri belirleyin. Sistem ve ortam gözlemlerini yalnız ihtiyaç varsa etkinleştirin.
2. [Python](F2.md) için uv ve venv, sabit sürümler ve yerel wheelhouse gerekir. [npm](F3.md) için NVM, v3 kilidi ve vendor gerekir. Eksik araçlar, servisler ve paketler otomatik indirilmez. Ağ ve depolama maliyeti ön hazırlığa bağlıdır. Her yeni ortam ayrı disk alanı kullanır.
3. restore --offline --dry-run ile inceleyin, ardından restore --offline ile onaylayın. Karma projede Python sonrasında restore --mixed --offline adımını uygulayın. Bu sıra ve doğrulama [setup](BETA2.md) ile tek çağrıda da yürütülebilir.
4. [Kontrol tanımını](VERIFY.md) ve çalışacak kodu okuyun. verify --dry-run sonrasında verify veya karma projede verify --mixed kullanın. Standart kullanıcı yetkileriyle çalışan kod dosyalara ve ağa erişebilir. Güvenilmeyen kod için ayrı, kısıtlı bir makine kullanın.
5. Otomasyonda --json kullanın. Kod 0 işlemin başarıyla tamamlandığını bildirir. Uygulama için ayrıca çalıştırılmış kontrolde ready=true arayın. Kod 1 kurucu hatası, 2 girdi, 4 eksik kanıt veya engel, 5 onay, 6 başarısız doğrulama, 7 kilit veya kurtarma, 8 bütünlük veya değişen plan anlamına gelir.
