; ArthurMask kurulum paketi (Inno Setup 6)
; ISCC.exe /DSurum=1.5.1 /DKaynak=E:\arthur-mask-derleme\ArthurMask /OE:\arthur-mask-derleme paketleme\ArthurMask.iss

#ifndef Surum
  #define Surum "1.5.1"
#endif
#ifndef Kaynak
  #define Kaynak "E:\arthur-mask-derleme\ArthurMask"
#endif

[Setup]
AppId={{8F3C2B7E-4D1A-4E7B-9C55-A7D1E0B3F412}
AppName=ArthurMask
AppVersion={#Surum}
AppVerName=ArthurMask {#Surum}
AppPublisher=ArthurLegal
AppPublisherURL=https://github.com/beerbottle90/ArthurLegal
AppSupportURL=https://github.com/beerbottle90/ArthurLegal
AppUpdatesURL=https://github.com/beerbottle90/ArthurLegal/releases/tag/arthur-mask
; Kurulum klasörü teknik yoldur: ArthurLegal ve UYAP bu Python'u bu yolda arar; ürün adı değişse de klasör kalır.
DefaultDirName={localappdata}\Programs\Arthur Mask
DisableDirPage=yes
DefaultGroupName=ArthurMask
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename=ArthurMask-Kurulum
SetupIconFile={#Kaynak}\ArthurMask.ico
UninstallDisplayIcon={app}\ArthurMask.ico
UninstallDisplayName=ArthurMask
LicenseFile={#Kaynak}\belgeler\LICENSE.txt
Compression=lzma2/normal
SolidCompression=yes
LZMANumBlockThreads=8
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ShowLanguageDialog=no

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Kısayollar:"

[InstallDelete]
; Güncellemede eski sürümün kütüphaneleri ve derlenmiş modülü tamamen değiştirilir.
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\app"
; 1.1.3: ürün adı bitişik yazılır; eski adlı kısayollar yeni adlılarla değiştirilir.
Type: files; Name: "{userprograms}\Arthur Mask.lnk"
Type: files; Name: "{userprograms}\Arthur Mask Kullanım Notları.lnk"
; T049: kısayollar sürüm taşır ("ArthurMask <sürüm>", ArthurLegal'in kısayolları gibi). Yeni adlar yazılmadan önce
; sürümsüz ve sürümlü (önceki ya da aynı) adlar silinir, güncellemeden eski bir kısayol kalmaz. Inno yalnız * ve ?
; jokerlerini tanır: "?.*" ve "??.*" sürüm numarasıyla başlayan adları seçer, "ArthurMask Kullanım Notları"nı değil.
; Masaüstünde görev seçilmemiş olsa da silinir: ArthurLegal kurulumunun koyduğu sürümlü kopya da eskimiş olur.
Type: files; Name: "{userprograms}\ArthurMask.lnk"
Type: files; Name: "{userprograms}\ArthurMask ?.*.lnk"
Type: files; Name: "{userprograms}\ArthurMask ??.*.lnk"
Type: files; Name: "{userprograms}\ArthurMask Kullanım Notları.lnk"
Type: files; Name: "{userprograms}\ArthurMask Kullanım Notları ?.*.lnk"
Type: files; Name: "{userprograms}\ArthurMask Kullanım Notları ??.*.lnk"
Type: files; Name: "{userdesktop}\Arthur Mask.lnk"
Type: files; Name: "{userdesktop}\ArthurMask.lnk"
Type: files; Name: "{userdesktop}\ArthurMask ?.*.lnk"
Type: files; Name: "{userdesktop}\ArthurMask ??.*.lnk"

[Files]
Source: "{#Kaynak}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Her ad {#Surum} taşır (kural 10.11; tests/test_paketleme.py denetler). Kaldırıcı bu kısayolları kendisi siler.
Name: "{userprograms}\ArthurMask {#Surum}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-c ""import sys; from arthur_mask.baslat import main; sys.exit(main())"""; WorkingDir: "{app}"; IconFilename: "{app}\ArthurMask.ico"; Comment: "Belgeleri Claude'a göndermeden önce bu bilgisayarda maskeler"
Name: "{userdesktop}\ArthurMask {#Surum}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-c ""import sys; from arthur_mask.baslat import main; sys.exit(main())"""; WorkingDir: "{app}"; IconFilename: "{app}\ArthurMask.ico"; Tasks: masaustu
Name: "{userprograms}\ArthurMask Kullanım Notları {#Surum}"; Filename: "{app}\belgeler\BENIOKU.md"

[Run]
Filename: "{app}\runtime\python.exe"; Parameters: "-c ""import sys; from arthur_mask.claude_ayari import main; sys.exit(main(['kaydet']))"""; WorkingDir: "{app}"; StatusMsg: "Claude Desktop bağlantısı kaydediliyor..."; Flags: runhidden waituntilterminated
Filename: "{app}\runtime\pythonw.exe"; Parameters: "-c ""import sys; from arthur_mask.baslat import main; sys.exit(main())"""; WorkingDir: "{app}"; Description: "ArthurMask'i şimdi aç"; Flags: postinstall nowait skipifsilent unchecked

[UninstallRun]
Filename: "{app}\runtime\python.exe"; Parameters: "-c ""import sys; from arthur_mask.claude_ayari import main; sys.exit(main(['sil']))"""; WorkingDir: "{app}"; RunOnceId: "ClaudeKaydiSil"; Flags: runhidden waituntilterminated

[UninstallDelete]
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\app"

[Messages]
tr.FinishedLabel=ArthurMask kuruldu.%n%nÖnemli: Claude Desktop açıksa tamamen kapatıp (sistem tepsisindeki simgeden de) yeniden açın; ArthurMask bağlantısı ancak yeniden başlatınca görünür.%n%nBelgeleriniz ve kasalarınız Belgeler\ArthurMask klasöründe tutulur.

[Code]
// Kurulum ya da güncellemeden önce bu klasörden çalışan ArthurMask süreçleri (Claude Desktop'un
// başlattığı köprü dahil) kapatılır; aksi hâlde kilitli dosyalar değiştirilemez.
procedure SurecleriKapat();
var
  Sonuc: Integer;
  Komut: String;
begin
  Komut := '-NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like ''' +
    ExpandConstant('{app}') + '\runtime\*'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"';
  Exec('powershell.exe', Komut, '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
end;

// 1.1.3: belge klasörü yeni ada taşınır (süreçler PrepareToInstall'da kapatıldıktan sonra). Taşınamazsa
// ArthurMask eski klasörü kullanmaya devam eder (depo.varsayilan_kok).
procedure CurStepChanged(CurStep: TSetupStep);
var
  Eski, Yeni: String;
begin
  if CurStep = ssInstall then
  begin
    Eski := ExpandConstant('{%USERPROFILE}') + '\Documents\Arthur Mask';
    Yeni := ExpandConstant('{%USERPROFILE}') + '\Documents\ArthurMask';
    if DirExists(Eski) and not DirExists(Yeni) then
      if not RenameFile(Eski, Yeni) then
        Log('Belge klasoru tasinamadi; eski klasor kullanilmaya devam edecek.');
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  SurecleriKapat();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    SurecleriKapat();
end;
