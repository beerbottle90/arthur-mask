# T114 · Göndermeden önce temizle: kanıt

Bütün örnekler sentetiktir (`kanit_uret.py` üretir, adlar uydurmadır); büro, müvekkil ya da kişi bilgisi yoktur.
Örnek Word dosyaları depoya girmez (`.gitignore`: `*.docx`); depo kökünden `python degerlendirme/T114/kanit_uret.py` onları bu klasöre üretir, temizler ve `sonuc.json`'u yeniden yazar.

| Dosya | Ne gösterir |
|---|---|
| `ornek-izli.docx` → `ornek-izli-temiz.docx` | Yorum, 2 izli değişiklik, gizli metin (gövde ve üst bilgi), rsid, özel özellik, şablon ve yerel yol, belge değişkeni, veri bağlı içerik denetimi, küçük resim. Onaysız yazma reddedildi; izli değişiklikler bilerek bırakılınca kopya yazıldı: değişiklikler kabul edilmedi, yazar "Yazar 1", tarih yok |
| `ornek-ek.docx` → `ornek-ek-temiz.docx` | Aynıları izli değişiklik olmadan; ek olarak dosya adı taşıyan görsel, düzenleme izni (kullanıcı adı), yazıcı ayarları. Temiz kopyanın raporunda bulgu yok |
| `sonuc.json` | Her örnek için özgünün tam raporu, Claude'a giden maskeli rapor, temiz kopyanın raporu, özgünün SHA-256 özeti önce ve sonra (eşit), görünen metin eşitliği (true) |
| `pages-ornek-izli-temiz.jpg`, `pages-ornek-ek-temiz.jpg` | Temiz kopyalar macOS'ta Pages ile açıldı: onarım ya da hata iletisi yok, izli kopyada "2 Değişiklik" duruyor, gizli metin yok |
| `arayuz-1440-acik-tr.jpg`, `arayuz-1440-acik-tr-alt.jpg`, `arayuz-800-koyu-en.jpg` | Mask penceresindeki "Göndermeden önce temizle" bölümü, gerçek veriyle (açık TR 1440, koyu EN 800) |

Ek doğrulamalar (bu klasöre dosya yazmadan):

