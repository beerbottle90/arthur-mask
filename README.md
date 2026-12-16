# ArthurMask

ArthurLegal'in takma adlandırma (pseudonymization) kapısı. Türk hukuk belgelerini ve İngilizce sözleşmeleri
(UYAP `.udf`, Word `.docx`, `.pdf`, taranmış PDF ve `.jpg/.png/.tif` görüntüler, `.txt`) **cihazda** tarar. Kişisel ve gizli ifadeleri
tutarlı maske etiketleriyle değiştirir (`{{KİŞİ-01}}`, `{{TCKN-01}}`, `{{ADRES-01}}`),
eşleştirmeyi şifreli bir dosya kasasında saklar ve yapay zekâ çıktısını aynı kasayla geri
açar. Belge içeriği ve kasa cihazdan çıkmaz; program internete yalnız günde bir kez, GitHub
sürüm listesinden yeni sürüm olup olmadığını okumak için çıkar.

> **Takma adlandırma anonimleştirme değildir.** Kasa büroda durduğu için veri KVKK
> bakımından kişisel veri olmaya devam eder. Araç riski düşürür, yükümlülüğü kaldırmaz:
> yurt dışına aktarım (KVKK m.9) ve sır saklama (Av.K. m.36) değerlendirmesi ayrıca yapılır.

> **ChatGPT:** ArthurMask ChatGPT masaüstü uygulamasıyla da çalışır. ArthurLegal kurulumunda (v3.4.0 ve sonrası) ChatGPT seçildiyse kurulum ArthurMask'in köprüsünü ChatGPT'nin ayarına da yazar; belgeler yine bu bilgisayarda maskelenir, ChatGPT'ye yalnız maskeli metin gider. ArthurMask'in kendi kurulumu bugün yalnız Claude Desktop'a bağlanır.<br>
> **ChatGPT:** ArthurMask also works with the ChatGPT desktop app. When ChatGPT is chosen in the ArthurLegal installer (v3.4.0 and later), it adds ArthurMask's bridge to ChatGPT's settings too; documents are still masked on this computer and only masked text reaches ChatGPT. ArthurMask's own installer connects to Claude Desktop only, for now.<br>
> **ChatGPT:** ArthurMask ChatGPT masaüstü tətbiqi ilə də işləyir. ArthurLegal quraşdırmasında (v3.4.0 və sonrası) ChatGPT seçilibsə, quraşdırma ArthurMask-ın körpüsünü ChatGPT-nin ayarlarına da yazır; sənədlər yenə bu kompüterdə maskalanır, ChatGPT-yə yalnız maskalanmış mətn gedir. ArthurMask-ın öz quraşdırması hələlik yalnız Claude Desktop-a qoşulur.<br>
> <sub>ChatGPT ve OpenAI, OpenAI'ın markalarıdır · ChatGPT and OpenAI are trademarks of OpenAI.</sub>

## Ne yapar

