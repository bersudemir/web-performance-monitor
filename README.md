# Web Performans İzleme Sistemi

Web sitelerinin erişilebilirliğini ve HTTP yanıt süresini belirli aralıklarla ölçen, sonuçları PostgreSQL'de saklayan ve web arayüzünde gösteren bir izleme sistemidir. Kocaeli Üniversitesi Bilişim Sistemleri Mühendisliği Bölümü TBL345 Bulut Bilişimde Sanallaştırma Teknolojilerine Giriş dersi kapsamında geliştirilmiştir. Uygulama AWS EC2 üzerinde Docker Compose ile çalıştırılmıştır.

## Özellikler

- Site ekleme, listeleme, düzenleme ve silme. Site adı ve kontrol aralığı değiştirilebilir; farklı URL için yeni kayıt oluşturulur.
- 1, 5, 10, 15, 30 veya 60 dakikalık otomatik HTTP kontrolleri.
- UP/DOWN durumu, HTTP kodu, yanıt süresi, kontrol zamanı ve hata bilgisi.
- Genel bakış ekranı, kontrol geçmişi, başarı oranı ve yanıt süresi grafiği.
- Son 100 kontrol üzerinden ortalama, minimum, maksimum ve p95 hesaplama. Yeni sonuçları görmek için sayfa yenilenir.

## Kullanılan teknolojiler

| Teknoloji | Görevi |
| --- | --- |
| Python 3.12, FastAPI | Web uygulaması |
| HTTPX, APScheduler | HTTP kontrolleri ve zamanlama |
| PostgreSQL 17 | Kalıcı veri saklama |
| SQLAlchemy, Alembic | ORM ve veritabanı şema yönetimi |
| Jinja2, Bootstrap, Chart.js | Web arayüzü ve grafikler |
| Nginx | Ters vekil sunucu |
| Docker, Docker Compose | Konteyner, ağ ve volume yönetimi |
| AWS EC2, Ubuntu 24.04 LTS | Bulut sanal makinesi |

## Uygulama ekran görüntüleri

Görüntüler 29 Kasım 2026 tarihinde AWS EC2 üzerinde çalışan uygulamadan alınmıştır. AWS hesap ve kaynak kimlikleri maskelenmiştir.

### Genel bakış

![Dashboard: toplam 12 site, 11 UP ve 1 DOWN](docs/screenshots/dashboard.png)

### Site listesi

![Son HTTP durumu, yanıt süresi ve kontrol zamanı](docs/screenshots/site-listesi.png)

### Site ekleme

![Site adı, URL ve kontrol aralığı formu](docs/screenshots/site-ekle.png)

### Site detayı ve performans grafiği

![PyPI: son 100 kontrolün istatistikleri](docs/screenshots/site-detay.png)

![PyPI: yanıt süresi grafiği ve kontrol geçmişi](docs/screenshots/yanit-grafigi.png)

### AWS ve Docker

![Dört Docker servisi ve kaynak tüketimi](docs/screenshots/docker-aws.png)

![EC2 t3.small, Stockholm bölgesi ve 3/3 durum denetimi](docs/screenshots/aws-ec2.png)

![Security Group: 22 ve 80 numaralı portlar tek IP ile sınırlı](docs/screenshots/aws-security-group.png)

![Deney zamanları ve ham veri kayıt sayıları](docs/screenshots/deney-terminal.png)

## Mimari ve sanallaştırma

AWS EC2 sunucu sanallaştırmasını, Docker ise uygulama bileşenlerinin izolasyonunu sağlar. Docker Compose dört servisi yönetir:

| Servis | Görevi |
| --- | --- |
| `nginx` | HTTP isteklerini web servisine iletir. |
| `web` | FastAPI ile arayüz ve site yönetimini sağlar. |
| `worker` | Arka planda periyodik HTTP kontrolleri yapar. |
| `db` | PostgreSQL ile site bilgilerini ve ölçümleri saklar. |

Web ve worker aynı Python imajından farklı komutlarla çalışır. Servisler `app_net` bridge ağı üzerinden haberleşir. PostgreSQL verileri EBS disk üzerindeki `web-performance-monitor_postgres_data` adlı Docker volume'ünde saklanır; konteynerler yeniden oluşturulduğunda korunur.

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
        DB --> Volume[(postgres_data · EBS)]
    end
    SG --> Nginx
    Worker -->|"HTTP/HTTPS"| Sites["İzlenen internet siteleri"]
