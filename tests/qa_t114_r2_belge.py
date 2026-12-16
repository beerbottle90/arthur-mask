"""T114 Kalite r2 sentetik belge üreticisi (QA'nın `r2/betik/qa_r2_uret.py` dosyası, kod değiştirilmeden alındı).

Bu üretici geliştiricinin testlerinden ve r1 üreticisinden bağımsız yazıldı; `test_temizlik_r3.py` F5 ile F8
durumlarını bununla üretir. Her gizli değer "ZZQ", her görünen metin "GORUNUR" ile başlar. Bütün adlar uydurmadır;
gerçek belge yoktur.

QA'nın özgün açıklaması:
T114 QA r2: yeni sentetik .docx üretici (r1'in qa_uret.py'sinden ve geliştiricinin testlerinden bağımsız).

r1'in bakmadığı yerler: köprü olmayan dış ilişki türleri (bağlı görsel, oleObject, subDocument, frame, video,
mailMergeSource, transform, üst bilgi görseli), birden çok girdili HLinks, öteki core.xml ve app.xml alanları,
adres mektup birleştirme ayarları, yapı taşı sözlüğü, SharePoint özel XML'i, imza parçası, gömülü çalışma kitabı,
web eklentisi, karışık tırnak, CDATA, izli taşıma ve tablo değişiklikleri, ikinci taramayı tetikleyen dosyalar.

Gizli değerler "ZZQ" ile başlar (temiz kopyada kalmamalı); görünen metin "GORUNUR_" ile, içerik olarak kalması
gereken adresler "KEEP" ile başlar. Bütün adlar uydurmadır.

Kullanım: python qa_r2_uret.py <çıktı klasörü>
"""
import io
import struct
import sys
import zipfile
import zlib
from pathlib import Path

DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = (f'xmlns:w="{W}" xmlns:r="{R}" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
      'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" '
      'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
      'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml" '
      'xmlns:wp15="http://schemas.microsoft.com/office/word/2012/wordprocessingDrawing" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="w14 w15 wp15"')
CT_W = "application/vnd.openxmlformats-officedocument.wordprocessingml"
RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def png() -> bytes:
    def parca(tur, veri):
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + parca(b"IDAT", zlib.compress(b"\x00\x00\x80\xff")) + parca(b"IEND", b""))


def rels(liste, paket=False) -> str:
    ns = PKG
    s = DECL + f'<Relationships xmlns="{ns}">'
    for rid, tur, hedef, dis in liste:
        tur = tur if tur.startswith("http") else RT + tur
        s += f'<Relationship Id="{rid}" Type="{tur}" Target="{hedef}"' + (' TargetMode="External"' if dis else "") + "/>"
    return s + "</Relationships>"


def p(t, rsid="00ABCDE1"):
    return (f'<w:p w:rsidR="{rsid}" w:rsidRDefault="{rsid}"><w:r w:rsidR="{rsid}"><w:t xml:space="preserve">{t}</w:t>'
            f'</w:r></w:p>')


def core(ek="", ns_ek="") -> str:
    return (DECL + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
            + ns_ek + ">" + ek + "</cp:coreProperties>")


def app(ek="") -> str:
    return (DECL + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            "<Application>Microsoft Office Word</Application><DocSecurity>0</DocSecurity>" + ek + "</Properties>")


def content_types(overrides, defaults=()) -> str:
    s = (DECL + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="xml" ContentType="application/xml"/>'
         '<Default Extension="png" ContentType="image/png"/>')
    for ext, ct in defaults:
        s += f'<Default Extension="{ext}" ContentType="{ct}"/>'
    for ad, ct in overrides:
        s += f'<Override PartName="/{ad}" ContentType="{ct}"/>'
    return s + "</Types>"


STYLES = DECL + f'<w:styles xmlns:w="{W}"><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>'