| Katman | Açıklama |
|---|---|
| Tespit | Presidio + Türk hukukuna özgü kural tanıyıcıları; spaCy modeli indirmeden çalışır |
| Kimlik numaraları | TCKN (NVİ kontrol basamağı), VKN (GİB algoritması), TR IBAN (mod-97), MERSİS, sicil no, plaka |
| Kişi adları | Rol etiketleri (`DAVACI:`), unvanlar (`Av.`, `Bilirkişi`), Türkçe ad sözlüğü ("Deniz Aydın": soyadında büyük harf şartı yok), `Ad SOYAD` |
| Şirket | Şirket türü ekli unvanlar; kısa unvan aynı etikete bağlanır |
| Adres, iletişim | Adres satırları, mahalle/sokak + kapı no, telefon, e-posta/KEP, doğum tarihi |
| UYAP dosya no | Esas/karar/soruşturma numaraları. **Yargıtay, Danıştay, AYM ve BAM içtihat atıfları korunur** |
| Açık bırakılanlar | Tarih ve tutarlar (süre, zamanaşımı ve fer'i hesapları için); yalnız doğum tarihi maskelenir |
| Dosya sözlüğü | Dosyaya özgü "hep maskele" / "asla maskeleme" listesi (YAML) |
| Kırmızı hat | Maskelense bile gitmeyecek içerik (savunma stratejisi, sulh sınırı, KVKK m.6, içsel bilgi…) çıktıyı durdurur; gerekçeli onayla aşılır |
| UDF | Metin maskelenir, bütün `startOffset/length` biçim ofsetleri UTF‑16 birimiyle yeniden eşlenir |
| Word | Run'lara bölünmüş adlar birleştirilerek yerinde maskelenir; üst/alt bilgi, tablo, dipnot, yorum ve izlenen değişiklikler taranır; maskeli kopyada belge özellikleri, yorum ve değişiklik yazarları, alt metin, küçük resim ve dış bağlantılar temizlenir |
| PDF | Metin katmanı maskelenip metin olarak yazılır |
| Taranmış belge / fotoğraf | Yerel OCR (RapidOCR PP-OCRv6); metin maskelenir, etiketler sayfa görüntüsüne kalıcı basılır, çıktı üstverisiz görüntü PDF'i; avukat incelemesi zorunlu |
| İngilizce | Yabancı şirket ekleri, İngilizce unvan/taraf/imza blokları, UK/US/AB adresleri, uluslararası telefon, pasaport; yayımlanmış İngiliz/ABD içtihat atıfları korunur |
| Claude köprüsü | Claude Desktop MCP (belgeler / belge_getir / belgeyi_revize_et / teslim / surumleri_karsilastir / tutarlilik_denetimi / gondermeden_once_temizle) + yerel AL arayüzü, tek süreç |
| Yapı ve revizyon | Word tabloları (ör. AZ \| EN çift sütun) Claude'a Markdown tablo olarak gider; revizyonlar özgün belgeye izli değişiklik olarak işlenir |
| Sürüm karşılaştırması | Avukatın özgün Word belgesi ile karşı tarafın "temiz" yeni sürümü arayüzde iki yuvaya bırakılır; farklar yeni sürümün üzerine gerçek Word izli değişikliği (w:ins / w:del) olarak yazılır ve avukatın bilgisayarında açılır. Paragraf, tablo satırı ve hücre düzeyinde hizalanır; çift sütun ve biçim korunur. Claude'a yalnız maskeli "ne değişti" özeti gider (`arthur_mask_surumleri_karsilastir`) |
| İç tutarlılık | Her belge bırakılırken kurallarla, yerelde denetlenir: tanımlanıp kullanılmayan / tanımlanmadan kullanılan terim, var olmayan madde ya da fıkraya iç atıf, taraf unvanı tutarsızlığı, çift dilli tabloda sütunlar arası madde numarası, tutar, oran, tarih ve sayı farkı. Tam rapor avukatın ekranında (diskte şifreli), maskeli rapor Claude'a (`arthur_mask_tutarlilik_denetimi`) |
| Göndermeden önce temizle | Avukatın karşı tarafa göndereceği kendi Word dosyası (maskelenmemiş) arayüzde "Göndermeden önce temizle" alanına bırakılır: belge özellikleri, yorumlar (sayı, yazar), kabul edilmemiş izli değişiklikler (sayı, yazar), düzeltme kimlikleri (`w:rsid*`), gizli metin (`w:vanish`), özel XML verisi, şablon ve dış yollar (köprü olmayan her dış ilişki, `https` SharePoint şablonu dahil; köprü adres listesi `HLinks`; çevrim içi videonun gömme kodundaki adres) ve Office eklentilerinin belgeye kaydettiği ayarlar (eklenti kimliği, ayar sayısı) raporlanır. Onayla temiz kopya `<ad>-temiz.docx` indirilir; Claude'dan istenirse (`arthur_mask_gondermeden_once_temizle`, Claude'a yalnız alan adları ve sayılar gider) özgünün yanına yazılır. İzli değişiklikler kendiliğinden kabul edilmez: avukat Word'de kabul ya da reddeder, bilerek bırakırsa yazar ve tarihleri silinir (hücre ekleme, silme, birleştirme dahil). Görünen metin aynen kalır; içerik maskelenmez. Görsellerin ve gömülü nesnelerin kendi üstverisi, alan kodları ve biçemle gizlenen metin temizlenmez, raporda uyarı olarak söylenir |
| Çıkış kapısı | Claude'a giden her yanıt, gönderilmeden önce kasadaki bütün gerçek değerlere karşı (aksan, büyük/küçük harf, ayraç farkı gözetmeden) yeniden taranır ve etiketlenir; gönderilenler dosyada kaydedilir, arayüzden sızıntı denetimi yapılır. Uçtan uca test köprünün ham stdout baytlarını tarar |
| Geri açma | Bozulmuş etiketleri tolere eder (`{{KISI-1}}`); Türkçe ek uyumu: `{{KİŞİ-01}}'in` → `Ayşe KARA'nın` |
| Kasa | Scrypt + Fernet ile şifreli, dosya (matter) başına; belgeler arası tutarlı etiket |

