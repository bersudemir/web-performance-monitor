# Web Performans İzleme Sistemi

Bu proje, web sitelerinin **erişilebilirliğini ve HTTP yanıt süresini** belirlenen aralıklarla izler. İzleme hedefleri web arayüzünden yönetilir. Worker gerçek HTTP isteklerinin sonuçlarını PostgreSQL'e kaydeder. Proje, Kocaeli Üniversitesi Bilişim Sistemleri Mühendisliği Bölümünün Bulut Bilişimde Sanallaştırma Teknolojileri dersi için geliştirildi. Ders deneyleri Ubuntu 24.04 çalıştıran bir AWS EC2 sanal makinesinde Docker Compose ile yapıldı.

Ölçüm, worker'ın HTTP yanıt başlıklarını almasına kadar geçen süreyi kapsar. DNS çözümlemesi, bağlantı ve yönlendirmeler bu süreye dahildir. Tarayıcı yükleme süresi ve Core Web Vitals bu ölçümün kapsamı dışındadır.

## Özellikler

- Site ekleme, listeleme ve silme. Site adı ve 1, 5, 10, 15, 30 veya 60 dakikalık kontrol aralığı düzenlenebilir. Farklı bir URL için yeni site eklenir.
- Her kayıtlı siteyi kendi aralığında otomatik kontrol etme; yeni, güncellenen ve silinen siteleri worker yeniden başlatılmadan algılama.
- Kontrol zamanı, UP/DOWN, HTTP kodu, milisaniye cinsinden yanıt süresi ve varsa hata mesajını saklama.
- Dashboard ve site listesinde her sitenin son kontrolü. Dashboard'da henüz ölçülmeyen sitelerin sayısı.
- Site detayında son 100 kontrolün tablosu, yanıt süresi grafiği ve istatistikleri.

## Kullanılan teknolojiler

| Teknoloji | Görevi |
| --- | --- |
| Python 3.12, FastAPI | Web uygulaması ve HTML sayfa yolları |
| HTTPX | Worker'ın gerçek HTTP/HTTPS istekleri |
| APScheduler | Siteye özel periyodik kontrol işleri |
| PostgreSQL 17 | Siteler ve kontrol sonuçları için kalıcı veritabanı |
| SQLAlchemy, Alembic | ORM modelleri, oturum yönetimi ve şema migration'ı |
| Jinja2, Bootstrap, Chart.js | Sunucu tarafı şablonlar, arayüz ve geçmiş grafiği |
| Nginx | Kullanıcı isteklerini FastAPI'ye ileten ters vekil |
| Docker, Docker Compose | Dört servisin imaj, konteyner, ağ ve volume yönetimi |
| AWS EC2, Ubuntu 24.04 | Sistemin çalıştırıldığı bulut sanal makinesi |

## Uygulama Ekran Görüntüleri

Görüntüler 29 Kasım 2026 tarihinde AWS EC2 üzerinde çalışan final uygulamadan (`e0ccfffafb68a8fec20de23c12224a75b2d8cf24`) alınmıştır. Arayüzde geçmiş ölçümler de bulunabilir; aşağıdaki deney tabloları yalnızca belirtilen final deney pencerelerinden hesaplanmıştır. AWS hesap, adres ve kaynak kimliği alanları paylaşım için maskelenmiştir.

### Genel Bakış

![Final Dashboard: toplam 12 site, son kontrolde 11 UP ve 1 DOWN, henüz ölçülmeyen site sayısı](docs/screenshots/dashboard.png)

### Site Listesi

![Son HTTP durumu, yanıt süresi ve kontrol zamanı](docs/screenshots/site-listesi.png)

### Site Ekle

![Site adı, URL ve kontrol aralığı formu](docs/screenshots/site-ekle.png)

### Site Detayı

![PyPI: son 100 kontrolün istatistikleri](docs/screenshots/site-detay.png)

