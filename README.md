# Web Performans İzleme Sistemi

Bu proje, web sitelerinin **erişilebilirliğini ve HTTP yanıt süresini** belirli aralıklarla izler. Kullanıcı hedef siteleri web arayüzünden yönetir; worker gerçek HTTP isteklerinin sonuçlarını PostgreSQL'e kaydeder. Proje, Kocaeli Üniversitesi Bilişim Sistemleri Mühendisliği Bölümünün TBL345 Bulut Bilişimde Sanallaştırma Teknolojilerine Giriş dersi için geliştirilmiştir. Deneyler Ubuntu 24.04 LTS çalıştıran AWS EC2 üzerinde Docker Compose ile yapılmıştır.

Ölçülen süre, DNS çözümlemesi, bağlantı ve varsa yönlendirmeler dahil HTTP yanıt başlıklarının alınmasına kadar geçen süredir. Tam sayfa yüklenme süresi ve Core Web Vitals ölçülmez.

**Sürüm bilgisi:** Üç deneyde kullanılan [final uygulama sürümü](https://github.com/bersudemir/web-performance-monitor/tree/e0ccfffafb68a8fec20de23c12224a75b2d8cf24) `e0ccfffafb68a8fec20de23c12224a75b2d8cf24` commit'idir. Sonraki `1649073` commit'inde README ve ekran görüntüleri güncellenmiş, uygulama ve test kodları değişmemiştir. Bu son dokümantasyon güncellemesi de deney sonuçlarını değiştirmez.

## Özellikler

- Site ekleme, listeleme ve silme; site adı ile 1, 5, 10, 15, 30 veya 60 dakikalık kontrol aralığını düzenleme. URL değişikliği için yeni site eklenir.
- Kayıtlı siteleri belirlenen aralıklarla otomatik kontrol etme; eklenen, güncellenen ve silinen siteleri worker yeniden başlatılmadan algılama.
- Kontrol zamanı, UP/DOWN, HTTP kodu, milisaniye cinsinden yanıt süresi ve hata mesajını saklama.
- Dashboard ve site listesinde son kontrol sonuçlarını gösterme; henüz ölçülmeyen siteleri ayrı sayma.
- Site detayında son 100 kontrolün tablosu, yanıt süresi grafiği ve istatistiklerini gösterme. Yeni sonuçlar için sayfa yenilenir.

## Kullanılan teknolojiler

| Teknoloji | Görevi |
| --- | --- |
| Python 3.12, FastAPI | Web uygulaması ve HTML sayfa yolları |
| HTTPX | Worker'ın gerçek HTTP/HTTPS istekleri |
| APScheduler | Siteye özel periyodik kontrol işleri |
| PostgreSQL 17 | Siteler ve kontrol sonuçları için kalıcı veritabanı |
| SQLAlchemy, Alembic | ORM, oturum yönetimi ve veritabanı şema migration'ı |
| Jinja2, Bootstrap, Chart.js | HTML şablonları, arayüz ve geçmiş grafiği |
| Nginx | Kullanıcı isteklerini FastAPI'ye ileten ters vekil |
| Docker, Docker Compose | Dört servisin imaj, konteyner, ağ ve volume yönetimi |
| AWS EC2, Ubuntu 24.04 LTS | Uygulamanın çalıştırıldığı bulut sanal makinesi |

## Uygulama ekran görüntüleri

Aşağıdaki görüntüler 29 Kasım 2026 tarihinde AWS EC2 üzerinde çalışan final uygulamadan (`e0ccfff`) alınmıştır. Arayüz eski ölçümleri de içerir; deney tabloları yalnızca belirtilen final deney pencerelerinden hesaplanmıştır. AWS hesap, adres ve kaynak kimliği alanları paylaşım için maskelenmiştir.

### Genel Bakış

![Final dashboard: toplam 12 site, 11 UP ve 1 DOWN](docs/screenshots/dashboard.png)

### Site Listesi

![Son HTTP durumu, yanıt süresi ve kontrol zamanı](docs/screenshots/site-listesi.png)

### Site Ekle

![Site adı, URL ve kontrol aralığı formu](docs/screenshots/site-ekle.png)

### Site Detayı

![PyPI: son 100 kontrolün istatistikleri](docs/screenshots/site-detay.png)

![PyPI: yanıt süresi grafiği ve kontrol geçmişi](docs/screenshots/yanit-grafigi.png)

### AWS ve Docker doğrulaması

![Final commit, dört Docker servisi ve kaynak tüketimi](docs/screenshots/docker-aws.png)

![EC2 t3.small, Stockholm bölgesi ve 3/3 durum denetimi](docs/screenshots/aws-ec2.png)

![Security Group: 22 ve 80 numaralı portlar tek IP ile sınırlı](docs/screenshots/aws-security-group.png)

![Final deney zamanları, commit ve ham veri kayıt sayıları](docs/screenshots/deney-terminal.png)

## Mimari ve sanallaştırma

AWS EC2 sunucu sanallaştırmasını, Docker ise uygulama bileşenlerinin konteyner düzeyinde ayrılmasını sağlar. Nginx istekleri FastAPI'ye iletir. `web` ve `worker` aynı Python imajından farklı komutlarla çalışır. İkisi PostgreSQL'e `app_net` bridge ağı üzerinden bağlanır. PostgreSQL verileri EBS üzerinde `web-performance-monitor_postgres_data` adlı Docker volume'ünde tutulur; konteyner yeniden oluşturulduğunda korunur. Bridge ağı ve volume, ağ ve depolama soyutlamasına örnektir.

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

Nginx yerelde `127.0.0.1:8080` üzerinden erişilir. EC2 üzerinde `.env` ile `0.0.0.0:80` olarak ayarlanır. PostgreSQL'in `5432` ve FastAPI'nin `8000` portları Docker ağı içinde kalır. Tek VM ve tek worker kullanıldığı için otomatik yatay ölçeklendirme veya yüksek erişilebilirlik sağlanmaz.

## İzleme iş akışı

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

```text
zamanlayıcıyı başlat
her 5 saniyede:
    kayıtlı siteleri ve saniye cinsinden kontrol aralıklarını oku
    yeni veya değişen işleri ayarla, silinen işleri kaldır
her zamanlanan site işi için (max_instances=1):
    site satırını kilitle; silinmişse çık
    kontrol zamanını kaydet
    URL'yi ve DNS yanıtlarını doğrula
    ilk doğrulanmış IP'ye bağlan, HTTP GET gönder
    yönlendirmeleri yeniden doğrula (en çok 5)
    2xx/3xx ise UP; 4xx/5xx ise DOWN, kod ve süreyi sakla
    ağ, timeout veya adres denetimi hatasında DOWN, kod/süre NULL
    sonucu ve varsa hata açıklamasını check_results tablosuna yaz
    beklenmeyen hatayı logla; worker döngüsünü sürdür
```

Worker site listesini **5 saniyede bir** yeniler. APScheduler `max_instances=1` ile aynı site için eşzamanlı işleri sınırlar; PostgreSQL satır kilidi aynı siteye ait kontrolleri sıralar. HTTPX'in 10 saniyelik timeout ayarı HTTP işlemlerine uygulanır; toplam kontrol süresi DNS ve yönlendirmeler nedeniyle daha uzun olabilir. Yönlendirme sınırı beş adımdır.

## Veritabanı

Alembic `0001` migration'ı iki tablo oluşturur. `check_results.site_id` yabancı anahtarı `ON DELETE CASCADE` kullanır. Site silindiğinde kontrol geçmişi de silinir.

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

`check_interval_seconds` pozitif saniye değeridir. `status_code`, `response_ms` ve `error` boş kalabilir. Zaman alanları saat dilimi içerir. `(site_id, checked_at)` indeksi geçmiş sorgularını destekler. Dashboard ve liste site başına en son kontrolü, detay sayfası son 100 kontrolü okur; sıralama kontrol tarihi ve tarih eşitse kontrol ID'si üzerinden büyükten küçüğe yapılır. Diğer kayıtlar veritabanında kalır.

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

Yeni site UNKNOWN durumundadır. Son kaydedilen kontrol sonucuna göre UP veya DOWN görünür.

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

Son HTTP yanıtı 2xx veya 3xx ise UP, 4xx veya 5xx ise DOWN kaydedilir. HTTP hatalarında kod, hata açıklaması ve süre saklanır. Timeout, DNS, TLS ve bağlantı hatalarında kod ve süre NULL kalır.

- Başarı oranı = UP sayısı / toplam kontrol sayısı × 100. Hata oranı = DOWN sayısı / toplam kontrol sayısı × 100. Bunlar ölçüm anlarındaki oranlardır, kesintisiz uptime ölçümü değildir.
- Ortalama, minimum, maksimum ve p95 yalnızca geçerli süreler üzerinden hesaplanır; süre ölçülebilen HTTP hataları da dahildir.
- p95, küçükten büyüğe sıralanmış n sürenin `ceil(0,95 × n)` konumundaki değeridir. Detay istatistikleri son 100 kontrolü kapsar. Grafikte 0 ms geçerli ölçüm, süresiz kontroller boşluk olarak gösterilir.

## Kurulum ve çalıştırma

İlk kurulumda `.env.example` dosyasından `.env` oluşturup güçlü bir `POSTGRES_PASSWORD` belirleyin. Mevcut volume'deki PostgreSQL parolası değiştirilecekse veritabanı kullanıcısının parolası da güncellenmelidir. Gerçek `.env` dosyasını veya SSH anahtarını paylaşmayın.

### Windows PowerShell — yerel geliştirme

Ön koşullar: Git, Docker Desktop ve Docker Compose.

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

`http://127.0.0.1:8080/` Dashboard'a yönlendirir. `/health`, FastAPI'nin yanıt verdiğini kontrol eder.

### Ubuntu 24.04 — AWS EC2

Ön koşullar: Ubuntu 24.04 LTS çalıştıran bir EC2 sanal makinesi (deneylerde `t3.small`, 2 vCPU, 2 GiB RAM, 20 GB EBS), SSH anahtarı, Git, Docker Engine ve Docker Compose eklentisi. Docker kurulumunda [resmî Ubuntu rehberi](https://docs.docker.com/engine/install/ubuntu/) kullanılabilir.

EC2 Security Group'ta gelen TCP 22 ve TCP 80 trafiğini izinli yönetim/kullanıcı IP adresleriyle sınırlandırın. Final deney ortamında her ikisi de yönetim IP'sine (`/32`) açıktır. FastAPI 8000 ve PostgreSQL 5432 portlarını dışarıya açmayın. Harici siteleri izlemek için worker'ın çıkış trafiğine izin verilmelidir.

Yerel terminalden sunucuya SSH ile bağlanın (`<anahtar.pem>` ve `<EC2-adresi>` alanlarını kendi bilgilerinizle değiştirin):

```bash
ssh -i <anahtar.pem> ubuntu@<EC2-adresi>
```

Sunucuda aşağıdaki işlemleri uygulayın:

```bash
git clone https://github.com/bersudemir/web-performance-monitor.git
cd web-performance-monitor
cp .env.example .env  # yalnızca ilk kurulumda
nano .env             # gerçek parola, NGINX_BIND_ADDRESS=0.0.0.0, NGINX_PORT=80
sudo docker compose up -d --build --wait
sudo docker compose ps
curl http://127.0.0.1/health
```

İzin verilen istemcide `http://<EC2-adresi>/` ile Dashboard açılır. EC2 durdurulup yeniden başlatıldığında genel IP değişebilir.

### Güncelleme ve durdurma

Mevcut kurulumu güncellemek veya durdurmak için aşağıdaki komutlar kullanılabilir. EC2 üzerinde Docker komutlarını `sudo` ile çalıştırın.

```bash
git pull --ff-only origin main
docker compose up -d --build --wait
docker compose logs --tail 50 web worker
docker compose down
```

`docker compose down` konteynerleri kaldırır ancak volume'ü korur. **`docker compose down -v` veritabanı volume'ünü ve içindeki verileri siler.** Veri kaybını önlemek için `-v` kullanmayın. EC2 durdurulduğunda EBS depolama korunur; depolama maliyeti devam edebilir.

## Performans deneyleri

Final deneyleri **29 Kasım 2026** tarihinde Stockholm (`eu-north-1`, `eu-north-1c`) bölgesindeki AWS EC2 `t3.small` sanal makinesinde yapıldı. Tüm senaryolarda aynı `e0ccfff` uygulama sürümü, 2 vCPU, 2 GiB RAM, 20 GB EBS, Ubuntu 24.04 LTS ve dört Docker servisi kullanıldı.

### Deney yöntemi

Veritabanındaki 12 site korunmuştur. D1'de 8, D2'de 10, D3'te 12 hedef 60 saniyede bir izlenmiş; kalan hedeflerin kontrol aralıkları geçici olarak 3600 saniyeye çıkarılmıştır.

| Senaryo | Dakikalık hedefler | Ölçüm penceresi (UTC) |
| --- | --- | --- |
| D1 (8) | Google, GitHub, Kocaeli Üniversitesi, Netflix, Microsoft, PostgreSQL, Docker, Python | 15:38:10–15:48:10 |
| D2 (10) | D1 + Mozilla, PyPI | 15:55:46–16:05:46 |
| D3 (12) | D2 + Django, Debian | 16:49:05–16:59:05 |

Her senaryodan önce 65 saniye ısınma uygulanmıştır. On dakikalık pencerede başlangıç ve bitiş dahil yaklaşık 15 saniye arayla 41 Docker kaynak ölçüm seti alınmıştır. Son ölçümden 30 saniye sonra HTTP kayıtları başlangıç dahil, bitiş hariç UTC zaman penceresine göre PostgreSQL'den çıkarılmıştır. Her aktif hedefte 10 HTTP kontrolü, her kaynak örneğinde dört konteyner kaydı elde edilmiştir. Toplam 300 HTTP kontrolü ve 492 konteyner kaydı vardır.

### Ham deney verileri ve ölçüm betiği

[final-deneyler/](final-deneyler/) klasöründe üç senaryonun orijinal ham dosyaları ve ortak ölçüm betiği bulunur. Aynı dosyalar teslim paketinde de yer alır.

```text
final-deneyler/
├── 8-site-20261129-153705/
├── 10-site-20261129-155441/
├── 12-site-20261129-164759/
└── olcum.sh
```

Her senaryo klasöründe beş dosya vardır:

| Dosya | İçerik |
| --- | --- |
| `commit.txt` | Deneyde kullanılan uygulama commit'i |
| `zaman.txt` | UTC başlangıç ve bitiş zamanları |
| `siteler.csv` | Hedefler ve kontrol aralıkları |
| `http-sonuclari.csv` | HTTP kodu, başarı durumu, süre, zaman ve hata açıklaması |
| `kaynak.tsv` | Her konteynerin CPU, RAM, ağ/disk I/O ve PIDS değerleri |

[olcum.sh](final-deneyler/olcum.sh) betiği EC2'de `~/web-performance-monitor` dizinindeki çalışan Compose sisteminden veri toplar. Betik kontrol aralıklarını kendisi değiştirmez: deneyden önce hedefler arayüzde ayarlanır. Aynı ortamda yeniden ölçüm yapmak için betik örneğin `bash final-deneyler/olcum.sh 8` ile çalıştırılabilir. Sonuçlar `~/final-deneyler/` altında yeni bir zaman damgalı klasöre yazılır. GitHub'a sonradan eklenen dokümantasyon nedeniyle yeni ölçümlerin commit kaydı farklı olabilir; saklanan orijinal deneylerin commit'i değiştirilmemiştir.

### Gerçek HTTP sonuçları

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

30 başarısız kontrolün tamamı Kocaeli Üniversitesi hedefine ait `SSL: UNSAFE_LEGACY_RENEGOTIATION_DISABLED` TLS hatasıdır. Diğer 270 kontrol HTTP 200 yanıtı vermiştir. Bu hata, hedefin herkes için kapalı olduğunu göstermez. Güvenli bağlantı doğrulaması gevşetilmemiştir.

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

Ortak hedeflerin karşılaştırmasında her senaryoda 70 geçerli süre bulunur. Kocaeli Üniversitesi için geçerli süre kaydı yoktur. Eklenen hızlı hedefler genel ortalamayı düşürür.

### Gerçek kaynak tüketimi

| Ölçüt | D1 (8) | D2 (10) | D3 (12) |
| --- | ---: | ---: | ---: |
| Ortalama toplam RAM | 189,33 MiB | 190,00 MiB | 187,60 MiB |
| Maksimum toplam RAM | 201,52 MiB | 202,21 MiB | 193,41 MiB |
| Ortalama toplam CPU | %7,49 | %6,94 | %8,88 |
| Maksimum toplam CPU | %37,57 | %45,34 | %42,90 |
| Worker ortalama RAM | 68,42 MiB | 69,24 MiB | 73,33 MiB |
| Kaynak ölçüm seti | 41 | 41 | 41 |
| Konteyner kayıt sayısı | 164 | 164 | 164 |

Her ölçüm zamanında dört konteynerin CPU ve RAM değerleri toplanmış, 41 toplamın ortalaması ve en yüksek örneği hesaplanmıştır. Docker CPU değerleri örneklenen konteyner kullanımıdır, VM'nin kesintisiz toplam CPU kullanımı değildir. Linux Docker CLI bellek değerlerinde önbelleğin belirli bir bölümünü çıkarır.

| Servis ortalama RAM (MiB) | D1 | D2 | D3 |
| --- | ---: | ---: | ---: |
| Nginx | 4,39 | 4,39 | 2,93 |
| Web | 66,67 | 66,43 | 67,02 |
| Worker | 68,42 | 69,24 | 73,33 |
| PostgreSQL | 49,84 | 49,94 | 44,33 |

### Worker ağ trafiği artışı

| Ölçüt | D1 (8) | D2 (10) | D3 (12) |
| --- | ---: | ---: | ---: |
| Gelen trafik artışı | 3,19 MB | 3,51 MB | 3,60 MB |
| Giden trafik artışı | 0,43 MB | 0,51 MB | 0,58 MB |

Ağ değerleri Docker'ın yuvarlanmış kümülatif NET I/O sayaçlarının ilk ve son ölçümleri arasındaki yaklaşık farktır.

### Değerlendirme ve sınırlamalar

- Üç senaryoda beklenen kontrol sayıları elde edilmiştir. Dakikalık hedef sayısı 8'den 12'ye yükselirken worker ortalama belleği yaklaşık %7,17 artmış, dört konteynerin toplam ortalama belleği benzer seviyede kalmıştır.
- D3 ortalaması 177,71 ms iken p95 968 ms'dir. Ortalama, yüksek gecikmeli kontrolleri tek başına göstermez. Başarı oranındaki artış aynı 10 başarısız kontrole karşı başarılı hedef sayısının artmasından kaynaklanır.
- Hedef kümeleri ve saatler farklıdır. Ağ koşulları, DNS, hedef yükü ve EC2 CPU kredileri ayrı kontrol edilmemiştir. Her senaryo bir kez ve on dakika yürütüldüğünden azami kapasite, uzun dönem kararlılığı veya Docker'ın VM'ye göre hız üstünlüğü belirlenmemiştir.

## Test ve sorun giderme

Yerel test ortamı `tests/compose.test.yaml` ile oluşturulur. Ayrı Compose projesi, veritabanı ve volume kullanır; worker kapalıdır ve HTTP yanıtları taklit edilir. Bu testler yukarıdaki AWS deneylerinden farklıdır.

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

Final test kaydında temiz build, `pip check`, Alembic `0001 (head)` ve migration kontrolü başarılıdır. **11 unittest testi geçmiştir** (2 veritabanı, 4 izleme, 5 web sayfası testi). Starlette'in HTTPX test istemcisine ilişkin kullanım dışı bırakma uyarısı testleri başarısız kılmamıştır. Nginx yönlendirmesi ve ayrı test volume'ünde konteynerler yeniden oluşturulduktan sonra aynı veritabanı kaydının okunması da doğrulanmıştır. [Final terminal çıktısı](docs/final-verification.log).

- Servis durumunu `docker compose ps` ve `docker compose logs --tail 100 web worker db nginx` ile inceleyin.
- Veritabanı bağlantısı kesilirse `db:5432` adresini, `.env` ayarlarını ve veritabanı kullanıcısının parolasını kontrol edin.
- DNS, TLS veya bağlantı hataları site detayında görünür. Hedef erişimini worker'ın çalıştığı ağdan değerlendirin.

## Proje yapısı

```text
.
├── app/
│   ├── main.py                  # FastAPI uygulaması
│   ├── worker.py                # Bağımsız APScheduler süreci
│   ├── application/sites.py     # Site işlemleri ve istatistikler
│   ├── infrastructure/
│   │   ├── config.py            # Ortam ve bağlantı ayarları
│   │   ├── database.py          # SQLAlchemy engine/oturum
│   │   ├── models.py            # Site ve CheckResult modelleri
│   │   └── http_check.py        # HTTP ölçümü ve adres doğrulama
│   └── presentation/
│       ├── pages.py             # HTML yolları ve form işlemleri
│       ├── templates/           # Web sayfaları
│       └── static/              # CSS ve grafik JavaScript'i
├── migrations/                  # Alembic ve 0001 migration
├── nginx/default.conf          # Nginx ters vekil ayarı
├── tests/                      # unittest ve ayrı Compose yapılandırması
├── docs/
│   ├── screenshots/            # 9 final ekran görüntüsü
│   └── final-verification.log  # Final yerel test çıktıları
├── final-deneyler/              # 15 ham dosya ve ölçüm betiği
├── Dockerfile
├── compose.yaml
├── .dockerignore
├── .env.example
├── .gitignore
├── alembic.ini
├── requirements.txt
└── README.md
```

## Güvenlik ve sınırlamalar

- Worker her yönlendirmeyi ve DNS'in döndürdüğü tüm IP'leri denetler. Özel, yerel, link-local, loopback, multicast ve ayrılmış adresler engellenir. HTTPX ortam proxy'leri kapalıdır.
- DNS pinning ilk doğrulanan IP'ye bağlantı kurar ve TLS doğrulamasında özgün alan adını kullanır. İlk IP'ye bağlantı kurulamazsa diğer IP'ler denenmez. Bu kod HTTPX 0.28.1 ve httpcore 1.0.9'un dahili bağlantı API'sini kullanır.
- Geçmiş kayıtlar saklandığı için veritabanı zamanla büyüyebilir. Site silinirse geçmişi de silinir.
- Web arayüzünde kullanıcı kimlik doğrulaması ve HTTPS sonlandırma yoktur; genel internete açık üretim hizmeti olarak kullanılmamalıdır. Bootstrap ve Chart.js tarayıcıdan CDN erişimi gerektirir. Gerçek ortam ayarları ve anahtarlar depoya eklenmez.