## Kurulum (geliştirici)

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/Scripts/python.exe -e ".[test]"
```

## Son kullanıcı dağıtımı

Kaynak kod bu depoda herkese açıktır. ArthurMask açık kaynak, ticari değil; kullanım ticari olmayan kullanımla
sınırlıdır, bağlayıcı metin `LICENSE`. Kurulum paketlerinde kaynak kod yoktur (Nuitka). Dağıtım, herkese açık ArthurLegal
deposunun sürüm sayfasındaki kurulum dosyalarıdır: `arthur-mask` etiketli sürümdeki `ArthurMask-Kurulum.exe` ve `ArthurMask-Kurulum.dmg` (kalıcı doğrudan bağlantı
`https://github.com/beerbottle90/ArthurLegal/releases/download/arthur-mask/ArthurMask-Kurulum.exe`; yeni sürümde dosya
`gh release upload arthur-mask ... --clobber` ile değiştirilir, sürüm başlığı "ArthurMask X.Y.Z" güncellenir). Kullanım rehberi ArthurLegal paketlerindeki
`ARTHUR-MASK.md` dosyasındadır.

```powershell
# Derleme makinesi: MSVC Build Tools, Inno Setup 6 (kullanıcı kapsamı), uv
uv pip install --python .venv\Scripts\python.exe -e ".[test,semantik,ocr]" nuitka ordered-set zstandard
$env:HF_HOME = "E:\llm\hf-cache"          # GLiNER PII ve mDeBERTa önbelleği
.venv\Scripts\python.exe paketleme\derle.py --cikti E:\arthur-mask-derleme --iss

# Derlenmiş paketi uçtan uca sızıntı testinden geçirme
$env:ARTHUR_MASK_TEST_PYTHON = "E:\arthur-mask-derleme\ArthurMask\runtime\python.exe"
.venv\Scripts\python.exe -m pytest tests\test_uctan_uca_stdio.py
```

`paketleme/derle.py` ArthurMask'i Nuitka ile makine koduna derler (`app\arthur_mask.*.pyd`; pakette
`.py` kalırsa derleme durur), Python 3.11 çalışma zamanını ve üçüncü taraf kütüphaneleri ekler,
modelleri çevrimdışı önbelleğe koyar ve paketi kendi Python'uyla sınar. Kurulum kullanıcı kapsamındadır
(yönetici hakkı gerekmez), Claude Desktop yapılandırmasına `arthur-mask` bağlayıcısını yedek alarak
ekler (`arthur_mask.claude_ayari`), kaldırmada çıkarır. Masaüstü kısayolu `arthur_mask.baslat`:
arayüz açıksa tarayıcıda gösterir, değilse Claude Desktop'u başlatır.

### macOS (Apple Silicon)

macOS kurulum dosyası aynı sürüm sayfasında `ArthurMask-Kurulum.dmg` adıyla durur. Derleme bir Mac gerektirdiği için
GitHub Actions'ta yapılır (`.github/workflows/macos.yml`; `macos` dalına gönderimde ya da elle tetiklenir) ve
sonuç iş akışı çıktısı olarak indirilir. Yerelde bir Mac'te:

```bash
uv python install 3.11.9 && uv venv .venv --python 3.11.9 --managed-python
uv pip install --python .venv/bin/python -r paketleme/macos/gereksinimler.txt && uv pip install --python .venv/bin/python --no-deps -e .
.venv/bin/python paketleme/derle_macos.py --cikti ~/arthur-mask-derleme --dmg
```

`paketleme/derle_macos.py`, `derle.py` ile aynı sürümleri ve model revizyonlarını paketler. Windows'tan farkları:
uygulama paketi `ArthurMask.app` (ad-hoc imzalı, noter onaysız; ilk açılışta Gizlilik ve Güvenlik > "Yine de Aç"),
ana anahtar DPAPI yerine Anahtar Zinciri'nde, belgeler `~/ArthurMask` klasöründe (iCloud eşitlemesine girmez),
Claude Desktop kaydı kurulumda değil uygulamanın ilk açılışında yapılır. Kullanıcı notu: `paketleme/macos/BENIOKU.md`.

## Kullanım

```bash
export ARTHUR_MASK_KASA_PAROLASI='…'        # yoksa sorulur

arthur-mask tara    dilekce.udf --sozluk sozluk.yaml                 # yalnız listele
arthur-mask maskele dilekce.udf --sozluk sozluk.yaml --kasa dosya-2026-014.kasa
#  → dilekce.maskeli.udf       (gönderilebilir)
#  → dilekce.maske-raporu.md   (YEREL)
#  → dosya-2026-014.kasa       (YEREL, şifreli)

arthur-mask maskele sozlesme.docx --kasa dosya-2026-014.kasa         # → sozlesme.maskeli.docx
arthur-mask maskele karar.pdf     --kasa dosya-2026-014.kasa         # → karar.maskeli.txt

arthur-mask geri-ac claude-cevabi.txt --kasa dosya-2026-014.kasa --bicim udf   # veya docx
```

Profiller: `standart` (varsayılan) ve `siki` (+ mahkeme adı, yer adları).