![PyPI: yanıt süresi grafiği ve kontrol geçmişi](docs/screenshots/yanit-grafigi.png)

### AWS ve Docker doğrulaması

![Final commit, dört Docker servisi ve anlık kaynak tüketimi](docs/screenshots/docker-aws.png)

![EC2 t3.small, Stockholm bölgesi ve 3/3 durum denetimi](docs/screenshots/aws-ec2.png)

![Security Group: 22 ve 80 numaralı gelen portlar tek IP ile sınırlı](docs/screenshots/aws-security-group.png)

![Final deneylerin zamanları, commit ve ham veri kayıt sayıları](docs/screenshots/deney-terminal.png)

## Mimari ve sanallaştırma

EC2 sanal makineyi, Docker ise uygulama bileşenlerinin konteyner izolasyonunu sağlar. Nginx istekleri FastAPI'ye iletir. `web` ve `worker` aynı Python imajından ayrı komutlarla çalışır. İki servis PostgreSQL'e `app_net` bridge ağı üzerinden bağlanır. PostgreSQL verisi `web-performance-monitor_postgres_data` adlı volume'de tutulur ve konteyner yeniden oluşturulduğunda korunur.

```mermaid
flowchart LR
    User["Kullanıcı"] -->|"HTTP :80"| SG["AWS Security Group"]
    subgraph EC2["AWS EC2 · Ubuntu 24.04 VM"]
        subgraph Net["Docker bridge ağı · app_net"]
            Nginx["nginx · :80"] -->|"web:8000"| Web["web · FastAPI"]
            Worker["worker · APScheduler / HTTPX"]
            DB["db · PostgreSQL :5432"]
            Web -->|"SQLAlchemy · son kontrol / son 100 kayıt"| DB
            Worker -->|"SQLAlchemy · kontrol kaydı"| DB
        end
        DB --> Volume[(postgres_data)]
    end
    SG --> Nginx
    Worker -->|"HTTP/HTTPS"| Sites["İzlenen internet siteleri"]
```

Nginx yerelde `127.0.0.1:8080` üzerinden erişilir. EC2 kurulumunda adres `.env` ile `0.0.0.0:80` olarak ayarlanır. PostgreSQL'in `5432` ve FastAPI'nin `8000` portları Docker ağı içinde kalır.

## İzleme iş akışı

```mermaid
flowchart TD
    A["FastAPI siteyi PostgreSQL'e kaydeder"] --> B["Worker zamanlanan işte site satırını kilitler"]
    B --> C{"URL ve DNS adresleri güvenli mi?"}
    C -->|"Evet"| D["HTTPX ile denetlenen IP'ye bağlan ve GET gönder"]
    C -->|"Hayır"| G["DOWN, hata açıklaması, NULL süre"]
    D -->|"Bağlantı hatası veya timeout"| G
    D -->|"HTTP yanıtı"| E{"Location içeren 3xx yanıtı mı?"}
    E -->|"Evet ve sınır aşılmadı"| C
    E -->|"Sınır aşıldı"| G
    E -->|"Hayır"| F["Durum kodu, ölçülen süre ve varsa HTTP hatası"]
    F --> H["Sonucu check_results tablosuna kaydet"]
    G --> H
    H --> I["Listede son kontrol, detayda son 100 kontrol"]
```

Worker'ın işleyişi aşağıdaki gibidir.

```text
zamanlayıcıyı başlat
her 5 saniyede:
    kayıtlı siteleri ve saniye cinsinden aralıklarını veritabanından oku
    eklenen ve aralığı değişen sitelerin işlerini ayarla
    silinen sitelerin işlerini kaldır
her site işi için (max_instances=1):
    site satırını kilitle, silinmişse çık
    kontrol zamanını kaydet
    her HTTP isteğinden önce URL'yi ve DNS yanıtlarını denetle
    ilk doğrulanmış IP'ye bağlan, yönlendirmeleri aynı denetimle takip et
    2xx/3xx → UP
    4xx/5xx → DOWN, durum kodunu, hata açıklamasını ve süreyi sakla
    ağ, timeout veya adres denetimi hatası → DOWN, kod ve süre NULL
    kod, süre ve varsa hatayı check_results tablosuna yaz
    beklenmeyen hatayı logla, worker döngüsünü sürdür
```

