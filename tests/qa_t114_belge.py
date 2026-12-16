"""T114 Kalite r1 sentetik belge üreticisi (QA'nın `betik/qa_uret.py` dosyası, kod değiştirilmeden alındı).

Bu üretici geliştiricinin testlerinden bağımsız yazıldı; `test_temizlik_qa.py` her QA dosyasını bununla üretir.
Her gizli değer "ZZQ", her görünen metin "GORUNUR" ile başlar. Bütün adlar uydurmadır; gerçek belge yoktur.

QA'nın özgün açıklaması:
T114 QA r1: bağımsız sentetik .docx üretici (geliştiricinin kanit_uret.py ve test dosyasından bağımsız).

Her gizli değer benzersiz bir "ZZQ" işaretiyle başlar; temizlikten sonra her parça bu işaretler için taranır.
Görünen metin "GORUNUR" ile başlar ve temiz kopyada kalmalıdır. Bütün adlar uydurmadır.

Kullanım: python qa_uret.py <çıktı klasörü>
"""
import struct
import sys
import zipfile
import zlib
from pathlib import Path

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
      'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
      'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="w14 w15"')
DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
RELNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKGREL = "http://schemas.openxmlformats.org/package/2006/relationships"


def png() -> bytes:
    def parca(tur, veri):
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + parca(b"IDAT", zlib.compress(b"\x00\xff\xff\xff")) + parca(b"IEND", b""))


def run(t, rsid="00FACAD3", gizli=False, gizli_val=None):
    rpr = ""
    if gizli:
        rpr = "<w:rPr><w:vanish/></w:rPr>" if gizli_val is None else f'<w:rPr><w:vanish w:val="{gizli_val}"/></w:rPr>'
    return f'<w:r w:rsidR="{rsid}" w:rsidRPr="{rsid}">{rpr}<w:t xml:space="preserve">{t}</w:t></w:r>'


_SAYAC = [0x10000000]


def para(icerik, rsid="00FACAD4", ppr=""):
    _SAYAC[0] += 1  # benzersiz w14:paraId (Word yinelenen kimlikte onarım isteyebilir)
    return (f'<w:p w:rsidR="{rsid}" w:rsidRDefault="{rsid}" w:rsidP="{rsid}" w14:paraId="{_SAYAC[0]:08X}" w14:textId="77777777">'
            f"{ppr}{icerik}</w:p>")


def rels(liste, paket=False):
    sat = "".join(f'<Relationship Id="{i}" Type="{t}" Target="{h}"{" TargetMode=" + chr(34) + "External" + chr(34) if dis else ""}/>'
                  for i, t, h, dis in liste)
    return DECL + f'<Relationships xmlns="{PKGREL}">{sat}</Relationships>'