Emin olunamayan adaylar (ör. ilk satırların dışındaki "dosyamız 2023/4567 E." gibi kendi dosya işareti): arayüz
avukata sorar, varsayılan cevap "Maskele". Kimseye sorulamayan yollarda, yani `arthur-mask maskele` komutunda ve
`servis.maskele_belge` ile çalışan UYAP köprüsünde (arthur-uyap), bu adayların hepsi maskelenir; komut kaç tanesinin
maskelendiğini söyler, değerler yalnız yerel raporda ve kasada durur. Emin olunamayanlara girmeyen yayımlanmış içtihat
atıfları okunur kalır; okunur kalması gereken bir adayı, raporda göründüğü biçimiyle (ör. `2023/4567 E.`) sözlüğe
`maskeleme:` altında ekleyin.

Kırmızı hat uyarısında maskeli çıktı yazılmaz (çıkış kodu 3); komut bulunan başlıkları numaralı listeler.
Devam için gerekçe ve her başlık ayrı ayrı verilir: `--kirmizi-hat-onayi "gerekçe" --baslik 1 --baslik 4`;
gerekçe ve onaylanan başlıklar rapora işlenir.

## Ölçüm

```bash
python degerlendirme/degerlendir.py            # etiketli TR setinde recall / precision
python -m pytest -q
```

Sentetik set (v0) kuralları yazanla aynı elden çıktığı için **iyimserdir**. Üretim güveni
için onaylı, maskelenmiş gerçek büro belgelerinden türetilmiş bir set gerekir. Tanıyıcı,
eşik, sözlük veya model değiştiğinde ölçüm tekrarlanır.

## Sınırlar

- Tespit olasılıksaldır; maskeli çıktı gönderilmeden önce avukat tarafından okunur.
- Çıkış kapısı yalnız kasada bulunan (en az bir kez tespit edilmiş) değerleri tanır; hiç tespit edilmemiş
  bir ad için güvence tespit katmanı ve avukat incelemesidir. Sohbete doğrudan yazılan ya da Claude'a
  ayrıca eklenen belgeler ArthurMask'ten geçmez.
- Takma adlandırma kimliği gizler, içeriği gizlemez: benzersiz olay örgüsü kişiyi ele verebilir.
- Belgenin kendi dosya numarası yalnız ilk 1500 karakterdeki etiketli başlıktan tanınır. Etiket ve numara ayrı
  satırdaysa numaranın en çok 4 üst satırına bakılır (boş satırlar ve sütundaki öteki numaralar dahil); daha
  uzaktaki etiket tanınmaz. Bölünmez boşluklar düz boşluk sayılır. Daha sonra gelen başlık ve hiçbir işaret taşımayan çıplak numara ("İstanbul BAM 12. HD
  2023/4567 E. sayılı kararı") yayımlanmış emsal atfından ayırt edilemez, bu yüzden açık kalabilir. Tasarım
  sınırıdır; avukat maskeli çıktıyı okurken bu numaralara bakar.
- Kural katmanı tek başına bağlamsız yabancı adları ve lakapları kaçırabilir; bunları yerel
  semantik katman (`arthur-mask[semantik]`, GLiNER PII) yakalar. Ölçümler: docs/faz-1-sartname.md.
- UDF biçimi açık bir şartnameye değil gözlemlenen dosyalara dayanır; üretilen dosyalar
  UYAP Doküman Editörü'nde açılarak teyit edilmelidir.
- Word görselleri ve gömülü nesneler maskelenmez (rapor uyarır). Eski `.doc` desteklenmez.
- Metin PDF'lerinin maskeli çıktısı metindir. Taranmış belgelerde el yazısı, imza, mühür,
  fotoğraf ve karekod OCR ile okunmaz ve maskelenmez; maskeli sayfa görüntüsü kontrol edilir.
- Geri açma kanonik değeri yazar: tek başına geçen soyadı tam ada açılır.
- Sürüm karşılaştırması yalnız Word gövdesini karşılaştırır: üst/alt bilgi, dipnot, metin kutusu, görsel ve yalnız
  biçim (kalın, yazı tipi) değişiklikleri izli değişikliğe işlenmez (üst/alt bilgi ve dipnot farkı uyarıyla bildirilir).
  Yeni sürümde kabul edilmemiş izli değişiklik varsa karşılaştırma yapılmaz.
- Tutarlılık denetimi kurallara dayanır; yanlış alarm ve kaçırma olabilir. "Tanımlanmadan kullanılan terim" bir
  olasılıktır; Word'ün otomatik numarası sadeleştirilmiş biçimde hesaplanır, okunamazsa atıf denetimi yapılmaz.

Belgeler: [masaüstü akışı ve Claude köprüsü](docs/platform-mimarisi.md) ·
[Faz 1 şartnamesi](docs/faz-1-sartname.md) · [lisans](LICENSE) · [üçüncü taraf bileşenler](ATTRIBUTION.md)