Worker site listesini **5 saniyede bir** yeniler. APScheduler her site işi için `max_instances=1` kullanır. PostgreSQL satır kilidi de aynı siteye ait kontrolleri sıralar. HTTPX'in **10 saniyelik** timeout ayarı HTTP işlemlerine uygulanır. Yönlendirme sınırı **5** adımdır.

## Veritabanı

Alembic `0001` migration'ı iki tabloyu oluşturur. `check_results.site_id` foreign key'i `ON DELETE CASCADE` kullanır. Site silindiğinde tüm kontrol geçmişi silinir.

```mermaid
erDiagram
    sites ||--o{ check_results : kaydeder
    sites {
        int id PK
        string name
        string url
        int check_interval_seconds
        datetime created_at
    }
    check_results {
        int id PK
        int site_id FK
        datetime checked_at
        boolean is_up
        int status_code
        int response_ms
        string error
    }
```

`check_interval_seconds` pozitif saniye değeridir. `status_code`, `response_ms` ve `error` boş kalabilir. Zaman alanları saat dilimi içerir. Mevcut `(site_id, checked_at)` indeksi site geçmişi sorgularını destekler. Dashboard ve liste sorgusunda site başına bir kontrol, detay sorgusunda en fazla 100 kontrol seçilir. İki sorgu da önce kontrol tarihini, tarih eşitse kontrol ID'sini büyükten küçüğe sıralar. Diğer kayıtlar veritabanında kalır.

### UML sınıf diyagramı

```mermaid
classDiagram
    class Site {
        +int id
        +str name
        +str url
        +int check_interval_seconds
        +datetime created_at
        +list~CheckResult~ check_results
    }
    class CheckResult {
        +int id
        +int site_id
        +datetime checked_at
        +bool is_up
        +int? status_code
        +int? response_ms
        +str? error
        +Site site
    }
    class SiteService {
        +list()
        +get(site_id)
        +detail(site)
        +create(name, url, interval)
        +update(site, name, interval)
        +delete(site)
    }
    class SiteWorker {
        +refresh()
        +run()
    }
    Site "1" -- "0..*" CheckResult
    SiteService ..> Site
    SiteService ..> CheckResult
    SiteWorker ..> Site
```

### Durum diyagramı

Yeni site UNKNOWN durumundadır. Durum, kaydedilen son kontrol sonucuna göre gösterilir.

```mermaid
stateDiagram-v2
    [*] --> UNKNOWN
    UNKNOWN --> UP: Başarılı kontrol
    UNKNOWN --> DOWN: Başarısız kontrol
    UP --> UP: Başarılı kontrol
    UP --> DOWN: Başarısız kontrol
    DOWN --> UP: Başarılı kontrol
    DOWN --> DOWN: Başarısız kontrol
```

## Ölçüm metrikleri

Son HTTP yanıtı **2xx veya 3xx** ise UP, **4xx veya 5xx** ise DOWN kaydedilir. HTTP hatalarında hata açıklaması ve ölçülen süre saklanır. Timeout, DNS, TLS ve bağlantı hatalarında kontrol DOWN olur, HTTP kodu ve yanıt süresi boş kalır.

Detay istatistikleri son 100 kayda bakar. **Başarılı kontrol oranı** = UP sayısı / toplam kontrol sayısı × 100. Ortalama, minimum, maksimum ve **p95** yalnızca süre ölçülmüş kontrolleri kapsar. Bunlara süre ölçülebilen HTTP hataları da dahildir. p95 sıralanan sürelerin `ceil(0,95 × adet)` konumundaki değeridir. Grafikte **0 ms** geçerli ölçüm olarak çizilir ve süresiz kontroller boşluk bırakır.