```

## İzleme iş akışı

Worker, site ayarlarını beş saniyede bir yeniler; HTTP kontrolleri ise her sitenin kendi kontrol aralığında yapılır. APScheduler ve PostgreSQL satır kilidi aynı siteye ait eşzamanlı kontrolleri sınırlar.

```mermaid
flowchart TD
    A["FastAPI siteyi PostgreSQL'e kaydeder"] --> B["Worker zamanlanan işte site satırını kilitler"]
    B --> B1{"Site mevcut mu?"}
    B1 -->|"Hayır"| X["İşi bitir"]
    B1 -->|"Evet"| C{"URL ve DNS adresleri güvenli mi?"}
    C -->|"Evet"| D["HTTPX ile denetlenen IP'ye bağlan ve GET gönder"]
    C -->|"Hayır"| G["DOWN, hata açıklaması, NULL kod/süre"]
    D -->|"Bağlantı hatası veya timeout"| G
    D -->|"HTTP yanıtı"| E{"Location içeren 3xx yanıtı mı?"}
    E -->|"Evet ve sınır aşılmadı"| C
    E -->|"Sınır aşıldı"| G
    E -->|"Hayır"| F["2xx/3xx UP; 4xx/5xx DOWN; kod ve süre"]
    F --> H["Sonucu check_results tablosuna kaydet"]
    G --> H
    H --> I["Listede son kontrol, detayda son 100 kontrol"]
```

### Sözde kod

```text
zamanlayıcıyı başlat
her 5 saniyede site listesini oku ve işleri güncelle
her zamanlanan site işi için:
    site satırını kilitle; site yoksa çık
    kontrol zamanını kaydet
    URL ve DNS adreslerini doğrula
    doğrulanan IP'ye GET isteği gönder
    yönlendirmeleri yeniden doğrula (en çok 5)
    2xx/3xx ise UP; 4xx/5xx ise DOWN, kodu ve süreyi kaydet
    bağlantı veya adres hatasında kod/süre NULL, durum DOWN
    sonucu ve varsa hata açıklamasını veritabanına yaz
    beklenmeyen hatayı logla ve çalışmaya devam et
```

## Veritabanı ve modelleme

Alembic `0001` migration'ı iki tabloyu oluşturur. Bir siteye birden fazla kontrol kaydı bağlanabilir. `ON DELETE CASCADE` sayesinde site silindiğinde geçmişi de silinir. Arayüz son 100 kontrolü gösterse de eski kayıtlar veritabanında kalır.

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

- 2xx/3xx yanıtları UP, 4xx/5xx yanıtları DOWN olarak kaydedilir. HTTP hatalarında süre saklanır; DNS, TLS, bağlantı ve timeout hatalarında kod ve süre NULL kalır.
- Başarı oranı = başarılı kontrol / toplam kontrol × 100. Hata oranı aynı şekilde başarısız kontrollerden hesaplanır. Bu oranlar kesintisiz uptime ölçümü değildir.
- Yanıt süresi, DNS çözümlemesi, bağlantı ve yönlendirmeler dahil HTTP yanıt başlıklarının alınmasına kadar geçen süreyi kapsar. Tam sayfa yükleme süresi ölçülmez.
- Ortalama, minimum, maksimum ve p95, NULL olmayan sürelerden hesaplanır. p95 sıralanmış n ölçümün `ceil(0,95 × n)` konumundaki değerdir.

## Kurulum ve çalıştırma

İlk kurulumda `.env.example` dosyasından `.env` oluşturun ve güçlü bir `POSTGRES_PASSWORD` belirleyin. Mevcut PostgreSQL volume'ünde parola değiştirilecekse veritabanı kullanıcısının parolası da güncellenmelidir.

### Windows PowerShell

Git, Docker Desktop ve Docker Compose gereklidir.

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

Arayüz: `http://127.0.0.1:8080/`

### AWS EC2 — Ubuntu 24.04