* `textutil -convert txt` (macOS'un kendi Word okuyucusu): özgün ve temiz kopyanın metni aynı; tek fark kaldırılan gizli metin (`textutil` gizli metni de okur).
* `tests/test_temizlik.py`: ElementTree ve python-docx ile bağımsız okuma; temiz kopyanın her XML parçası ayrışıyor, her iç ilişki hedefi ve içerik türü kaydı pakette var.
* Microsoft Word bu Mac'te kurulu değil: **Word açılış denetimi yapılmadı.** Pages ve `textutil` Word'ün yerine geçmez; Word'de açılışın kalite adımında denenmesi gerekir.

## Güvenlik incelemesi: ne temizlenir, ne bilerek temizlenmez

Temizlenir (temiz kopyada):

* Belge özellikleri: yazar, son kaydeden, başlık, konu, anahtar sözcükler, açıklama, kategori, durum, tanımlayıcı, yayımcı, katkıda bulunan, `core.xml` içindeki adı bilinmeyen öteki her özellik (belge dili `dc:language` dışında), şirket, yönetici, köprü tabanı, şablon adı, bölüm başlıkları, köprü adres listesi (`app.xml` `HLinks`, kopyada tümüyle silinir), bütün özel özellikler; oluşturma, değiştirme ve son yazdırma tarihi, düzeltme sayısı silinir; toplam düzenleme süresi 0 olur.
* Yorumlar: `comments`, `commentsExtended`, `commentsIds`, `commentsExtensible`, `people` parçaları, ilişkileri, içerik türü kayıtları ve gövdedeki yorum imleri.
* İzli değişiklikler kabul ya da reddedilmez. Varsa kopya yazılmaz; avukat bilerek bırakırsa yazarlar "Yazar N" olur, `w:date` ve `w16du:dateUtc` silinir.
* Düzeltme kimlikleri: `w:rsid*` öznitelikleri, `settings.xml` içindeki `w:rsids` listesi, biçemlerdeki `w:rsid`.
* Gizli metin: biçimi doğrudan `w:vanish` olan run'ların metni (gövde, üst ve alt bilgi, dipnot, son not); run yapısı korunur.
* Özel XML verisi (`customXml/`, belge yönetim sistemi ve SharePoint alanları) ve içerik denetimlerinin `w:dataBinding` bağları.
* Dış ilişkiler (`TargetMode="External"`): gövde köprüsünün (`hyperlink`) yerel yol ve ağ paylaşımı adresi; köprü olmayan her dış ilişki adresin şemasına bakılmadan (`https` SharePoint şablonu dahil): şablon (`attachedTemplate`), bağlı görsel (`image`), OLE bağlantısı (`oleObject`), çerçeve (`frame`), alt belge (`subDocument`), çevrim içi video (`video`) ve adı bilinmeyen öteki türler. İlişki kalır (gövde kimliğine başvurur), adresi `maskeli.invalid` olur; belge değişkenleri; görsellerin alternatif metni ve dosya adı gibi görünen adı; küçük resim; yazıcı ayarları (yazıcı adı); düzenleme izinlerindeki kullanıcı adı (`w:permStart`); baş harfler ve hesap kimlikleri.

Bilerek temizlenmez (raporda uyarı olarak söylenir ya da içerik sayılır):

* Görünen metin: gövde, üst ve alt bilgi, dipnot. Bu araç maskeleme yapmaz; içerik avukatın gönderdiği metindir.
* Gövde köprülerinin web ve e-posta adresi (görünen içerik). Alan kodları (`INCLUDETEXT` gibi): içerik; yerel yol geçiyorsa uyarı verilir.
* Biçemle gizlenen metin: uyarı verilir. Doğrudan gizlenmemiş, beyaz ya da çok küçük yazılmış metin: görünür içerik sayılır.
* Görsellerin kendi içindeki üstveri (EXIF: konum, cihaz) ve gömülü nesnelerin (Excel gibi) içi: uyarı verilir.
* Yapı taşları (`word/glossary/`) ve adres mektup birleştirme veri kaynağı bilgisi: uyarı verilir.
* `w14:paraId`, `w14:textId`, `w14:docId` gibi rastgele kimlikler, uygulama adı ve sürümü: kişi ya da büro bilgisi taşımaz.

Güvenlik kapıları:

* Word dışı üreticilerin tek tırnaklı öznitelikleri önce çift tırnağa çevrilir (değer aynı; CDATA, yorum ve işlem talimatına dokunulmaz); Word'ün yazdığı parça bayt bayt aynı kalır.
* Yazmadan önce kopya yeniden raporlanır ve kalıplardan bağımsız olarak ElementTree ile taranır (düzeltme kimliği, takma ad olmayan yazar, köprü olmayan ya da yerel dış ilişki, `HLinks`, değeri kalan `core.xml` özelliği); temizlenmesi gereken bir grup kalmışsa, görünen metin özgünden farklıysa, bir XML parçası ayrışmıyorsa ya da bir iç ilişki hedefi eksikse kopya yazılmaz.
* Özgün dosya yalnız okunur; SHA-256 özeti yazmadan önce ve sonra karşılaştırılır. Var olan bir dosyanın üzerine yazılmaz (`-temiz-2.docx` ...).
* Claude'a giden rapor (`arthur_mask_gondermeden_once_temizle`) yalnız alan adları ve sayılardır; değer, yazar adı, yol, gizli metin ve özel özellik adı gitmez. Yanıt yine de çıkış kapısından geçer.
* Yerel arayüzde dosya diske yazılmaz; rapor ve kopya bellekte üretilir, tarayıcı indirir.

## r2 (Kalite r1 bulguları F1, F2, F3 ve gözlem G1)

| Dosya | Ne gösterir |
|---|---|
| `qa-r2-tara-cikti.txt`, `qa-r2-sonuc.json` | Kalite'nin kendi betikleri (`qa_uret.py`, `qa_tara.py`, değiştirilmeden) r2 kodu üzerinde: dört QA dosyasında kalan `ZZQ` işaretleri yalnız tasarım gereği olanlar (biçemle gizli metin, onun biçem adı, alan kodu yolu); `HLinks` (F1), SharePoint şablonu (F2), tek tırnaklı `w:rsid*`, `dc:publisher`, `dc:contributor` (F3) kalmadı; rsid 0, görünen metin farkı yok, özgün SHA-256 aynı, Claude'a giden raporda `ZZQ` yok |
| `qa-r2-mcp-http.txt` | Kalite'nin `test_qa_t114.py` betiği (MCP protokolü, gerçek portta HTTP) r2 kodu üzerinde: 5 passed |

Depodaki regresyon testleri: `tests/test_temizlik.py` (F1, F2 ve QA'nın denemediği dış ilişki türleri, F3, tırnak eşitleme, bağımsız tarama, G1 maskeli kopya) ve `tests/test_temizlik_qa.py` (Kalite'nin üreticisi `tests/qa_t114_belge.py` ile dört QA dosyası, QA'nın tarama yöntemiyle; MCP; G1). Yeni 17 testin hepsi r1 kodunda (`62fefb9`) başarısız, r2'de geçer.

Maskeli kopyada bilinçli davranış değişikliği (G1): ortak `_Ustveri` kodu maskeli kopyada da `HLinks` listesini siler ve köprü olmayan dış ilişkilerin adresini (şablon, bağlı görsel, OLE, çerçeve, alt belge, video; `https` dahil) maskelenen bir değer taşımasa da `maskeli.invalid` yapar; `dc:publisher` ve `dc:contributor` de boşaltılır. Gövde köprüleri önceki gibidir (web adresi yalnız maskelenen değer taşıyorsa değişir).

## r3 (Kalite r2 bulguları F5, F6, F7, F8)

Kod `36fc32f`. Bütün dosyalar sentetiktir (Kalite'nin üreticileri ve testlerin kendi parçaları); gerçek belge yoktur.

| Dosya | Ne gösterir |
|---|---|
| `qa-r3-r1-tara-cikti.txt`, `qa-r3-r1-sonuc.json` | Kalite r1 betikleri (`qa_uret.py`, `qa_tara.py`, değiştirilmeden) r3 kodu üzerinde: r2 ile aynı; dört dosyada kalan `ZZQ` yalnız tasarım gereği olanlar, rsid 0, görünen metin farkı yok, özgün SHA-256 aynı, Claude raporunda `ZZQ` yok |
| `qa-r3-r1-mcp-http.txt` | Kalite r1 `test_qa_t114.py` (MCP protokolü, gerçek portta HTTP): 5 passed |
| `qa-r3-r2-tara-cikti.txt`, `qa-r3-r2-sonuc.json` | Kalite r2 betikleri (`qa_r2_uret.py`, `qa_r2_tara.py`, değiştirilmeden): `ZZQ_VIDEO_HTML_USER` (F5), `ZZQ_WEBEXT_*` (F8), `ZZQ_APP_CDATA_COMPANY`, `ZZQ_APP_MANAGER_SPLIT`, `ZZQ_APP_PREFIX_*` (F7) artık hiçbir kopyada yok ve özgünün raporunda var; hücre ekleme dosyası (F6) izli sayılıyor, onaysız yazılmıyor. `r2-kapi-core-cdata` artık reddedilmiyor, temizleniyor (CDATA düz metne çevrildi); `r2-kapi-core-onek` (önekli Dublin Core) önceki gibi reddediliyor. Kalanlar Kalite r2'nin tasarım gereği ya da gözlem dediği işaretler (alan kodu, içerik denetimi takma adı ve etiketi, adres mektup birleştirme, gömülü dosya, yapı taşı, imza, XML yorumu, uzantısız görsel adı). 11 yazılan kopyada rsid 0, görünen metin farkı yok, XML hatası yok; Claude raporlarında `ZZQ` yok |
| `qa-r3-r2-izli-normal.txt` | `qa_r2_izli_ek.py`: sekiz tek tür izli değişikliğin hepsi sayılıyor (hücre ekleme, silme, birleştirme dahil), onaysız yazılmıyor, işaret kopyada duruyor, yazar `Yazar 1`. `qa_r2_normal.py`: python-docx ve macOS `textutil` dosyaları ikinci taramadan geçiyor, kopya "bulgu yok" |
| `qa-r3-r2-mcp.txt` | Kalite r2 `test_qa_r2_mcp.py`: 4 passed |
| `qa-r3-r2-g1.txt` | Maskeli kopya yolu (`qa_r2_g1.py`): `a810092` çıktısıyla karşılaştırıldı, yalnız `word/document.xml` farklı ve fark yalnız `embeddedHtml` özniteliğinin silinmesi |
| `arayuz-r3-1440-acik-tr.jpg`, `arayuz-r3-800-koyu-en.jpg` | Mask penceresi, sentetik `r3-pencere.docx` (video ve eklenti parçaları): "Çevrim içi video adresi" satırı ve "Office eklentisi ayarları: 2 (wa000000000)"; AZ metinleri sayfada okundu ("Onlayn videonun ünvanı", "Office əlavələrinin ayarları"). Pencerenin indirdiği kopya sayfa içinde açıldı: 13 parça, `ZZQ` yok, `embeddedHtml` yok, `we:property` yok |

Depodaki regresyon testleri: `tests/test_temizlik_r3.py` (22 test), Kalite r2 üreticisi `tests/qa_t114_r2_belge.py` (kod değiştirilmeden). 22 testin 21'i `a810092` kodunda başarısız, `36fc32f`'de geçer; geçen tek test `numberingChange` kapsam denetimidir (r2'de zaten sayılıyordu).

Ne değişti:

* F5: Word çevrim içi videoyu bir `video` ilişkisi ve `wp15:webVideoPr embeddedHtml` içindeki `<iframe src=...>` olarak yazar. Ortak `_Ustveri` kodu artık `embeddedHtml` özniteliğini siler (öğe ve `a:videoFile` kalır); adres raporda "Çevrim içi video adresi" olarak görünür. Ayrıca temiz kopyada, değiştirilen bir dış adresi yineleyen her öznitelik (ör. çizim köprüsünün ipucu) `maskeli.invalid` olur; alan kodu (`w:instr`) içeriktir, kalır. Videonun yeri ve kapak görseli belgede durur, video oynatılamaz (adresi yok).
* F6: `w:cellIns`, `w:cellDel`, `w:cellMerge`, `w:tblPrExChange` ve `w:customXmlInsRangeStart`, `w:customXmlDelRangeStart`, `w:customXmlMoveFromRangeStart`, `w:customXmlMoveToRangeStart` izli değişiklik sayılır. `w:moveFromRangeStart` ve `w:moveToRangeStart` bir taşımanın sınırıdır (taşıma `w:moveFrom` / `w:moveTo` olarak sayılır); yazarları rapora alınır.
* F7: `docProps/` parçalarında CDATA kaçışlı düz metne çevrilir, XML yorumu silinir; `Company`, `Manager`, `Template`, `HyperlinkBase`, `TitlesOfParts`, `TotalTime` önekle de tanınır (ortak `_APP_TEMIZLE`, `_APP_BASLIKLAR`, `_VT_METIN`).
* F8: `word/webextensions/webextension*.xml` içindeki `we:property` öğeleri (ad ve değer) silinir; eklentinin kendisi (`we:reference`, görev bölmesi) kalır. Avukatın raporunda "Office eklentisi ayarları: <sayı> (<eklenti kimliği>)", Claude'a giden raporda yalnız alan adı ve sayı.
* İkinci tarama (ElementTree, önek, CDATA ve yorumdan bağımsız): `app.xml` içinde izinli alanlar (sayılar, uygulama adı ve sürümü, belge güvenliği, başlık çiftleri, `TotalTime` 0) dışında değer kalırsa; `embeddedHtml` kalırsa; eklenti ayarı kalırsa; özgünün temizlenmesi gereken bir dış adresi bir öznitelikte geçerse; bir izli değişiklikte tarih (`w:date`, `w16du:dateUtc`) kalırsa kopya yazılmaz.

Maskeli kopya yolunda değişen tek şey video gömme kodunun silinmesidir (F5 ortak koddadır). `_APP_TEMIZLE` önek tanıdığı için maskeli kopya önekli `app.xml` alanlarını da boşaltır; Word bu biçimi yazmadığı için Word dosyalarında fark yoktur.