## Kurulum ve çalıştırma

Yerelde Docker Desktop ve Docker Compose, sunucuda Docker ve Compose gerekir. İlk kurulumda `.env.example` dosyasından `.env` oluşturup güçlü bir `POSTGRES_PASSWORD` belirleyin. Mevcut bir volume'deki PostgreSQL parolasını değiştirmek için veritabanı kullanıcısının parolası da güncellenmelidir.

**Windows PowerShell — yerel geliştirme**

```powershell
git clone https://github.com/bersudemir/web-performance-monitor.git
cd web-performance-monitor
Copy-Item .env.example .env  # yalnızca ilk kurulumda
# .env içinde POSTGRES_PASSWORD değerini belirleyin.
# NGINX_BIND_ADDRESS=127.0.0.1 ve NGINX_PORT=8080 bırakın.
docker compose up -d --build --wait
docker compose ps
Invoke-WebRequest http://127.0.0.1:8080/health
```

`http://127.0.0.1:8080/` Dashboard'a yönlendirir. `/health` FastAPI'nin yanıtını kontrol eder.

**Ubuntu 24.04 — AWS EC2**

```bash
git clone https://github.com/bersudemir/web-performance-monitor.git
cd web-performance-monitor
cp .env.example .env  # yalnızca ilk kurulumda
nano .env             # gerçek parolayı, NGINX_BIND_ADDRESS=0.0.0.0 ve NGINX_PORT=80 ayarlayın
sudo docker compose up -d --build --wait
sudo docker compose ps
curl http://127.0.0.1/health
```

EC2 Security Group'ta TCP 80 erişimini uygulama kullanıcılarının IP aralığıyla, SSH 22 erişimini yönetim IP'nizle sınırlayın. Dashboard, sunucunun genel IP'si veya DNS adıyla `http://<EC2-adresi>/` üzerinden açılır.

Mevcut kurulumun onaylı sürüme güncellenmesi ve gerektiğinde durdurulması için şu komutlar kullanılır. EC2'de Docker komutlarını `sudo` ile çalıştırın.

```bash
git pull --ff-only origin main
docker compose up -d --build --wait
docker compose logs --tail 50 web worker
docker compose down
```

`docker compose down` konteynerleri kaldırır ve volume'ü korur.

**Uyarı.** `docker compose down -v` PostgreSQL volume'ünü ve içindeki tüm veritabanı verilerini siler. Verileri korumak için `docker compose down` kullanın.

## Performans deneyleri

Final deneyleri **29 Kasım 2026** tarihinde AWS EC2 Stockholm (`eu-north-1`) bölgesindeki `t3.small` sanal makinede (2 vCPU, 2 GiB RAM, 20 GB EBS), Ubuntu 24.04 LTS ve Docker Compose ile yürütüldü. Üç senaryoda da aynı final uygulama commit'i (`e0ccfffafb68a8fec20de23c12224a75b2d8cf24`) ve nginx, web, worker, db servisleri kullanıldı.

### Deney yöntemi

12 site veritabanında korundu. D1'de 8, D2'de 10, D3'te 12 site 60 saniyelik kontrol aralığıyla izlendi. D1 ve D2'de kalan siteler silinmedi; kontrol aralıkları geçici olarak 3600 saniyeye alındı. Dolayısıyla senaryo sayıları toplam kayıtlı siteyi değil, dakikalık aktif hedef sayısını ifade eder.

| Senaryo | Dakikalık hedefler | Ölçüm penceresi (UTC) |
| --- | --- | --- |
| D1 (8) | Google, GitHub, Kocaeli Üniversitesi, Netflix, Microsoft, PostgreSQL, Docker, Python | 15:38:10–15:48:10 |
| D2 (10) | D1 + Mozilla, PyPI | 15:55:46–16:05:46 |
| D3 (12) | D2 + Django, Debian | 16:49:05–16:59:05 |