Ubuntu 24.04 LTS çalıştıran EC2 sanal makinesi, SSH anahtarı, Git, Docker Engine ve Compose eklentisi gereklidir. Docker kurulumu için [resmî Ubuntu rehberi](https://docs.docker.com/engine/install/ubuntu/) kullanılabilir.

Security Group'ta SSH (22) ve HTTP (80) erişimini izinli IP adresleriyle sınırlandırın. Deney ortamında bu portlar yönetim IP'sine (`/32`) açılmıştır. FastAPI (8000) ve PostgreSQL (5432) portları dışarı yayımlanmaz. Worker için çıkış trafiğine izin verilir.

Kendi anahtar dosyanızın yolunu ve EC2 adresini kullanarak SSH ile bağlanın:

```bash
ssh -i "anahtar.pem" ubuntu@EC2_IP_ADRESI
```

Sunucuda:

```bash
git clone https://github.com/bersudemir/web-performance-monitor.git
cd web-performance-monitor
cp .env.example .env  # yalnızca ilk kurulumda
nano .env             # güçlü parola, NGINX_BIND_ADDRESS=0.0.0.0, NGINX_PORT=80
sudo docker compose up -d --build --wait
sudo docker compose ps
curl http://127.0.0.1/health
```

Arayüz, izinli istemcide EC2'nin genel IP adresi üzerinden HTTP ile açılır. `/health` uç noktası web servisinin yanıt verdiğini kontrol eder. EC2 yeniden başlatıldığında genel IP değişebilir.

### Güncelleme ve durdurma

Güncelleme için:

```bash
git pull --ff-only origin main
docker compose up -d --build --wait
```

Servisleri incelemek ve gerektiğinde durdurmak için:

```bash
docker compose ps
docker compose logs --tail 50 web worker
docker compose down
```

EC2 üzerinde Docker komutlarını `sudo` ile çalıştırın. `docker compose down` volume'ü korur. **`docker compose down -v` veritabanı volume'ünü ve verileri siler.** EC2 durdurulursa EBS depolama korunur; depolama ücreti devam edebilir.

## Performans deneyleri

Deneyler 29 Kasım 2026 tarihinde Stockholm (`eu-north-1`, `eu-north-1c`) bölgesindeki AWS EC2 `t3.small` sanal makinesinde (2 vCPU, 2 GiB RAM, 20 GB EBS) aynı [uygulama sürümü (`e0ccfff`)](https://github.com/bersudemir/web-performance-monitor/tree/e0ccfffafb68a8fec20de23c12224a75b2d8cf24) ile gerçekleştirilmiştir.

### Deney yöntemi

Veritabanındaki 12 site korunmuş, D1'de 8, D2'de 10 ve D3'te 12 hedefin kontrol aralığı 60 saniye olarak ayarlanmıştır. Diğer hedeflerin aralığı 3600 saniyeye çıkarılmıştır. Her senaryoda 65 saniye ısınma, 10 dakika gözlem ve yaklaşık 15 saniyelik aralıklarla 41 Docker kaynak ölçümü uygulanmıştır. Son ölçümden 30 saniye sonra ilgili UTC zaman penceresindeki HTTP kayıtları PostgreSQL'den alınmıştır.

| Senaryo | Dakikalık hedef sayısı | Ölçüm penceresi (UTC) |
| --- | ---: | --- |
| D1 | 8 | 15:38:10–15:48:10 |
| D2 | 10 | 15:55:46–16:05:46 |
| D3 | 12 | 16:49:05–16:59:05 |

### Deney sonuçları

| Ölçüt | D1 (8) | D2 (10) | D3 (12) |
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

| Kaynak kullanımı | D1 (8) | D2 (10) | D3 (12) |
| --- | ---: | ---: | ---: |
| Ortalama toplam CPU | %7,49 | %6,94 | %8,88 |
| Maksimum toplam CPU | %37,57 | %45,34 | %42,90 |
| Ortalama toplam RAM (MiB) | 189,33 | 190,00 | 187,60 |
| Maksimum toplam RAM (MiB) | 201,52 | 202,21 | 193,41 |
| Worker ortalama RAM (MiB) | 68,42 | 69,24 | 73,33 |
| Worker gelen ağ trafiği (MB) | 3,19 | 3,51 | 3,60 |
| Worker giden ağ trafiği (MB) | 0,43 | 0,51 | 0,58 |

CPU ve RAM değerleri dört konteynerin her örnekleme anındaki toplamından hesaplanmıştır; tüm VM'nin kaynak kullanımı değildir. Ağ trafiği, kümülatif sayaçların ilk ve son ölçümleri arasındaki yaklaşık farktır.

### Değerlendirme

Toplam 300 HTTP kontrolü ve 492 konteyner kaynak kaydı elde edilmiştir. Başarısız 30 kontrolün tamamı Kocaeli Üniversitesi hedefine ait TLS bağlantı hatasıdır (`SSL: UNSAFE_LEGACY_RENEGOTIATION_DISABLED`). Bu, sitenin herkes için kapalı olduğunu göstermez. Diğer 270 kontrol HTTP 200 yanıtı vermiştir.

Dakikalık hedef sayısı 8'den 12'ye çıkarken worker ortalama belleği yaklaşık %7,17 artmış, toplam konteyner belleği benzer düzeyde kalmıştır. Başarı oranındaki artış, başarısız kontrol sayısı sabit kalırken başarılı hedef sayısının artmasından kaynaklanır. Eklenen hızlı hedefler genel yanıt süresi ortalamasını düşürmüştür; bu, site sayısı arttıkça sistemin hızlandığını göstermez.

Senaryolar farklı hedef kümeleriyle birer kez ve on dakika yürütülmüştür. Uzun dönem kararlılığı, azami kapasite veya Docker'ın VM'ye göre performans üstünlüğü bu deneylerle belirlenmemiştir. Ayrıntılı site ve servis bazlı sonuçlar proje raporunda yer alır.

### Ham deney verileri

[final-deneyler/](final-deneyler/) klasöründe üç deneyin orijinal verileri ve [ölçüm betiği](final-deneyler/olcum.sh) bulunur.

| Dosya | İçerik |
| --- | --- |
| `commit.txt` | Uygulama sürümü |
| `zaman.txt` | Deney başlangıç ve bitiş zamanı |
| `siteler.csv` | Hedefler ve kontrol aralıkları |
| `http-sonuclari.csv` | HTTP kontrol kayıtları |
| `kaynak.tsv` | CPU, RAM, ağ/disk I/O ve PIDS ölçümleri |

Ölçümleri tekrarlamak için EC2'de `~/web-performance-monitor` dizinindeki çalışan Compose ortamında hedef aralıklarını ayarladıktan sonra `bash final-deneyler/olcum.sh 8` komutu kullanılabilir. Betik aralıkları değiştirmez; yeni sonuçları `~/final-deneyler/` altında saklar.

## Testler

Testler ayrı bir PostgreSQL veritabanı ve volume ile yerelde yürütülür. Worker servisi kapalıdır; HTTP yanıtları testlerde taklit edilir.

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

**11 unittest testi başarılıdır** (2 veritabanı, 4 izleme, 5 web sayfası). İmaj oluşturma, bağımlılık ve migration kontrolleri, Nginx yönlendirmesi ve volume kalıcılığı doğrulanmıştır. [Test çıktıları](docs/final-verification.log).

## Proje yapısı

```text
.
├── app/
│   ├── main.py
│   ├── worker.py
│   ├── application/sites.py
│   ├── infrastructure/         # Veritabanı, modeller ve HTTP kontrolleri
│   └── presentation/           # Web yolları, şablonlar ve statik dosyalar
├── migrations/                 # Alembic migration
├── nginx/default.conf
├── tests/                       # Otomatik testler
├── docs/                        # Ekran görüntüleri ve test çıktıları
├── final-deneyler/              # Ham ölçümler ve ölçüm betiği
├── Dockerfile
├── compose.yaml
├── .env.example
├── .dockerignore
├── .gitignore
├── alembic.ini
├── requirements.txt
└── README.md
```

## Güvenlik ve sınırlamalar

- Worker özel ve yerel IP adreslerini engeller; her yönlendirmede DNS adresleri denetlenir ve ilk doğrulanan IP'ye bağlanılır (DNS pinning).
- HTTPX'in 10 saniyelik timeout ayarı HTTP işlemlerine uygulanır; tüm kontrol DNS ve yönlendirmeler nedeniyle daha uzun sürebilir.
- Tek VM ve tek worker kullanılır. Geçmiş kayıtlar nedeniyle veritabanı zamanla büyüyebilir.
- Web arayüzünde kimlik doğrulama ve HTTPS sonlandırma yoktur; herkese açık üretim ortamı olarak kullanılmamalıdır. Bootstrap ve Chart.js için tarayıcının CDN erişimi gerekir.
- Gerçek `.env` dosyasını, parolaları ve SSH anahtarlarını paylaşmayın.
