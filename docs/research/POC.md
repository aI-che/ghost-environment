# F0.2 · Çevrimdışı deney kayıtları ve tekrar protokolü

20 Aralık 2026 · [Fizibilite](FEASIBILITY.md) · [Destek sınırı](SUPPORT_MATRIX.md)

**Sonuç:** Bir makinedeki iki temiz proje dizininde aynı iki küçük Python paketi ve bir npm paketi çalıştı. Girdi dosyaları zaten eksiksizdi. Ortamı bilinmeyen bir projeden bağımlılık çıkarma başarısı ölçülmedi.

## Deney koşulları

- Linux Mint 22.3 Zena, x86_64, sistem Python 3.12.3, python3.12-venv kurulu, uv 0.13.7, Node v24.20.0, npm 11.19.0. Git SHA alınamadı. Çalışma dizininde Git geçerli depo bulamadı.
- Her koşuda yeni geçici kök, A ve B için ayrı venv, node_modules ve npm önbelleği. Aynı sistem araçları ve geçici HOME kullanıldı. Kullanıcının paket yapılandırması aktarılmadı. uv önbelleği ve otomatik Python indirmesi kapalı. npm için offline, ignore-scripts ve ayrı yapılandırma, audit, fund ve update notifier kapalı.
- Paket dosyalarının tamamı yerelde üretildi. Harici paket indirilmedi. İnternet araştırması test süreçlerinden ayrı yapıldı. strace izin hatası nedeniyle bağımsız ağ kaydı yok. ENOTCACHED çıktısındaki kayıt deposu URL'si, sunucuya istek ulaştığının kanıtı değil.
- Aşağıdaki komutlar yalnız üretilen geçici örneklerde kullanıldı. Normal bir kullanıcı projesinde npm ci mevcut node_modules dizinini kaldırabilir.

## Örnek P · Python

1. Python standart kütüphanesiyle iki py3-none-any wheel oluştur. Her birine METADATA, WHEEL ve RECORD ekle. f0base 1.0 sabit 41 üretir. f0app 1.0, f0base==1.0 ister ve değere bir ekler. Her iki dosyanın SHA-256 değerini yerel sabit sürümlü requirements.txt içine yaz.
2. Kaynakta .python-version değerini 3.12.3 yap. Sahte .env ve çalışırsa işaret dosyası yazan setup.py ekle. Taramada yalnız sürüm ve requirements dosyasını oku. Deneme her dosyaya 4 KiB sınırı koydu, doğrudan sembolik bağı reddetti ve sadece bu iki paket adını içeren sabit biçimi kabul etti. Sıralı JSON çıktısını iki kez karşılaştır. Bu sınırlar genel amaçlı ayrıştırıcı tasarımı değil.
3. Deneme dosyalarını kaldırdıktan sonra paket girdilerini A ve B'ye kopyala. JSON'dan requirements dosyasını yeniden oluştur. Her hedefte aşağıdaki adımları uygula.

```bash
python3 -I -m venv --without-pip v
uv pip install --python v/bin/python --no-index --offline --no-python-downloads --only-binary :all: --require-hashes --find-links . -r requirements.txt
uv pip freeze --python v/bin/python
uv pip check --python v/bin/python
v/bin/python -I -c 'import f0app;print(f0app.value)'
```

## Örnek N · npm

1. f0local 1.0.0 için package.json ve 42 döndüren index.js dosyalarını package/ altında yerel local.tgz arşivine koy. Ana proje ve bağımlılığa çalıştırıldığında HOOK dosyası yazan zararsız postinstall ekle. Ana proje file:local.tgz kullanır. Bu özel yerel kaynak yalnız deney girdisidir.
2. Kaynakta npm install --package-lock-only --ignore-scripts --offline ile kilidi oluştur, sha512 kaydını denetle. Temiz hedeflerde aşağıdaki komutları uygula. Kilidi bayt bayt karşılaştır, HOOK ara. İkinci kurulumdan önce node_modules içine geçici SENTINEL koy.

```bash
npm ci --ignore-scripts --offline --no-audit --no-fund
node -p "require('f0local')"
```

## Ölçülen sonuçlar