Her deneyden önce 65 saniye ısınma, ardından 10 dakika gözlem uygulandı. Başlangıç ve bitiş dahil 15 saniye arayla 41 Docker kaynak ölçümü seti alındı. Son ölçümden sonra 30 saniye beklenerek HTTP kayıtları başlangıç dahil, bitiş hariç UTC penceresine göre PostgreSQL'den çıkarıldı. Her deney için `commit.txt`, `zaman.txt`, `siteler.csv`, `http-sonuclari.csv` ve `kaynak.tsv` dosyaları saklandı. Her aktif site için 10 kontrol, her kaynak örneğinde dört konteyner kaydı doğrulandı. Toplam 300 HTTP kontrolü ve 492 konteyner kaynak kaydı elde edildi.

### Gerçek HTTP sonuçları

| Ölçüt | 8 site | 10 site | 12 site |
| --- | ---: | ---: | ---: |
| Toplam kontrol | 80 | 100 | 120 |
| Başarılı kontrol | 70 | 90 | 110 |
| Başarısız kontrol | 10 | 10 | 10 |
| Başarı oranı | %87,50 | %90,00 | %91,67 |
| Hata oranı | %12,50 | %10,00 | %8,33 |
| Geçerli süre kaydı | 70 | 90 | 110 |
| Ortalama yanıt süresi | 241,66 ms | 180,56 ms | 177,71 ms |
| Minimum | 30 ms | 24 ms | 25 ms |
| Maksimum | 1224 ms | 897 ms | 1282 ms |
| p95 | 972 ms | 762 ms | 968 ms |

Başarı oranı = UP / toplam kontrol × 100; hata oranı = DOWN / toplam kontrol × 100. Süre istatistikleri NULL olmayan `response_ms` değerlerinden, p95 nearest-rank yöntemiyle hesaplandı. 30 başarısız kontrolün tamamı Kocaeli Üniversitesi hedefine ait `SSL: UNSAFE_LEGACY_RENEGOTIATION_DISABLED` hatasıdır; diğer 270 kontrol HTTP 200 sonucunu verdi. Bu hata hedefin herkes için kapalı olduğunu göstermez ve güvenlik doğrulaması gevşetilmemiştir.

### Site bazında ortalama yanıt süreleri (ms)

| Hedef | D1 | D2 | D3 |
| --- | ---: | ---: | ---: |
| Google | 136,3 | 132,9 | 125,3 |
| GitHub | 100,0 | 88,6 | 84,7 |
| Kocaeli Üniversitesi | TLS hatası | TLS hatası | TLS hatası |
| Netflix | 982,9 | 775,2 | 988,2 |
| Microsoft | 196,9 | 198,3 | 162,2 |
| PostgreSQL | 187,9 | 222,7 | 227,3 |
| Docker | 48,0 | 48,7 | 48,0 |
| Python | 39,6 | 43,2 | 43,7 |
| Mozilla | — | 89,4 | 90,2 |
| PyPI | — | 26,0 | 26,6 |
| Django | — | — | 35,0 |
| Debian | — | — | 123,6 |
| Ortak 8 hedefin geçerli süre ortalaması | 241,66 | 215,66 | 239,91 |

Ortak hedeflerin karşılaştırmasında her senaryoda 70 geçerli süre bulunur. Kocaeli Üniversitesi için süre kaydedilmemiştir. Yeni hedeflerin hızlı yanıtları genel ortalamayı düşürmektedir; site sayısının artması doğrudan bir hızlanma olarak yorumlanamaz.

### Gerçek kaynak tüketimi