def belge(izli: bool, sablon_http: bool, uzak_tirnak: bool = False) -> dict:
    p = {}
    ct_override = [
        ("/word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
        ("/word/styles.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"),
        ("/word/settings.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"),
        ("/word/numbering.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"),
        ("/word/header1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"),
        ("/word/footer1.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"),
        ("/word/footnotes.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"),
        ("/word/endnotes.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml"),
        ("/word/comments.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"),
        ("/word/commentsExtended.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml"),
        ("/word/commentsIds.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsIds+xml"),
        ("/word/people.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml"),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
        ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml"),
        ("/docProps/custom.xml", "application/vnd.openxmlformats-officedocument.custom-properties+xml"),
        ("/customXml/itemProps1.xml", "application/vnd.openxmlformats-officedocument.customXmlProperties+xml"),
    ]
    p["[Content_Types].xml"] = (DECL + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
        '<Default Extension="jpeg" ContentType="image/jpeg"/>'
        '<Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.printerSettings"/>'
        + "".join(f'<Override PartName="{a}" ContentType="{t}"/>' for a, t in ct_override) + "</Types>")
    p["_rels/.rels"] = rels([
        ("rId1", RELNS + "/officeDocument", "word/document.xml", False),
        ("rId2", PKGREL + "/metadata/core-properties", "docProps/core.xml", False),
        ("rId3", RELNS + "/extended-properties", "docProps/app.xml", False),
        ("rId4", RELNS + "/custom-properties", "docProps/custom.xml", False),
        ("rId5", PKGREL + "/metadata/thumbnail", "docProps/thumbnail.jpeg", False),
    ])
    p["docProps/thumbnail.jpeg"] = png()
    p["docProps/core.xml"] = (DECL +
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:title>ZZQ_CORE_TITLE</dc:title><dc:subject>ZZQ_CORE_SUBJECT</dc:subject>"
        "<dc:creator>ZZQ_CORE_CREATOR</dc:creator><cp:keywords>ZZQ_CORE_KEYWORDS</cp:keywords>"
        "<dc:description>ZZQ_CORE_DESCRIPTION</dc:description><cp:lastModifiedBy>ZZQ_CORE_LASTMODBY</cp:lastModifiedBy>"
        "<cp:revision>4242</cp:revision><cp:lastPrinted>2019-03-17T08:09:00Z</cp:lastPrinted>"
        '<dcterms:created xsi:type="dcterms:W3CDTF">2019-03-15T07:01:00Z</dcterms:created>'
        '<dcterms:modified xsi:type="dcterms:W3CDTF">2019-03-16T07:02:00Z</dcterms:modified>'
        "<cp:category>ZZQ_CORE_CATEGORY</cp:category><cp:contentStatus>ZZQ_CORE_STATUS</cp:contentStatus>"
        "<dc:identifier>ZZQ_CORE_IDENTIFIER</dc:identifier>"
        "</cp:coreProperties>")
    p["docProps/app.xml"] = (DECL +
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        "<Template>ZZQ_APP_TEMPLATE.dotm</Template><TotalTime>777</TotalTime><Pages>1</Pages><Words>20</Words>"
        "<Application>Microsoft Office Word</Application><DocSecurity>0</DocSecurity>"
        "<Manager>ZZQ_APP_MANAGER</Manager><Company>ZZQ_APP_COMPANY</Company>"
        "<HeadingPairs><vt:vector size=\"2\" baseType=\"variant\"><vt:variant><vt:lpstr>Title</vt:lpstr></vt:variant>"
        "<vt:variant><vt:i4>1</vt:i4></vt:variant></vt:vector></HeadingPairs>"
        "<TitlesOfParts><vt:vector size=\"1\" baseType=\"lpstr\"><vt:lpstr>ZZQ_APP_TITLEPART</vt:lpstr></vt:vector></TitlesOfParts>"
        "<LinksUpToDate>false</LinksUpToDate>"
        "<HyperlinkBase>ZZQ_APP_HLINKBASE</HyperlinkBase>"
        "<HLinks><vt:vector size=\"6\" baseType=\"variant\">"
        "<vt:variant><vt:i4>1</vt:i4></vt:variant><vt:variant><vt:i4>0</vt:i4></vt:variant>"
        "<vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>5</vt:i4></vt:variant>"
        "<vt:variant><vt:lpwstr>file:///C:\\Users\\ZZQ_HLINKS_USER\\Dava\\ZZQ_HLINKS_FILE.docx</vt:lpwstr></vt:variant>"
        "<vt:variant><vt:lpwstr></vt:lpwstr></vt:variant></vt:vector></HLinks>"
        "<AppVersion>16.0000</AppVersion></Properties>")
    p["docProps/custom.xml"] = (DECL +
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="ZZQ_CUSTOM_NAME">'
        "<vt:lpwstr>ZZQ_CUSTOM_VALUE</vt:lpwstr></property>"
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="ZZQ_CUSTOM_NAME2">'
        "<vt:i4>9911</vt:i4></property></Properties>")
    p["customXml/item1.xml"] = DECL + "<ZZQKok><Muvekkil>ZZQ_CUSTOMXML_CLIENT</Muvekkil><DosyaNo>ZZQ_CUSTOMXML_DOSYA</DosyaNo></ZZQKok>"
    p["customXml/itemProps1.xml"] = (DECL + '<ds:datastoreItem ds:itemID="{11111111-2222-3333-4444-555555555555}" '
        'xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml"><ds:schemaRefs/></ds:datastoreItem>')
    p["customXml/_rels/item1.xml.rels"] = rels([("rId1", RELNS + "/customXmlProps", "itemProps1.xml", False)])
    p["word/printerSettings/printerSettings1.bin"] = b"\x00\x01ZZQ_PRINTER_NAME\\\\ZZQPRINTSRV\x00" * 4

    sablon = ("https://zzqburo.sharepoint.com/sites/ZZQ_SP_SITE/Sablonlar/ZZQ_SP_TEMPLATE.dotx" if sablon_http
              else "file:///C:\\Users\\ZZQ_TPL_USER\\AppData\\Roaming\\Microsoft\\Templates\\ZZQ_TPL_FILE.dotm")
    p["word/_rels/settings.xml.rels"] = rels([("rId1", RELNS + "/attachedTemplate", sablon, True)])
    p["word/settings.xml"] = (DECL + f'<w:settings {NS}><w:zoom w:percent="100"/>'
        '<w:attachedTemplate r:id="rId1"/><w:defaultTabStop w:val="708"/>'
        '<w:characterSpacingControl w:val="doNotCompress"/>'
        '<w:footnotePr><w:footnote w:id="-1"/><w:footnote w:id="0"/></w:footnotePr>'
        '<w:endnotePr><w:endnote w:id="-1"/><w:endnote w:id="0"/></w:endnotePr>'
        '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
        '<w:docVars><w:docVar w:name="ZZQ_DOCVAR_NAME" w:val="ZZQ_DOCVAR_VALUE"/></w:docVars>'
        '<w:rsids><w:rsidRoot w:val="00FACADE"/><w:rsid w:val="00FACAD1"/><w:rsid w:val="00FACAD2"/></w:rsids>'
        '<w:themeFontLang w:val="tr-TR"/><w:decimalSymbol w:val=","/><w:listSeparator w:val=";"/>'
        '<w15:docId w15:val="{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}"/></w:settings>')
    p["word/styles.xml"] = (DECL + f'<w:styles {NS}>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/>'
        '<w:rsid w:val="00FACAD5"/></w:style>'
        '<w:style w:type="character" w:styleId="ZZQGizliBicem"><w:name w:val="ZZQ Gizli Bicem"/><w:rsid w:val="00FACAD6"/>'
        "<w:rPr><w:vanish/></w:rPr></w:style>"
        '<w:style w:type="character" w:styleId="FootnoteReference"><w:name w:val="footnote reference"/>'
        '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
        '<w:style w:type="character" w:styleId="CommentReference"><w:name w:val="annotation reference"/></w:style>'
        "</w:styles>")
    num_rpr = ('<w:rPr><w:b/><w:rPrChange w:id="90" w:author="ZZQ_NUM_RPRCHANGE_AUTHOR" w:date="2018-01-01T00:00:00Z">'
               "<w:rPr/></w:rPrChange></w:rPr>" if izli else "<w:rPr><w:b/></w:rPr>")
    p["word/numbering.xml"] = (DECL + f'<w:numbering {NS}>'
        '<w:abstractNum w:abstractNumId="0"><w:nsid w:val="12345678"/><w:multiLevelType w:val="hybridMultilevel"/>'
        f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/><w:lvlJc w:val="left"/>'
        f'<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>{num_rpr}</w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')

    ins_h = ('<w:ins w:id="80" w:author="ZZQ_HDR_INS_AUTHOR" w:date="2018-02-02T00:00:00Z">'
             + run("GORUNUR_HDR_INS") + "</w:ins>") if izli else ""
    p["word/header1.xml"] = (DECL + f'<w:hdr {NS}>'
        + para(run("GORUNUR_HEADER ") + run("ZZQ_HIDDEN_HEADER", gizli=True) + ins_h) + "</w:hdr>")
    p["word/footer1.xml"] = (DECL + f'<w:ftr {NS}>'
        + para(run("GORUNUR_FOOTER ") + run("ZZQ_HIDDEN_FOOTER", gizli=True, gizli_val="true")) + "</w:ftr>")
    sep = ('<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
           '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>')
    ins_f = ('<w:ins w:id="81" w:author="ZZQ_FN_INS_AUTHOR" w:date="2018-03-03T00:00:00Z">'
             + run("GORUNUR_FN_INS") + "</w:ins>") if izli else ""
    p["word/footnotes.xml"] = (DECL + f'<w:footnotes {NS}>{sep}<w:footnote w:id="1">'
        + para('<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteRef/></w:r>'
               + run(" GORUNUR_FOOTNOTE ") + run("ZZQ_HIDDEN_FOOTNOTE", gizli=True) + ins_f)
        + "</w:footnote></w:footnotes>")
    p["word/endnotes.xml"] = (DECL + f'<w:endnotes {NS}>' + sep.replace("footnote", "endnote") + '<w:endnote w:id="1">'
        + para('<w:r><w:endnoteRef/></w:r>' + run(" GORUNUR_ENDNOTE ") + run("ZZQ_HIDDEN_ENDNOTE", gizli=True))
        + "</w:endnote></w:endnotes>")
    p["word/comments.xml"] = (DECL + f'<w:comments {NS}>'
        '<w:comment w:id="0" w:author="ZZQ_COMMENT_AUTHOR" w:date="2018-04-04T00:00:00Z" w:initials="ZQA">'
        '<w:p w14:paraId="0C0C0C01" w14:textId="77777777"><w:r><w:annotationRef/></w:r><w:r><w:t>ZZQ_COMMENT_BODY</w:t></w:r></w:p></w:comment>'
        '<w:comment w:id="1" w:author="ZZQ_REPLY_AUTHOR" w:date="2018-04-05T00:00:00Z" w:initials="ZQR">'
        '<w:p w14:paraId="0C0C0C02" w14:textId="77777777"><w:r><w:annotationRef/></w:r><w:r><w:t>ZZQ_REPLY_BODY</w:t></w:r></w:p></w:comment>'
        "</w:comments>")
    p["word/commentsExtended.xml"] = (DECL + f'<w15:commentsEx {NS}>'
        '<w15:commentEx w15:paraId="0C0C0C01" w15:done="0"/>'
        '<w15:commentEx w15:paraId="0C0C0C02" w15:paraIdParent="0C0C0C01" w15:done="0"/></w15:commentsEx>')
    p["word/commentsIds.xml"] = (DECL + '<w16cid:commentsIds xmlns:w16cid="http://schemas.microsoft.com/office/word/2016/wordml/cid">'
        '<w16cid:commentId w16cid:paraId="0C0C0C01" w16cid:durableId="11111111"/>'
        '<w16cid:commentId w16cid:paraId="0C0C0C02" w16cid:durableId="22222222"/></w16cid:commentsIds>')
    p["word/people.xml"] = (DECL + f'<w15:people {NS}>'
        '<w15:person w15:author="ZZQ_COMMENT_AUTHOR"><w15:presenceInfo w15:providerId="AD" w15:userId="S::ZZQ_PRESENCE_USERID@zzqburo.example::abc"/></w15:person>'
        '<w15:person w15:author="ZZQ_REPLY_AUTHOR"><w15:presenceInfo w15:providerId="None" w15:userId="ZZQ_PRESENCE_USERID2"/></w15:person>'
        "</w15:people>")
    p["word/media/image1.png"] = png()

    rels_doc = [
        ("rId1", RELNS + "/styles", "styles.xml", False),
        ("rId2", RELNS + "/settings", "settings.xml", False),
        ("rId3", RELNS + "/numbering", "numbering.xml", False),
        ("rId4", RELNS + "/header", "header1.xml", False),
        ("rId5", RELNS + "/footer", "footer1.xml", False),
        ("rId6", RELNS + "/footnotes", "footnotes.xml", False),
        ("rId7", RELNS + "/endnotes", "endnotes.xml", False),
        ("rId8", RELNS + "/comments", "comments.xml", False),
        ("rId9", "http://schemas.microsoft.com/office/2011/relationships/commentsExtended", "commentsExtended.xml", False),
        ("rId10", "http://schemas.microsoft.com/office/2016/09/relationships/commentsIds", "commentsIds.xml", False),
        ("rId11", "http://schemas.microsoft.com/office/2011/relationships/people", "people.xml", False),
        ("rId12", RELNS + "/customXml", "../customXml/item1.xml", False),
        ("rId13", RELNS + "/image", "media/image1.png", False),
        ("rId14", RELNS + "/hyperlink", "file:///\\\\ZZQSERVER\\ZZQ_UNC_SHARE\\ic_yazi.docx", True),
        ("rId15", RELNS + "/hyperlink", "https://www.mevzuat.gov.tr/", True),
        ("rId16", RELNS + "/image", "file:///C:\\Users\\ZZQ_LINKIMG_USER\\Pictures\\ZZQ_LINKIMG.png", True),
        ("rId17", RELNS + "/printerSettings", "printerSettings/printerSettings1.bin", False),
        ("rId18", RELNS + "/hyperlink", "mailto:GORUNUR_MAIL@ornek.example", True),
    ]
    p["word/_rels/document.xml.rels"] = rels(rels_doc)

    def resim(rid, dpr_id, link=False):
        blip = f'<a:blip r:{"link" if link else "embed"}="{rid}"/>'
        return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
                '<wp:extent cx="91440" cy="91440"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
                f'<wp:docPr id="{dpr_id}" name="ZZQ_DOCPR_NAME{dpr_id}.jpg" descr="ZZQ_IMG_ALT{dpr_id}" title="ZZQ_IMG_TITLE{dpr_id}"/>'
                '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
                '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
                f'<pic:nvPicPr><pic:cNvPr id="0" name="C:\\Users\\ZZQ_PICPATH_USER\\ZZQ_PIC_FILE{dpr_id}.png" descr="ZZQ_PIC_DESCR{dpr_id}"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill>{blip}<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="91440" cy="91440"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
                "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>")

    govde = []
    govde.append(para(run("GORUNUR_BODY_1 ") + run("ZZQ_HIDDEN_BODY", gizli=True) + run(" GORUNUR_BODY_2")))
    govde.append(para('<w:commentRangeStart w:id="0"/><w:commentRangeStart w:id="1"/>' + run("GORUNUR_YORUMLU")
                      + '<w:commentRangeEnd w:id="0"/><w:commentRangeEnd w:id="1"/>'
                      '<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:commentReference w:id="0"/></w:r>'
                      '<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:commentReference w:id="1"/></w:r>'))
    govde.append(para(run("GORUNUR_DIPNOTLU") + '<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteReference w:id="1"/></w:r>'
                      + '<w:r><w:endnoteReference w:id="1"/></w:r>'))
    govde.append(para('<w:hyperlink r:id="rId14"><w:r><w:t>GORUNUR_UNC_LINK</w:t></w:r></w:hyperlink>'
                      '<w:hyperlink r:id="rId15"><w:r><w:t>GORUNUR_WEB_LINK</w:t></w:r></w:hyperlink>'
                      '<w:hyperlink r:id="rId18"><w:r><w:t>GORUNUR_MAIL_LINK</w:t></w:r></w:hyperlink>'))
    govde.append(para(resim("rId13", 1) + resim("rId16", 2, link=True)))
    govde.append(para('<w:permStart w:id="5" w:ed="ZZQDOMAIN\\ZZQ_PERM_USER"/>' + run("GORUNUR_IZINLI")
                      + '<w:permEnd w:id="5"/>'))
    govde.append(para('<w:sdt><w:sdtPr><w:alias w:val="Muvekkil"/><w:id w:val="123"/>'
                      '<w:dataBinding w:prefixMappings="" w:xpath="/ZZQKok[1]/Muvekkil[1]" '
                      'w:storeItemID="{11111111-2222-3333-4444-555555555555}"/></w:sdtPr>'
                      "<w:sdtContent>" + run("GORUNUR_SDT") + "</w:sdtContent></w:sdt>"))
    govde.append(para(run("GORUNUR_BICEMLI ") + '<w:r><w:rPr><w:rStyle w:val="ZZQGizliBicem"/></w:rPr><w:t>ZZQ_STYLE_HIDDEN</w:t></w:r>'))
    govde.append(para('<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                      '<w:r><w:instrText xml:space="preserve"> INCLUDETEXT "C:\\\\Users\\\\ZZQ_FIELD_USER\\\\x.docx" </w:instrText></w:r>'
                      '<w:r><w:fldChar w:fldCharType="separate"/></w:r>' + run("GORUNUR_ALAN") +
                      '<w:r><w:fldChar w:fldCharType="end"/></w:r>'))
    tablo = ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid><w:gridCol w:w="4000"/></w:tblGrid>'
             '<w:tr w:rsidR="00FACAD7" w:rsidTr="00FACAD7"><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr>'
             + para(run("GORUNUR_HUCRE ") + run("ZZQ_HIDDEN_CELL", gizli=True)) + "</w:tc></w:tr></w:tbl>")
    govde.append(tablo)
    govde.append(para(run("GORUNUR_MADDE"), ppr='<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'))
    if izli:
        govde.append(para(run("GORUNUR_ONCE ")
                          + '<w:ins w:id="70" w:author="ZZQ_INS_AUTHOR" w:date="2018-05-05T00:00:00Z">' + run("GORUNUR_EKLENEN") + "</w:ins>"
                          + '<w:del w:id="71" w:author="ZZQ_DEL_AUTHOR" w:date="2018-06-06T00:00:00Z">'
                          '<w:r w:rsidDel="00FACAD8"><w:delText>GORUNUR_SILINEN</w:delText></w:r></w:del>'
                          + '<w:r><w:rPr><w:b/><w:rPrChange w:id="72" w:author="ZZQ_RPRCHANGE_AUTHOR" w:date="2018-07-07T00:00:00Z"><w:rPr/></w:rPrChange></w:rPr><w:t>GORUNUR_KALIN</w:t></w:r>',
                          ppr='<w:pPr><w:pPrChange w:id="73" w:author="ZZQ_PPRCHANGE_AUTHOR" w:date="2018-08-08T00:00:00Z"><w:pPr/></w:pPrChange></w:pPr>'))
    sect = ('<w:sectPr w:rsidR="00FACAD9" w:rsidSect="00FACAD9"><w:headerReference w:type="default" r:id="rId4"/>'
            '<w:footerReference w:type="default" r:id="rId5"/><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')
    p["word/document.xml"] = DECL + f'<w:document {NS}><w:body>' + "".join(govde) + sect + "</w:body></w:document>"
    if uzak_tirnak:
        # Word dışı üreticiler (tek tırnaklı öznitelik): sağlamlık denemesi, Word'e açılış için değil.
        d = p["word/document.xml"]
        d = d.replace('w:rsidR="00FACAD3"', "w:rsidR='00FACAD3'").replace('w:author="ZZQ_INS_AUTHOR"', "w:author='ZZQ_INS_AUTHOR'")
        p["word/document.xml"] = d
        c = p["word/comments.xml"].replace('w:author="ZZQ_COMMENT_AUTHOR"', "w:author='ZZQ_COMMENT_AUTHOR'")
        p["word/comments.xml"] = c
        p["docProps/core.xml"] = p["docProps/core.xml"].replace(
            "<dc:identifier>", "<dc:publisher>ZZQ_DC_PUBLISHER</dc:publisher><dc:contributor>ZZQ_DC_CONTRIB</dc:contributor><dc:identifier>")
    return p


def yaz(yol: Path, parcalar: dict) -> None:
    with zipfile.ZipFile(yol, "w", zipfile.ZIP_DEFLATED) as zf:
        for ad, v in parcalar.items():
            zf.writestr(ad, v if isinstance(v, bytes) else v.encode("utf-8"))


if __name__ == "__main__":
    cikis = Path(sys.argv[1])
    cikis.mkdir(parents=True, exist_ok=True)
    yaz(cikis / "qa-tam.docx", belge(izli=False, sablon_http=False))
    yaz(cikis / "qa-izli.docx", belge(izli=True, sablon_http=False))
    yaz(cikis / "qa-sablon-http.docx", belge(izli=False, sablon_http=True))
    yaz(cikis / "qa-uretici.docx", belge(izli=False, sablon_http=False, uzak_tirnak=True))
    print("yazildi:", sorted(p.name for p in cikis.glob("qa-*.docx")))