def temel(govde: str, ek_parcalar: dict = None, ek_overrides=(), doc_rels=(), paket_rels_ek=(), defaults=(),
          core_xml=None, app_xml=None, settings=None) -> dict:
    """En küçük Word benzeri paket; ek parçalar ve ilişkilerle genişletilir."""
    parcalar = {
        "word/document.xml": DECL + f"<w:document {NS}><w:body>{govde}<w:sectPr/></w:body></w:document>",
        "word/styles.xml": STYLES,
        "word/settings.xml": settings or (DECL + f'<w:settings xmlns:w="{W}"><w:defaultTabStop w:val="708"/></w:settings>'),
        "docProps/core.xml": core_xml or core("<dc:title></dc:title>"),
        "docProps/app.xml": app_xml or app(),
    }
    parcalar.update(ek_parcalar or {})
    overrides = [("word/document.xml", CT_W + ".document.main+xml"), ("word/styles.xml", CT_W + ".styles+xml"),
                 ("word/settings.xml", CT_W + ".settings+xml"),
                 ("docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
                 ("docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")]
    overrides += list(ek_overrides)
    parcalar["[Content_Types].xml"] = content_types(overrides, defaults)
    parcalar["_rels/.rels"] = rels([
        ("rId1", RT + "officeDocument", "word/document.xml", False),
        ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml", False),
        ("rId3", RT + "extended-properties", "docProps/app.xml", False)] + list(paket_rels_ek))
    parcalar["word/_rels/document.xml.rels"] = rels([("rIdSt", "styles", "styles.xml", False),
                                                     ("rIdSe", "settings", "settings.xml", False)] + list(doc_rels))
    return parcalar


def gomulu_xlsx() -> bytes:
    """Gömülü çalışma kitabı: kendi core.xml'inde yazar ve şirket taşır (grafik ve OLE nesnelerinde olduğu gibi)."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types([
            ("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
            ("docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml")]))
        z.writestr("_rels/.rels", rels([("rId1", RT + "officeDocument", "xl/workbook.xml", False),
                                        ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
                                         "docProps/core.xml", False)]))
        z.writestr("xl/workbook.xml", DECL + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>')
        z.writestr("docProps/core.xml", core("<dc:creator>ZZQ_EMB_CREATOR</dc:creator><cp:lastModifiedBy>ZZQ_EMB_LASTMOD</cp:lastModifiedBy>"))
    return b.getvalue()


def dis_iliski() -> dict:
    """r2-dis-iliski.docx: köprü olmayan her dış ilişki türü, HLinks (3 girdi), öteki özellikler ve gizli parçalar."""
    vml_obj = ('<w:p><w:r><w:object w:dxaOrig="1440" w:dyaOrig="1440">'
               '<v:shape id="_x0000_i1025" type="#_x0000_t75" style="width:72pt;height:72pt" o:ole="">'
               '<v:imagedata r:id="rIdOlePic" o:title="ZZQ_VML_TITLE"/></v:shape>'
               '<o:OLEObject Type="Link" ProgID="Excel.Sheet.12" ShapeID="_x0000_i1025" DrawAspect="Content" r:id="rIdOleLink" UpdateMode="OnCall">'
               '<o:LinkType>EnhancedMetaFile</o:LinkType><o:LockedField>false</o:LockedField></o:OLEObject>'
               '</w:object></w:r></w:p>')
    emb_obj = ('<w:p><w:r><w:object w:dxaOrig="1440" w:dyaOrig="1440">'
               '<v:shape id="_x0000_i1026" type="#_x0000_t75" style="width:72pt;height:72pt" o:ole="">'
               '<v:imagedata r:id="rIdOlePic" o:title=""/></v:shape>'
               '<o:OLEObject Type="Embed" ProgID="Excel.Sheet.12" ShapeID="_x0000_i1026" DrawAspect="Content" r:id="rIdEmb"/>'
               '</w:object></w:r></w:p>')

    def resim(rid_attr, ad_id, video=""):
        return ('<w:p><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="914400" cy="914400"/>'
                f'<wp:docPr id="{ad_id}" name="Resim {ad_id}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{ad_id}" name="Resim {ad_id}"/><pic:cNvPicPr/>{video}</pic:nvPicPr>'
                f'<pic:blipFill><a:blip {rid_attr}/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="914400" cy="914400"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
                '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
    video = ('<pic:nvPr><a:videoFile r:link="rIdVideo"/><a:extLst><a:ext uri="{C809E66F-F1BF-436E-b5F7-EEA9579F0CBA}">'
             '<wp15:webVideoPr embeddedHtml="&lt;iframe src=&quot;https://zzqburo-my.sharepoint.com/personal/ZZQ_VIDEO_HTML_USER/_layouts/15/embed.aspx&quot;&gt;&lt;/iframe&gt;" h="315" w="560"/>'
             '</a:ext></a:extLst></pic:nvPr>')
    govde = (p("GORUNUR_R2_GOVDE_1")
             + '<w:p><w:hyperlink r:id="rIdHWeb"><w:r><w:t>GORUNUR_R2_LINK_WEB</w:t></w:r></w:hyperlink></w:p>'
             + '<w:p><w:hyperlink r:id="rIdHMail"><w:r><w:t>GORUNUR_R2_LINK_MAIL</w:t></w:r></w:hyperlink></w:p>'
             + '<w:p><w:hyperlink r:id="rIdHFile"><w:r><w:t>GORUNUR_R2_LINK_FILE</w:t></w:r></w:hyperlink></w:p>'
             + '<w:p><w:hyperlink r:id="rIdHUnc"><w:r><w:t>GORUNUR_R2_LINK_UNC</w:t></w:r></w:hyperlink></w:p>'
             + '<w:p><w:hyperlink r:id="rIdHRel"><w:r><w:t>GORUNUR_R2_LINK_REL</w:t></w:r></w:hyperlink></w:p>'
             + resim('r:embed="rIdImgEmb"', 11)
             + resim('r:link="rIdImgLink"', 12)
             + resim('r:embed="rIdImgEmb"', 13, video)
             + vml_obj + emb_obj
             + '<w:p><w:subDoc r:id="rIdSub"/></w:p>'
             + '<w:sdt><w:sdtPr><w:alias w:val="ZZQ_SDT_ALIAS"/><w:tag w:val="ZZQ_SDT_TAG"/><w:id w:val="5"/></w:sdtPr>'
               '<w:sdtContent><w:p><w:r><w:t>GORUNUR_R2_SDT</w:t></w:r></w:p></w:sdtContent></w:sdt>'
             + '<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> INCLUDEPICTURE "https://zzqburo.sharepoint.com/sites/ZZQ_INCPIC_SITE/x.png" \\d </w:instrText></w:r>'
               '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>GORUNUR_R2_ALAN</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
             + '<w:p><w:r><w:commentReference w:id="0"/></w:r></w:p>'
             + '<w:sectPr><w:headerReference w:type="default" r:id="rIdHdr"/></w:sectPr>'.replace("<w:sectPr>", "<w:p><w:pPr><w:sectPr>").replace("</w:sectPr>", "</w:sectPr></w:pPr></w:p>"))
    doc_rels = [
        ("rIdHWeb", "hyperlink", "https://zzqkeep.example.com/KEEP_HTTPS_LINK", True),
        ("rIdHMail", "hyperlink", "mailto:KEEP_MAIL@zzqkeep.example", True),
        ("rIdHFile", "hyperlink", "file:///C:/Users/ZZQ_HYPER_FILE_USER/Dava/a.docx", True),
        ("rIdHUnc", "hyperlink", "\\\\ZZQ_HYPER_UNC_SRV\\paylasim\\b.docx", True),
        ("rIdHRel", "hyperlink", "../ZZQ_HYPER_REL_DIR/c.docx", True),
        ("rIdImgEmb", "image", "media/image1.png", False),
        ("rIdImgLink", "image", "https://zzqburo.sharepoint.com/sites/ZZQ_IMG_SITE/ZZQ_IMG_FILE.png", True),
        ("rIdVideo", "video", "https://zzqburo-my.sharepoint.com/personal/ZZQ_VIDEO_REL_USER/video.mp4", True),
        ("rIdOlePic", "image", "media/image2.png", False),
        ("rIdOleLink", "oleObject", "file:///C:/Users/ZZQ_OLE_USER/Muvekkil.xlsx", True),
        ("rIdEmb", "package", "embeddings/Microsoft_Excel_Worksheet1.xlsx", False),
        ("rIdSub", "subDocument", "file:///\\\\ZZQ_SUB_SRV\\ZZQ_SUB_SHARE\\alt.docx", True),
        ("rIdHdr", "header", "header1.xml", False),
        ("rIdWeb", "webSettings", "webSettings.xml", False),
        ("rIdGl", "glossaryDocument", "glossary/document.xml", False),
        ("rIdCx", "customXml", "../customXml/item1.xml", False),
        ("rIdCm", "comments", "comments.xml", False),
        ("rIdPpl", "http://schemas.microsoft.com/office/2011/relationships/people", "people.xml", False),
    ]
    settings = (DECL + f'<w:settings xmlns:w="{W}" xmlns:r="{R}" xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml">'
                '<w:attachedTemplate r:id="rIdTpl"/>'
                '<w:mailMerge><w:mainDocumentType w:val="formLetters"/><w:linkToQuery/><w:dataType w:val="native"/>'
                '<w:connectString w:val="Provider=Microsoft.ACE.OLEDB.12.0;User ID=Admin;Data Source=C:\\Users\\ZZQ_MM_CONN_USER\\Muvekkiller.xlsx;Mode=Read"/>'
                '<w:query w:val="SELECT * FROM `C:\\Users\\ZZQ_MM_QUERY_USER\\Muvekkiller.xlsx`.`Sayfa1$` "/>'
                '<w:dataSource r:id="rIdMM"/>'
                '<w:odso><w:udl w:val="Provider=Microsoft.ACE.OLEDB.12.0;Data Source=C:\\Users\\ZZQ_UDL_USER\\Muvekkiller.xlsx"/>'
                '<w:table w:val="Sayfa1$"/><w:src r:id="rIdMM2"/></w:odso></w:mailMerge>'
                '<w:saveThroughXslt r:id="rIdXslt"/>'
                '<w:attachedSchema w:val="urn:zzq:ZZQ_SCHEMA_URI"/>'
                '<w:rsids><w:rsidRoot w:val="00ABCDE1"/><w:rsid w:val="00ABCDE1"/></w:rsids>'
                '<w15:docId w15:val="{11111111-2222-3333-4444-555555555555}"/></w:settings>')
    settings_rels = rels([
        ("rIdTpl", "attachedTemplate", "https://zzqburo.sharepoint.com/sites/ZZQ_TPL_SITE/Sablon.dotx", True),
        ("rIdMM", "mailMergeSource", "file:///C:/Users/ZZQ_MM_REL_USER/Muvekkiller.xlsx", True),
        ("rIdMM2", "mailMergeSource", "file:///C:/Users/ZZQ_MM_REL2_USER/Muvekkiller.xlsx", True),
        ("rIdXslt", "transform", "file:///C:/Users/ZZQ_XSLT_USER/donustur.xsl", True)])
    header = (DECL + f'<w:hdr {NS}>' + p("GORUNUR_R2_HEADER")
              + resim('r:link="rIdHdrImg"', 21).replace("<w:p>", "<w:p>", 1) + "</w:hdr>")
    header_rels = rels([("rIdHdrImg", "image", "https://zzqburo.sharepoint.com/sites/ZZQ_HDR_SITE/logo.png", True)])
    websettings = (DECL + f'<w:webSettings xmlns:w="{W}" xmlns:r="{R}"><w:frameset><w:frame><w:name w:val="Cerceve1"/>'
                   '<w:sourceFileName r:id="rIdFrame"/></w:frame></w:frameset></w:webSettings>')
    web_rels = rels([("rIdFrame", "frame", "https://zzqburo.sharepoint.com/sites/ZZQ_FRAME_SITE/cerceve.htm", True)])
    glossary = (DECL + f'<w:glossaryDocument {NS}><w:docParts><w:docPart><w:docPartPr><w:name w:val="ZZQ_GLOSS_NAME"/>'
                '<w:category><w:name w:val="General"/><w:gallery w:val="placeholder"/></w:category><w:guid w:val="{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}"/></w:docPartPr>'
                '<w:docPartBody><w:p w:rsidR="00ZZ0001"><w:r w:rsidR="00ZZ0001"><w:t>ZZQ_GLOSS_TEXT müvekkil ZZQ_GLOSS_CLIENT</w:t></w:r></w:p></w:docPartBody></w:docPart></w:docParts></w:glossaryDocument>')
    glossary_rels = rels([("rIdGlImg", "image", "file:///C:/Users/ZZQ_GLOSS_IMG_USER/x.png", True)])
    cx_item = ('<?xml version="1.0"?><p:properties xmlns:p="http://schemas.microsoft.com/office/2006/metadata/properties" '
               'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><documentManagement>'
               '<Sorumlu_x0020_Avukat xmlns="zzq-ns"><UserInfo><DisplayName>ZZQ_SP_DISPLAYNAME</DisplayName>'
               '<AccountId>ZZQ_SP_ACCOUNTID</AccountId><AccountType/></UserInfo></Sorumlu_x0020_Avukat>'
               '<Dosya_x0020_No xmlns="zzq-ns">ZZQ_SP_DOSYANO</Dosya_x0020_No></documentManagement></p:properties>')
    cx_props = (DECL + '<ds:datastoreItem ds:itemID="{99999999-8888-7777-6666-555555555555}" '
                'xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml"><ds:schemaRefs>'
                '<ds:schemaRef ds:uri="http://schemas.microsoft.com/office/2006/metadata/properties"/></ds:schemaRefs></ds:datastoreItem>')
    comments = (DECL + f'<w:comments {NS}><w:comment w:id="0" w:author="ZZQ_CM_AUTHOR" w:initials="ZQ" w:date="2026-12-01T10:00:00Z">'
                '<w:p><w:r><w:t>ZZQ_CM_TEXT</w:t></w:r></w:p></w:comment></w:comments>')
    people = (DECL + f'<w15:people {NS}><w15:person w15:author="ZZQ_CM_AUTHOR"><w15:presenceInfo w15:providerId="AD" '
              'w15:userId="S::ZZQ_PRESENCE@zzqburo.onmicrosoft.com::abc"/></w15:person></w15:people>')
    webext = (DECL + '<we:webextension xmlns:we="http://schemas.microsoft.com/office/webextensions/webextension/2010/11" id="{12345678-1234-1234-1234-123456789012}">'
              '<we:reference id="wa000000000" version="1.0.0.0" store="en-US" storeType="OMEX"/><we:alternateReferences/>'
              '<we:properties><we:property name="kullanici" value="&quot;ZZQ_WEBEXT_USER&quot;"/>'
              '<we:property name="dosya" value="&quot;ZZQ_WEBEXT_MATTER&quot;"/></we:properties>'
              '<we:bindings/><we:snapshot xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/></we:webextension>')
    taskpanes = (DECL + '<wetp:taskpanes xmlns:wetp="http://schemas.microsoft.com/office/webextensions/taskpanes/2010/11">'
                 '<wetp:taskpane dockstate="right" visibility="0" width="350" row="0"><wetp:webextensionref '
                 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rIdWe1"/></wetp:taskpane></wetp:taskpanes>')
    sig = (DECL + '<Signature xmlns="http://www.w3.org/2000/09/xmldsig#" Id="idPackageSignature"><SignedInfo/>'
           '<SignatureValue>AAAA</SignatureValue><KeyInfo><X509Data><X509SubjectName>CN=ZZQ_SIGNER_NAME, O=ZZQ_SIGNER_ORG</X509SubjectName>'
           '<X509Certificate>QUFB</X509Certificate></X509Data></KeyInfo>'
           '<Object><SignatureProperties><SignatureProperty Target="#idPackageSignature">'
           '<SignatureComments xmlns="http://schemas.microsoft.com/office/2006/digsig">ZZQ_SIGNER_COMMENT</SignatureComments>'
           '</SignatureProperty></SignatureProperties></Object></Signature>')
    hlinks = ('<HLinks><vt:vector size="18" baseType="variant">'
              '<vt:variant><vt:i4>1</vt:i4></vt:variant><vt:variant><vt:i4>0</vt:i4></vt:variant>'
              '<vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>5</vt:i4></vt:variant>'
              '<vt:variant><vt:lpwstr>file:///C:\\Users\\ZZQ_HL1_USER\\Dava\\ZZQ_HL1_FILE.docx</vt:lpwstr></vt:variant><vt:variant><vt:lpwstr></vt:lpwstr></vt:variant>'
              '<vt:variant><vt:i4>2</vt:i4></vt:variant><vt:variant><vt:i4>3</vt:i4></vt:variant>'
              '<vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>5</vt:i4></vt:variant>'
              '<vt:variant><vt:lpwstr>https://zzqburo.sharepoint.com/sites/ZZQ_HL2_SITE/Belge.docx</vt:lpwstr></vt:variant><vt:variant><vt:lpwstr>ZZQ_HL2_ANCHOR</vt:lpwstr></vt:variant>'
              '<vt:variant><vt:i4>3</vt:i4></vt:variant><vt:variant><vt:i4>6</vt:i4></vt:variant>'
              '<vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>5</vt:i4></vt:variant>'
              '<vt:variant><vt:lpwstr>mailto:ZZQ_HL3_MAIL@zzqburo.example</vt:lpwstr></vt:variant><vt:variant><vt:lpwstr></vt:lpwstr></vt:variant>'
              '</vt:vector></HLinks>')
    app_xml = app('<Template>ZZQ_APP_TPL.dotm</Template><TotalTime>4321</TotalTime><Pages>1</Pages><Words>9</Words>'
                  '<Company>ZZQ_APP_COMPANY</Company><Manager>ZZQ_APP_MANAGER</Manager>'
                  '<HyperlinkBase>https://zzqburo.sharepoint.com/sites/ZZQ_APP_HLBASE/</HyperlinkBase>'
                  '<HeadingPairs><vt:vector size="2" baseType="variant"><vt:variant><vt:lpstr>Başlık</vt:lpstr></vt:variant>'
                  '<vt:variant><vt:i4>1</vt:i4></vt:variant></vt:vector></HeadingPairs>'
                  '<TitlesOfParts><vt:vector size="1" baseType="lpstr"><vt:lpstr>ZZQ_APP_TITLEPART</vt:lpstr></vt:vector></TitlesOfParts>'
                  '<LinksUpToDate>false</LinksUpToDate><SharedDoc>false</SharedDoc>' + hlinks
                  + '<HyperlinksChanged>false</HyperlinksChanged><AppVersion>16.0000</AppVersion>')
    core_xml = core('<dc:title>ZZQ_CORE_TITLE</dc:title><dc:creator>ZZQ_CORE_CREATOR</dc:creator>'
                    '<cp:lastModifiedBy>ZZQ_CORE_LASTMOD</cp:lastModifiedBy><cp:revision>12</cp:revision>'
                    '<dc:rights>ZZQ_CORE_RIGHTS</dc:rights><dc:source>ZZQ_CORE_SOURCE</dc:source>'
                    '<dc:relation>ZZQ_CORE_RELATION</dc:relation><dc:coverage>ZZQ_CORE_COVERAGE</dc:coverage>'
                    '<dc:type>ZZQ_CORE_TYPE</dc:type><dc:format>ZZQ_CORE_FORMAT</dc:format>'
                    '<cp:version>ZZQ_CORE_VERSION</cp:version><dc:language>tr-TR</dc:language>'
                    '<dcterms:created xsi:type="dcterms:W3CDTF">2026-12-01T09:00:00Z</dcterms:created>'
                    '<dcterms:modified xsi:type="dcterms:W3CDTF">2026-12-02T09:00:00Z</dcterms:modified>')
    ek = {
        "word/media/image1.png": png(), "word/media/image2.png": png(),
        "word/embeddings/Microsoft_Excel_Worksheet1.xlsx": gomulu_xlsx(),
        "word/_rels/settings.xml.rels": settings_rels,
        "word/header1.xml": header, "word/_rels/header1.xml.rels": header_rels,
        "word/webSettings.xml": websettings, "word/_rels/webSettings.xml.rels": web_rels,
        "word/glossary/document.xml": glossary, "word/glossary/_rels/document.xml.rels": glossary_rels,
        "customXml/item1.xml": cx_item, "customXml/itemProps1.xml": cx_props,
        "customXml/_rels/item1.xml.rels": rels([("rId1", "customXmlProps", "itemProps1.xml", False)]),
        "word/comments.xml": comments, "word/people.xml": people,
        "word/webextensions/webextension1.xml": webext, "word/webextensions/taskpanes.xml": taskpanes,
        "word/webextensions/_rels/taskpanes.xml.rels": rels([("rIdWe1", "http://schemas.microsoft.com/office/2011/relationships/webextension", "webextension1.xml", False)]),
        "_xmlsignatures/origin.sigs": "",
        "_xmlsignatures/_rels/origin.sigs.rels": rels([("rIdS1", "http://schemas.openxmlformats.org/package/2006/relationships/digital-signature/signature", "sig1.xml", False)]),
        "_xmlsignatures/sig1.xml": sig,
    }
    ovr = [("word/header1.xml", CT_W + ".header+xml"), ("word/webSettings.xml", CT_W + ".webSettings+xml"),
           ("word/glossary/document.xml", CT_W + ".document.glossary+xml"),
           ("customXml/itemProps1.xml", "application/vnd.openxmlformats-officedocument.customXmlProperties+xml"),
           ("word/comments.xml", CT_W + ".comments+xml"), ("word/people.xml", CT_W + ".people+xml"),
           ("word/webextensions/webextension1.xml", "application/vnd.ms-office.webextension+xml"),
           ("word/webextensions/taskpanes.xml", "application/vnd.ms-office.webextensiontaskpanes+xml"),
           ("_xmlsignatures/sig1.xml", "application/vnd.openxmlformats-package.digital-signature-xmlsignature+xml")]
    dfl = [("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
           ("sigs", "application/vnd.openxmlformats-package.digital-signature-origin")]
    paket = [("rId4", "http://schemas.microsoft.com/office/2011/relationships/webextensiontaskpanes", "word/webextensions/taskpanes.xml", False),
             ("rId5", "http://schemas.openxmlformats.org/package/2006/relationships/digital-signature/origin", "_xmlsignatures/origin.sigs", False)]
    return temel(govde, ek, ovr, doc_rels, paket, dfl, core_xml, app_xml, settings)


def izli(tur: str) -> dict:
    """Yalnız tek bir izli değişiklik türü: uyarı çıkıyor mu, yazar değişiyor mu."""
    a = 'w:author="ZZQ_{}_AUTHOR" w:date="2026-12-03T11:00:00Z"'
    if tur == "tasima":
        govde = (f'<w:p><w:moveFromRangeStart w:id="1" w:name="move1" {a.format("MOVFROMRANGE")}/>'
                 f'<w:moveFrom w:id="2" {a.format("MOVFROM")}><w:r><w:t>GORUNUR_R2_TASINAN</w:t></w:r></w:moveFrom>'
                 '<w:moveFromRangeEnd w:id="1"/></w:p>' + p("GORUNUR_R2_ARA")
                 + f'<w:p><w:moveToRangeStart w:id="3" w:name="move1" {a.format("MOVTORANGE")}/>'
                 f'<w:moveTo w:id="4" {a.format("MOVTO")}><w:r><w:t>GORUNUR_R2_TASINAN</w:t></w:r></w:moveTo>'
                 '<w:moveToRangeEnd w:id="3"/></w:p>')
    elif tur == "satir":
        govde = ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid><w:gridCol w:w="4000"/></w:tblGrid>'
                 '<w:tr><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr>' + p("GORUNUR_R2_SATIR1") + '</w:tc></w:tr>'
                 f'<w:tr><w:trPr><w:ins w:id="7" {a.format("ROWINS")}/></w:trPr><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr><w:p/></w:tc></w:tr>'
                 '</w:tbl>' + p("GORUNUR_R2_SONRA"))
    elif tur == "hucre":
        govde = ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid><w:gridCol w:w="4000"/><w:gridCol w:w="4000"/></w:tblGrid>'
                 '<w:tr><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr>' + p("GORUNUR_R2_HUCRE1") + '</w:tc>'
                 f'<w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/><w:cellIns w:id="8" {a.format("CELLINS")}/></w:tcPr><w:p/></w:tc></w:tr>'
                 '</w:tbl>' + p("GORUNUR_R2_SONRA"))
    elif tur == "bicim":
        govde = (f'<w:p><w:pPr><w:rPr><w:ins w:id="9" {a.format("PMARKINS")}/></w:rPr></w:pPr><w:r><w:t>GORUNUR_R2_PARAGRAF</w:t></w:r></w:p>'
                 '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
                 f'<w:tblPrChange w:id="10" {a.format("TBLPR")}><w:tblPr><w:tblW w:w="5000" w:type="dxa"/></w:tblPr></w:tblPrChange></w:tblPr>'
                 '<w:tblGrid><w:gridCol w:w="4000"/></w:tblGrid><w:tr><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/>'
                 f'<w:tcPrChange w:id="11" {a.format("TCPR")}><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr></w:tcPrChange></w:tcPr>'
                 + p("GORUNUR_R2_HUCRE") + '</w:tc></w:tr></w:tbl>'
                 f'<w:p><w:pPr><w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:sectPrChange w:id="12" {a.format("SECTPR")}><w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr></w:sectPrChange></w:sectPr></w:pPr></w:p>')
    else:
        raise ValueError(tur)
    return temel(govde)


def karisik_tirnak() -> dict:
    """Word dışı üretici: tek tırnak, '=' çevresinde boşluk ve satır sonu, değerde " ve >, CDATA, XML yorumu."""
    govde = ("<w:p w:rsidR = '00ZZ0A01'\n w:rsidRDefault='00ZZ0A01'><w:r w:rsidRPr='00ZZ0A02'><w:t xml:space='preserve'>"
             "GORUNUR_R2_TIRNAK 'tek' \"çift\" a&gt;b</w:t></w:r></w:p>"
             "<w:p><w:r><w:t><![CDATA[GORUNUR_R2_CDATA <x> 'q' \"w\" ]]></w:t></w:r></w:p>"
             "<!-- ZZQ_XML_COMMENT w:author='ZZQ_IN_XML_COMMENT' -->"
             "<w:p><w:hyperlink r:id = 'rIdSqWeb'><w:r><w:t>GORUNUR_R2_SQ_LINK</w:t></w:r></w:hyperlink></w:p>"
             "<w:p><w:r><w:drawing><wp:inline><wp:extent cx='914400' cy='914400'/><wp:docPr id='31' name='ZZQ_SQ_DOCPR_NAME' descr='ZZQ_SQ_ALT'/>"
             "<a:graphic><a:graphicData uri='http://schemas.openxmlformats.org/drawingml/2006/picture'><pic:pic><pic:nvPicPr>"
             "<pic:cNvPr id='31' name='ZZQ_SQ_CNVPR' descr='ZZQ_SQ_ALT2'/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:link='rIdSqImg'/></pic:blipFill>"
             "<pic:spPr/></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
             "<w:p><w:r><w:commentReference w:id='0'/></w:r></w:p>")
    rels_sq = ("<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n"
               f"<Relationships xmlns='{PKG}'>"
               f"<Relationship Id='rIdSt' Type='{RT}styles' Target='styles.xml'/>"
               f"<Relationship Id='rIdSe' Type='{RT}settings' Target='settings.xml'/>"
               f"<Relationship Id='rIdSqWeb' Type='{RT}hyperlink' Target='https://zzqkeep.example.com/KEEP_SQ_WEB' TargetMode='External'/>"
               f"<Relationship Id = 'rIdSqImg'\n Type = '{RT}image' Target = 'https://zzqburo.sharepoint.com/sites/ZZQ_SQ_IMG_SITE/a.png' TargetMode = 'External'/>"
               f"<Relationship Id='rIdSqTpl' Type='{RT}oleObject' Target='file:///C:/Users/ZZQ_SQ_OLE_USER/a.xlsx' TargetMode='External'/>"
               f"<Relationship Id='rIdCm' Type='{RT}comments' Target='comments.xml'/>"
               "</Relationships>")
    settings = (DECL + f"<w:settings xmlns:w='{W}' xmlns:r='{R}'>"
                "<w:docVars><w:docVar w:name='ZZQ_SQ_DOCVAR' w:val='a\"ZZQ_SQ_DOCVAL&gt;b'/></w:docVars>"
                "<w:rsids><w:rsidRoot w:val='00ZZ0A01'/><w:rsid w:val='00ZZ0A01'/></w:rsids></w:settings>")
    core_xml = ("<?xml version='1.0' encoding='UTF-8'?>\n<cp:coreProperties "
                "xmlns:cp='http://schemas.openxmlformats.org/package/2006/metadata/core-properties' "
                "xmlns:dc='http://purl.org/dc/elements/1.1/' xmlns:dcterms='http://purl.org/dc/terms/' "
                "xmlns:xsi='http://www.w3.org/2001/XMLSchema-instance'>"
                "<dc:creator>ZZQ_SQ_CREATOR</dc:creator><cp:lastModifiedBy>ZZQ_SQ_LASTMOD</cp:lastModifiedBy>"
                "<dc:publisher>ZZQ_SQ_PUBLISHER</dc:publisher>"
                "<dcterms:created xsi:type='dcterms:W3CDTF'>2026-12-01T09:00:00Z</dcterms:created></cp:coreProperties>")
    app_xml = ("<?xml version='1.0' encoding='UTF-8'?>\n<Properties xmlns='http://schemas.openxmlformats.org/officeDocument/2006/extended-properties' "
               "xmlns:vt='http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes'>"
               "<Company>ZZQ_SQ_COMPANY</Company><HLinks><vt:vector size='6' baseType='variant'><vt:variant><vt:i4>1</vt:i4></vt:variant>"
               "<vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>5</vt:i4></vt:variant>"
               "<vt:variant><vt:lpwstr>file:///C:\\Users\\ZZQ_SQ_HL_USER\\a.docx</vt:lpwstr></vt:variant><vt:variant><vt:lpwstr/></vt:variant>"
               "</vt:vector></HLinks></Properties>")
    comments = (DECL + f"<w:comments xmlns:w='{W}'><w:comment w:id='0' w:author='ZZQ_SQ_CM_AUTHOR' w:initials='ZQS' w:date='2026-12-01T10:00:00Z'>"
                "<w:p><w:r><w:t>ZZQ_SQ_CM_TEXT</w:t></w:r></w:p></w:comment></w:comments>")
    parcalar = temel(govde, {"word/comments.xml": comments}, [("word/comments.xml", CT_W + ".comments+xml")],
                     core_xml=core_xml, app_xml=app_xml, settings=settings)
    parcalar["word/_rels/document.xml.rels"] = rels_sq
    return parcalar


def kapi(tur: str) -> dict:
    """İkinci taramayı (ElementTree kapısı) tetiklemesi beklenen ya da kapının bakmadığı yerler."""
    if tur == "core-cdata":
        return temel(p("GORUNUR_R2_KAPI"), core_xml=core("<dc:creator><![CDATA[ZZQ_CDATA_CREATOR]]></dc:creator>"))
    if tur == "core-onek":
        return temel(p("GORUNUR_R2_KAPI"), core_xml=core("<d:creator>ZZQ_PREFIX_CREATOR</d:creator><d:title>ZZQ_PREFIX_TITLE</d:title>",
                                                          ' xmlns:d="http://purl.org/dc/elements/1.1/"'))
    if tur == "app-cdata":
        return temel(p("GORUNUR_R2_KAPI"), app_xml=app("<Company><![CDATA[ZZQ_APP_CDATA_COMPANY]]></Company>"
                                                        "<Manager>ZZQ_APP_M<!-- x -->ANAGER_SPLIT</Manager>"))
    if tur == "app-onek":
        return temel(p("GORUNUR_R2_KAPI"), app_xml=(
            DECL + '<ep:Properties xmlns:ep="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            '<ep:Company>ZZQ_APP_PREFIX_COMPANY</ep:Company><ep:Manager>ZZQ_APP_PREFIX_MANAGER</ep:Manager>'
            '<ep:Template>ZZQ_APP_PREFIX_TPL</ep:Template></ep:Properties>'))
    if tur == "gizli-cdata":
        return temel(p("GORUNUR_R2_KAPI") + '<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t><![CDATA[ZZQ_HIDDEN_CDATA]]></w:t></w:r></w:p>')
    if tur == "yorum-cdata":
        cm = (DECL + f'<w:comments xmlns:w="{W}"><w:comment w:id="0" w:author="Yazar 1"><w:p><w:r><w:t><![CDATA[ZZQ_CM_CDATA]]></w:t></w:r></w:p>'
              '</w:comment></w:comments>')
        return temel(p("GORUNUR_R2_KAPI") + '<w:p><w:r><w:commentReference w:id="0"/></w:r></w:p>', {"word/comments.xml": cm},
                     [("word/comments.xml", CT_W + ".comments+xml")], doc_rels=[("rIdCm", "comments", "comments.xml", False)])
    raise ValueError(tur)


def yaz(yol: Path, parcalar: dict) -> None:
    with zipfile.ZipFile(yol, "w", zipfile.ZIP_DEFLATED) as zf:
        for ad in ["[Content_Types].xml"] + [a for a in parcalar if a != "[Content_Types].xml"]:
            v = parcalar[ad]
            zf.writestr(ad, v if isinstance(v, bytes) else v.encode("utf-8"))


DOSYALAR = {
    "r2-dis-iliski.docx": dis_iliski,
    "r2-izli-tasima.docx": lambda: izli("tasima"),
    "r2-izli-satir.docx": lambda: izli("satir"),
    "r2-izli-hucre.docx": lambda: izli("hucre"),
    "r2-izli-bicim.docx": lambda: izli("bicim"),
    "r2-karisik-tirnak.docx": karisik_tirnak,
    "r2-kapi-core-cdata.docx": lambda: kapi("core-cdata"),
    "r2-kapi-core-onek.docx": lambda: kapi("core-onek"),
    "r2-kapi-app-cdata.docx": lambda: kapi("app-cdata"),
    "r2-kapi-app-onek.docx": lambda: kapi("app-onek"),
    "r2-kapi-gizli-cdata.docx": lambda: kapi("gizli-cdata"),
    "r2-kapi-yorum-cdata.docx": lambda: kapi("yorum-cdata"),
}

if __name__ == "__main__":
    cikis = Path(sys.argv[1])
    cikis.mkdir(parents=True, exist_ok=True)
    for ad, f in DOSYALAR.items():
        yaz(cikis / ad, f())
    print("yazildi:", sorted(DOSYALAR))
