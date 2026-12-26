# Django ve PostgreSQL testi

[Örnek uygulama](../examples/django_postgres/config/urls.py) · [Sabit paketler](../examples/django_postgres/requirements.txt) · [Doğrulama planı](../examples/django_postgres/ghost.verify.toml) · [Test betiği](../tests/integration/django_postgres.py)

## Karma beta testi

Aşağıdaki betiğe --mixed seçeneği eklenirse frontend örneği de kopyalanır. NVM altında Node ve npm gereklidir. Bu çalıştırmada Python kontrollerine [yerel PostgreSQL testi](F4.md) eklenir. Yanlış veritabanı adı, soket izni, eksik soket ve ayrı bir Node PostgreSQL ihtiyacı sınanır. [Platform kayıtları](ACCEPTANCE.md)

## F3 öncesi Python sonuçları

Linux Mint 22.3 x86-64, Python 3.12.3, Django 5.2.20, psycopg 3.3.10, sistem libpq ve PostgreSQL 16.16 kullanıldı. İki bağımsız geçici projede keşiften ilk başarılı doğrulamanın ardından durum kontrolüne kadar 4,02 ve 4,14 saniye geçti. Bu ölçüme paket indirme, proje kopyalama ve insanın planı inceleme süresi dahil değildir.

| Adım | İki çalıştırmada da gözlenen sonuç |
|---|---|
| capture | Django, PostgreSQL ve onay gerektiren runserver adayı bulundu. |
| doctor --inspect-system | libpq.so.5 bulundu. Bağlantı doğrulanmadığı için kod 4 döndü. |
| explain | PostgreSQL beyanı config/settings.py içindeki ENGINE alanıyla ilişkilendirildi. |
| restore --offline | Beş saf Python wheel SHA-256 ile doğrulandı ve kuruldu. Tekrarda aynı yorumlayıcı seçili kaldı, işlem noop oldu. |
| verify | Sürücü importu, Django sistem kontrolü ve veritabanına erişen WSGI isteği geçti. |
| PostgreSQL kapalı | İlk iki kontrol geçti. HTTP kontrolü başarısız oldu. Çıkış 6 ve ready=false. |
| PostgreSQL yeniden açık | Üç kontrol geçti. Çıkış 0 ve ready=true. Ortam kaydı üç denemede de aynı kaldı. |
| rollback | Etkin seçim kaldırıldı. Sonraki verify önizlemesi kod 4 ve no_active_environment verdi. |

Django /health isteğinde işlem içinde geçici tablo oluşturur. 40 ve 2 değerlerini kaydeder, toplamı, veritabanı adını ve Unix soketi kullanımını kontrol eder. Tablo işlem sonunda silinir. Bağlantı hatasında uygulama 503 döndürecek şekilde yazıldı. Ghost bu durumda unexpected_http_response raporladı. Rapor gerçek HTTP durum kodunu kaydetmez.

## Yeniden çalıştırma

Önce örnek kodu ve kilitli paketleri inceleyin. Betik kendi geçici örneğinin restore, verify ve rollback planlarını otomatik onaylar. Depo kökünde, root olmayan bir Linux hesabıyla çalıştırın. Yerel uv, Python venv, libpq, PostgreSQL 16 sunucu araçları ve veri dosyaları, Unix soketi ve 127.0.0.1 erişimi gerekir. Çalışan bir PostgreSQL servisi gerekmez.

Aşağıdaki ilk komut, yalnızca wheel dosyaları hazır değilse ağdan indirir. Test betiği indirme yapmaz. PG_BIN değerini yerel initdb ve pg_ctl dizinine göre ayarlayın.

```bash
WHEELS=$(mktemp -d)
python3 -m pip download --only-binary=:all: --no-deps --require-hashes \
  -r examples/django_postgres/requirements.txt --dest "$WHEELS"
PG_BIN=/usr/lib/postgresql/16/bin
/usr/bin/python3 -IBS tests/integration/django_postgres.py \
  --pg-bin "$PG_BIN" --wheelhouse "$WHEELS"
```

Bu denemede wheel dosyaları PyPI paket bilgilerindeki SHA-256 değerleriyle karşılaştırıldı. Ubuntu postgresql-16 paketi yerel APT dizinindeki SHA-256 ile doğrulanıp geçici dizine açıldı. Sistem servisi kurulmadı. İndirilen paketler depoya eklenmedi.

Betik özel bir dizinde yeni küme oluşturur, yerel kullanıcı kimliğini peer ile doğrular ve PostgreSQL TCP dinlemesini kapatır. 5432 burada Unix soket adının parçasıdır. Test betiği config/endpoint.py dosyasını yalnız geçici kopyada üretir. Örnek proje tek başına çalıştırıldığında mevcut bir veritabanına yönelmez. Ghost HTTP kontrolü yalnız 127.0.0.1 üzerinde yapılır. Test sonunda geçici uygulama ve küme temizlenir. Dışarıdan sağlanan wheel dizini ve PostgreSQL araçları korunur.

Bağımsız temiz Mint ve Ubuntu kabulü, üretim sunucusu, migration ve harici PostgreSQL erişimi bu testin kapsamı dışındadır. PostgreSQL yaşam döngüsünü test betiği yönetir. Ghost'un restore komutu yalnız Python ortamını kurar.