| Deneme | Gerçek çıktı | Yorum |
|---|---|---|
| Tekrarlanan dar Python taraması | JSON eşit, sahte değer yok, setup işareti yok | Yalnız izin listesindeki örnek için |
| 3.11.0 isteği, ek index seçeneği, .env dosyasına sembolik bağ | Üç girdi reddedildi | Politikayı geçici deneme kodu uyguladı |
| Python A ve B | f0app==1.0, f0base==1.0, check başarılı, sonuç 42 | İki farklı proje dizini |
| Node A ve B | 42, HOOK sayısı 0, kilit değişmedi | Kurulum betikleri engellendi |
| Tekrarlı Python kurulumu | f0app.py değişiklik zamanı aynı kaldı | Tüm işlemin yan etkisiz olduğu kanıtlanmadı |
| Tekrarlı npm kurulumu | Her iki SENTINEL kayboldu | Doğrudan tekrar güvenli değil |
| Beklenen değeri 43 yapma | İki hedefte AssertionError, kod 1 | Uygulama hatası gözlenebiliyor. Ghost durum eşlemesi henüz yok |
| Python yanlış özet / eksik f0base | Kod 1, Hash mismatch / No solution | Her biri ayrı çalıştırıldı |
| Kilitte olmayan ek yerel npm bağımlılığı | Kod 1, EUSAGE, Missing: extra@1.0.0 | Ağ gerektirmeden uyumsuzluk |
| Önbellekte olmayan npm paketi | Kod 1, ENOTCACHED | Eksik içerikte kurulum durdu |
| Arşiv sonuna veri ekleme | Kod 253, zlib uyarısı | Biçim hatası tek başına bütünlük testi sayılmadı |
| Geçerli gzip başlığında zaman alanını değiştirme | Kod 1, EINTEGRITY | Biçim korunarak özet uyuşmazlığı ayrıştırıldı |
| İkinci süreç aynı dosyada kilit istedi | busy | Yerel flock ilkesi çalıştı. Tam restore yarışı sınanmadı |
| Bekleyen örnek sürece SIGINT | Sıfır dışı sonuç, geçici alan temiz, kaynak tanımı aynı | Gerçek kurucu veya enerji kaybı testi değil |
| Son temizlik | Geçici kök yok | Örnek paketler, ortamlar ve önbellekler kaldırıldı |

İlk npm bozma denemesinde arşiv hatası ile karşılaşılınca ikinci denemede yalnızca gzip zaman alanı değiştirildi. Hata metinleri kısaltıldı. Ham süreç günlükleri ve kişisel yollar belgeye taşınmadı.

## Sonraki kabul deneyi

- Temiz Mint ve Ubuntu hedeflerini bağımsız hazırlayıp her birinin dağıtımını, mimarisini, libc, runtime, yönetici sürümleri ve kaynak revizyonunu kaydet. İki dizini iki işletim sistemi sayma.
- P ve N örneklerine ek olarak gerçek verisiz bir karma Django + npm örneği kullan. Önce veritabanı eksik, sonra izinli geçici bir test veritabanıyla dene. Gerçek projeyi kullanma.
- README, mise + uv + npm ve aday Ghost akışına aynı girdileri ver. Sırayı değiştirerek her hedefte boş ve dolu önbellekle beşer tekrar öneriliyor. Kaynak hazırlığını ayrı kaydet. Süre için medyan ve aralık, ağ baytı için bağımsız ölçüm, kullanıcı müdahalesi, hatalı hazır sayısı, dosya farkı ve kurtarma sonucu tut. Ölçülemeyen değer bilinmiyor olarak kalsın.
- Zorunlu eşikler sıfır yanlış hazır, sıfır izinsiz değişiklik, aynı hedefte ikinci çalıştırmada sıfır yeniden kurulum, eksik çevrimdışı girdide sıfır ağ girişimi. İzleme yapılamıyorsa ilgili eşik açık kalır.
- Disk dolması, alt süreç ağacı, eşzamanlı gerçek kurulum, SIGKILL, geçişten önce ve sonra kesinti, değiştirilmiş kullanıcı dosyası ve günlük bozulması ayrı testler. Önceki çalışan ortam her defasında ayrıca doğrulanmalı.
