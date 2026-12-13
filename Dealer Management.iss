#define MyAppName "Dealer Management"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "AAFIA ENTERPRISE"
#define MyAppExeName "Dealer Management.exe"

[Setup]
AppId={{93E0D614-4E85-4B8C-ACF0-456B579D141D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
; Default installation directory - user can choose any drive or folder (C:, D:, E:, etc.)
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
; Explicitly allow user to choose any installation drive or folder
DisableDirPage=no
AlwaysShowDirOnReadyPage=yes
DirExistsWarning=no
AllowNoIcons=yes
; Support installation on any writable drive/folder without forcing admin elevation
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline dialog
OutputDir=release
OutputBaseFilename=Dealer Management Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=app.ico
AppMutex=Local\DealerManagementLauncher

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Files]
; Install application runtime into the user's selected location {app}
; Developer databases and local data are strictly excluded: each installation initializes its own database
Source: "dist\Dealer Management\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*.sqlite3,*.db,data\*,data,storage_config.json"

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
var
  DataDirPage: TInputDirWizardPage;

function EscapeJson(const S: String): String;
var
  I: Integer;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    if S[I] = '\' then
      Result := Result + '\\'
    else if S[I] = '"' then
      Result := Result + '\"'
    else
      Result := Result + S[I];
  end;
end;

function ReadExistingDataLocation(const InstallDir: String): String;
var
  ConfigFile: String;
  Lines: TArrayOfString;
  I, PosKey: Integer;
  Line, Val: String;
begin
  Result := '';
  ConfigFile := AddBackslash(InstallDir) + 'storage_config.json';
  if FileExists(ConfigFile) then
  begin
    if LoadStringsFromFile(ConfigFile, Lines) then
    begin
      for I := 0 to GetArrayLength(Lines) - 1 do
      begin
        Line := Trim(Lines[I]);
        PosKey := Pos('"data_location":', Line);
        if PosKey > 0 then
        begin
          Val := Copy(Line, PosKey + 16, Length(Line));
          Val := Trim(Val);
          if (Length(Val) > 0) and (Val[1] = '"') then
            Delete(Val, 1, 1);
          if (Length(Val) > 0) and (Val[Length(Val)] = ',') then
            Delete(Val, Length(Val), 1);
          Val := Trim(Val);
          if (Length(Val) > 0) and (Val[Length(Val)] = '"') then
            Delete(Val, Length(Val), 1);
          StringChange(Val, '\\', '\');
          Result := Val;
          Exit;
        end;
      end;
    end;
  end;
end;

procedure InitializeWizard;
begin
  DataDirPage := CreateInputDirPage(
    wpSelectDir,
    'Select Data Storage Location',
    'Where should your business database, media, and logs be stored?',
    'Select any drive or folder (e.g. D:\DealerManagement_Data, E:\BusinessData, etc.) where all application databases, media files, and logs will be saved.' + #13#10 + #13#10 +
    'This storage location is completely independent of the application installation folder. Your database will NEVER be deleted or overwritten when updating or uninstalling the application.',
    False,
    'New Folder'
  );
  DataDirPage.Add('Data Storage Location:');
end;

procedure CurPageChanged(CurPageID: Integer);
var
  PrevDataDir: String;
begin
  if CurPageID = DataDirPage.ID then
  begin
    PrevDataDir := ReadExistingDataLocation(WizardDirValue);
    if PrevDataDir <> '' then
      DataDirPage.Values[0] := PrevDataDir
    else if DataDirPage.Values[0] = '' then
      DataDirPage.Values[0] := AddBackslash(WizardDirValue) + 'data';
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
var
  S: String;
begin
  S := '';
  S := S + 'Application Installation Location:' + NewLine + Space + WizardDirValue + NewLine + NewLine;
  S := S + 'Data Storage Location (Database, Media, Logs):' + NewLine + Space + DataDirPage.Values[0] + NewLine + NewLine;
  if MemoTasksInfo <> '' then
    S := S + MemoTasksInfo + NewLine + NewLine;
  Result := S;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DataDir, AppDir, ConfigContent: String;
begin
  if CurStep = ssPostInstall then
  begin
    AppDir := ExpandConstant('{app}');
    DataDir := Trim(DataDirPage.Values[0]);
    if DataDir = '' then
      DataDir := AddBackslash(AppDir) + 'data';

    // 1. Create organized folder structure in the chosen Data Directory
    ForceDirectories(DataDir);
    ForceDirectories(AddBackslash(DataDir) + 'media');
    ForceDirectories(AddBackslash(DataDir) + 'logs');
    ForceDirectories(AddBackslash(DataDir) + 'settings');
    ForceDirectories(AddBackslash(DataDir) + 'backups');
    ForceDirectories(AddBackslash(DataDir) + 'cache');

    // 2. Build persistent storage_config.json
    ConfigContent :=
      '{' + #13#10 +
      '  "app_name": "Dealer Management",' + #13#10 +
      '  "install_location": "' + EscapeJson(AppDir) + '",' + #13#10 +
      '  "data_location": "' + EscapeJson(DataDir) + '",' + #13#10 +
      '  "configured_at": "' + GetDateTimeString('yyyy/mm/dd hh:nn:ss', '-', ':') + '"' + #13#10 +
      '}';

    // 3. Save configuration in both installation root and data settings folder
    SaveStringToFile(AddBackslash(AppDir) + 'storage_config.json', ConfigContent, False);
    SaveStringToFile(AddBackslash(DataDir) + 'settings\storage_config.json', ConfigContent, False);
  end;
end;