| Ölçüt | 8 site | 10 site | 12 site |
| --- | ---: | ---: | ---: |
| Ortalama toplam RAM | 189,33 MiB | 190,00 MiB | 187,60 MiB |
| Maksimum toplam RAM | 201,52 MiB | 202,21 MiB | 193,41 MiB |
| Ortalama toplam CPU | %7,49 | %6,94 | %8,88 |
| Maksimum toplam CPU | %37,57 | %45,34 | %42,90 |
| Worker ortalama RAM | 68,42 MiB | 69,24 MiB | 73,33 MiB |
| Kaynak ölçüm seti | 41 | 41 | 41 |
| Konteyner kayıt sayısı | 164 | 164 | 164 |

Dört konteynerin her ölçüm zamanındaki CPU ve RAM değerleri toplandı; bu 41 toplamın ortalaması ve en yüksek örneği hesaplandı. Docker CPU değerleri anlık örneklerdir, VM'nin sürekli toplam CPU kullanımıyla özdeş değildir. RAM değerleri işletim sistemini değil dört konteyneri kapsar.

| Servis ortalama RAM | D1 | D2 | D3 |
| --- | ---: | ---: | ---: |
| Nginx | 4,39 MiB | 4,39 MiB | 2,93 MiB |
| Web | 66,67 MiB | 66,43 MiB | 67,02 MiB |
| Worker | 68,42 MiB | 69,24 MiB | 73,33 MiB |
| PostgreSQL | 49,84 MiB | 49,94 MiB | 44,33 MiB |

### Worker ağ trafiği artışı

| Ölçüt | 8 site | 10 site | 12 site |
| --- | ---: | ---: | ---: |
| Gelen trafik artışı | 3,19 MB | 3,51 MB | 3,60 MB |
| Giden trafik artışı | 0,43 MB | 0,51 MB | 0,58 MB |

Ağ değerleri Docker'ın yuvarlanmış kümülatif NET I/O sayaçlarının ilk ve son ölçümleri arasındaki yaklaşık farktır.

### Değerlendirme ve sınırlamalar

- Üç senaryoda beklenen HTTP kayıt sayıları elde edildi. Worker ortalama RAM kullanımı 8'den 12 dakikalık hedefe geçerken yaklaşık %7,17 arttı; dört konteyner toplam ortalama RAM kullanımı 187,60–190,00 MiB aralığında kaldı.
- Ortalama HTTP yanıt süresi tek başına üst kuyruk gecikmelerini temsil etmez. D3'te ortalama 177,71 ms iken p95 968 ms'dir.
- Başarı oranındaki artışın nedeni sabit 10 başarısız kontrole karşı başarılı hedef sayısının artmasıdır; uygulama güvenilirliğinde nedensel bir artış kanıtlanmamıştır.
- Hedef kümeleri ve ölçüm saatleri farklıdır. Dış ağ koşulları, hedef sunucu yükü ve EC2 CPU kredileri ayrı kontrol edilmemiştir. Senaryolar birer kez, onar dakika yürütülmüştür; azami kapasite veya uzun dönem kararlılığı belirlenmemiştir.
- VM ile Docker arasında ayrı bir karşılaştırma sistemi ölçülmediği için sanallaştırma performans üstünlüğü iddia edilmez. Ölçüm, tarayıcı sayfa yükleme süresi veya Core Web Vitals değil, HTTP yanıt başlıklarına kadar geçen süredir.

## Test ve sorun giderme

Testleri yerelde `tests/compose.test.yaml` ile çalıştırın. Bu yapılandırma ayrı Compose projesi, PostgreSQL veritabanı ve volume kullanır. Worker kapalıdır ve testlerdeki HTTP yanıtları taklit edilir.

```powershell
$testCompose = @('--env-file', '.env.example', '-f', 'compose.yaml', '-f', 'tests/compose.test.yaml')
docker compose @testCompose --progress plain build --no-cache web
docker compose @testCompose up -d --wait db web
docker compose @testCompose exec -T web python -m pip check
docker compose @testCompose exec -T web python -m alembic current
docker compose @testCompose exec -T web python -m alembic check
docker compose @testCompose exec -T web python -m unittest discover -s tests -v
docker compose @testCompose down
```

Yerel temiz build tamamlandı. `pip check` bağımlılık hatası bulmadı. Alembic `0001 (head)` sürümünü gösterdi ve yeni migration işlemi bulmadı. **11 unittest testi geçti.** Starlette, test istemcisinde HTTPX kullanımı için bir kullanım dışı bırakma uyarısı verdi. Nginx üzerinden ana sayfa yönlendirmesi de doğrulandı. Ayrı test konteynerleri kaldırılıp yeniden oluşturulduğunda aynı site ve HTTP kontrol kaydı volume'den okundu. [Terminal çıktıları](docs/final-verification.log)

- Servis durumunu `docker compose ps` ve `docker compose logs --tail 100 web worker db nginx` ile inceleyin.
- Veritabanı bağlantısı kesilirse `db:5432` adresini, `.env` ayarlarını ve mevcut veritabanı kullanıcısının parolasını kontrol edin.
- Bir hedefin DNS, TLS veya bağlantı hatası site detayında görünür. Erişimi worker'ın çalıştığı ağdan kontrol edin.

## Proje yapısı

```text
.
├── app/
│   ├── main.py                  # FastAPI uygulaması
│   ├── worker.py                # Bağımsız APScheduler süreci
│   ├── application/sites.py     # Site işlemleri ve ekran verisi
│   ├── infrastructure/
│   │   ├── config.py            # .env ve bağlantı ayarları
│   │   ├── database.py          # SQLAlchemy engine/oturum
│   │   ├── models.py            # Site ve CheckResult ORM modelleri
│   │   └── http_check.py        # HTTPX ölçümü ve adres denetimi
│   └── presentation/
│       ├── pages.py             # HTML yolları ve form işlemleri
│       ├── templates/           # Dashboard, site listesi/formu/detayı
│       └── static/              # Mevcut CSS ve grafik JavaScript'i
├── migrations/                  # Alembic ortamı ve 0001 migration'ı
├── nginx/default.conf          # Nginx → web ters vekil ayarı
├── tests/                      # unittest testleri ve ayrı Compose yapılandırması
├── docs/                       # Ekran görüntüleri ve yerel terminal çıktıları
├── Dockerfile                  # Python 3.12 uygulama imajı
├── compose.yaml                # nginx, web, worker, db; ağ ve volume
├── .dockerignore               # İmaj bağlamından çıkarılan dosyalar
├── .env.example                # Ortam değişkeni şablonu
├── alembic.ini                 # Migration yapılandırması
└── requirements.txt            # Python bağımlılıkları
```

## Güvenlik ve sınırlamalar

- Worker her yönlendirme hedefini ve DNS'in döndürdüğü tüm IP'leri denetler. Özel, yerel, link-local, loopback, multicast ve ayrılmış adresleri engeller. HTTPX ortam proxy'leri kapalıdır.
- DNS pinning, bağlantıyı ilk doğrulanmış IP'ye kurar ve TLS doğrulamasında özgün alan adını kullanır. İlk IP'ye bağlantı kurulamazsa diğer IP'ler denenmez. Bu kod HTTPX 0.28.1 ve httpcore 1.0.9'un dahili bağlantı API'sini kullanır.
- Ölçümler worker'ın ağından yapılır. DNS, bağlantı ve yönlendirme adımları nedeniyle kontrolün toplam süresi 10 saniyeyi aşabilir. Geçmiş kayıtları saklandığı için veritabanı zamanla büyür.
- Web arayüzünde kimlik doğrulama ve HTTPS sonlandırması bulunmaz. Bootstrap ve Chart.js tarayıcıda CDN erişimi gerektirir. Gerçek ortam ayarları ve anahtarlar yerelde tutulur.
