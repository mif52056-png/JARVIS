from pathlib import Path
import json
import re

ROOT = Path.cwd()

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if old not in source:
        if new in source:
            return source
        raise SystemExit("Не найден участок для обновления: " + label)
    return source.replace(old, new, 1)

# --- Fix Windows command routing and folder / window handling in generated main.js.
main_path = ROOT / "main.js"
main = main_path.read_text(encoding="utf-8")

bad_folder_regex = r"const folderMatch = clean.match(/^(?:открой|открыть|покажи|open)\\s+(?:папку|каталог|folder)\\s+(.+)$/iu);"
good_folder_regex = r"const folderMatch = clean.match(/^(?:открой|открыть|покажи|open)\s+(?:папку|каталог|folder)\s+(.+)$/iu);"
main = replace_once(main, bad_folder_regex, good_folder_regex, "folder command regex")

main = replace_once(
    main,
    "  const openMatch = clean.match(/^(?:открой|открыть|открыл|открыла|открыли|запусти|запустить|запустил|запустила|запустили|включи|включить|включил|включила|open|launch|start)\\s+(.+)$/iu);",
    "  const folderCloseMatch = clean.match(/^(?:закрой|закрыть|close)\\s+(?:папку|каталог|folder)\\s+(.+)$/iu);\n"
    "  if (folderCloseMatch) {\n"
    "    const folderName = cleanWindowsTarget(folderCloseMatch[1]);\n"
    "    const folderResult = await runWindowsAppAction('close', 'folder:' + folderName);\n"
    "    return { handled: true, text: folderResult.ok ? 'Закрываю папку «' + folderName + '».' : (folderResult.message || 'Не удалось закрыть папку «' + folderName + '».') };\n"
    "  }\n"
    "  const openMatch = clean.match(/^(?:открой|открыть|открыл|открыла|открыли|запусти|запустить|запустил|запустила|запустили|включи|включить|включил|включила|open|launch|start)\\s+(.+)$/iu);",
    "close folder command",
)

# Window commands must accept natural plural forms such as "разверни окна".
main = replace_once(
    main,
    "if (/^(?:сверни|минимизируй)\\s+(?:окно\\s+)?(?:джарвис|приложение)?\\s*$/iu.test(clean))",
    "if (/^(?:сверни|минимизируй)(?:\\s+все)?\\s+(?:(?:окно|окна|окошко|окошки)(?:\\s+(?:джарвис|приложение))?)?\\s*$/iu.test(clean))",
    "plural minimize command",
)
main = replace_once(
    main,
    "if (/^(?:разверни|максимизируй|раскрой)\\s+(?:окно\\s+)?(?:джарвис|приложение)?\\s*$/iu.test(clean))",
    "if (/^(?:разверни|максимизируй|раскрой)(?:\\s+все)?\\s+(?:(?:окно|окна|окошко|окошки)(?:\\s+(?:джарвис|приложение))?)?\\s*$/iu.test(clean))",
    "plural maximize command",
)
main = replace_once(
    main,
    "if (/^(?:восстанови|верни)\\s+(?:обычный\\s+размер\\s+)?(?:окно\\s+)?(?:джарвис|приложение)?\\s*$/iu.test(clean))",
    "if (/^(?:восстанови|верни)(?:\\s+обычный\\s+размер)?\\s+(?:(?:окно|окна|окошко|окошки)(?:\\s+(?:джарвис|приложение))?)?\\s*$/iu.test(clean))",
    "plural restore command",
)

# The PowerShell handler must resolve the folder name and safely close only Explorer windows,
# never terminate explorer.exe (which owns the Windows desktop and taskbar).
main = replace_once(
    main,
    "if ($operation -eq 'open' -and $q.StartsWith('folder:')) {",
    "if ($q.StartsWith('folder:')) {",
    "folder action branch",
)
main = replace_once(
    main,
    "  $folderPath = $knownFolders[$folderName.ToLowerInvariant()]\n",
    "  $folderPath = $knownFolders[$folderName.ToLowerInvariant()]\n"
    "  if (-not $folderPath) {\n"
    "    $expandedPath = [Environment]::ExpandEnvironmentVariables($folderName)\n"
    "    if (Test-Path -LiteralPath $expandedPath -PathType Container) { $folderPath = (Resolve-Path -LiteralPath $expandedPath).Path }\n"
    "  }\n",
    "direct folder path support",
)
main = replace_once(
    main,
    "    $roots = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('MyDocuments'), (Join-Path $HOME 'Downloads'), [Environment]::GetFolderPath('MyPictures'), [Environment]::GetFolderPath('MyVideos'), (Join-Path $HOME 'OneDrive\\Desktop'))",
    "    $roots = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('MyDocuments'), (Join-Path $HOME 'Downloads'), [Environment]::GetFolderPath('MyPictures'), [Environment]::GetFolderPath('MyVideos'), (Join-Path $HOME 'OneDrive\\Desktop'), (Join-Path $HOME 'OneDrive'), $HOME)",
    "expanded folder search roots",
)
main = replace_once(
    main,
    "      $found = Get-ChildItem -LiteralPath $root -Directory -Recurse -Depth 3 -ErrorAction SilentlyContinue | Where-Object { (Normalize-AppName $_.Name) -eq (Normalize-AppName $folderName) } | Select-Object -First 1",
    "      $found = Get-ChildItem -LiteralPath $root -Directory -Recurse -Depth 4 -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\\\AppData\\\\|\\\\node_modules\\\\|\\\\WindowsApps\\\\|\\\\.git\\\\' -and (Normalize-AppName $_.Name) -eq (Normalize-AppName $folderName) } | Select-Object -First 1",
    "deeper folder search",
)
main = replace_once(
    main,
    "  if ($folderPath -and (Test-Path -LiteralPath $folderPath -PathType Container)) {\n"
    "    Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList @($folderPath)\n"
    "    @{ ok=$true; code='folder_opened'; message='Папка открыта.' } | ConvertTo-Json -Compress\n"
    "  } else {",
    "  if ($folderPath -and (Test-Path -LiteralPath $folderPath -PathType Container)) {\n"
    "    if ($operation -eq 'open') {\n"
    "      Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList @($folderPath)\n"
    "      @{ ok=$true; code='folder_opened'; message='Папка открыта.' } | ConvertTo-Json -Compress\n"
    "    } else {\n"
    "      $shellApp = New-Object -ComObject Shell.Application\n"
    "      $closed = 0\n"
    "      foreach ($window in @($shellApp.Windows())) {\n"
    "        try { if ([string]$window.Document.Folder.Self.Path -eq [string]$folderPath) { $window.Quit(); $closed++ } } catch { }\n"
    "      }\n"
    "      if ($closed -gt 0) { @{ ok=$true; code='folder_closed'; message='Окно папки закрыто.' } | ConvertTo-Json -Compress }\n"
    "      else { @{ ok=$false; code='folder_not_open'; message='Эта папка сейчас не открыта в Проводнике.' } | ConvertTo-Json -Compress }\n"
    "    }\n"
    "  } else {",
    "folder open or close operation",
)

# Safe "close Explorer" closes file-manager windows through Shell.Application only.
main = replace_once(
    main,
    "  if ($target -and $target.Key -eq 'explorer') {\n"
    "    $result = @{ ok=$false; code='unsupported_close'; message='Не могу безопасно закрыть это приложение по имени. Уточните его название.' }\n"
    "  } else {",
    "  if ($target -and $target.Key -eq 'explorer') {\n"
    "    try {\n"
    "      $shellApp = New-Object -ComObject Shell.Application\n"
    "      $closed = 0\n"
    "      foreach ($window in @($shellApp.Windows())) { try { $window.Quit(); $closed++ } catch { } }\n"
    "      if ($closed -gt 0) { $result = @{ ok=$true; code='explorer_windows_closed'; message='Окна Проводника закрыты; рабочий стол и панель задач оставлены работать.' } }\n"
    "      else { $result = @{ ok=$false; code='not_running'; message='Открытых окон Проводника нет.' } }\n"
    "    } catch { $result = @{ ok=$false; code='close_failed'; message='Не удалось закрыть окна Проводника: ' + $_.Exception.Message } }\n"
    "  } else {",
    "safe close explorer windows",
)

# Search installed desktop applications beyond the Start Menu shortcut list and known aliases.
main = replace_once(
    main,
    "  if ($started) {\n"
    "    $result = @{ ok=$true; code='started'; message='Приложение запущено.'; method=$method }",
    "  if (-not $started -and $n.Length -ge 3) {\n"
    "    $command = Get-Command ($n + '.exe') -ErrorAction SilentlyContinue\n"
    "    if ($command -and $command.Source) { Start-Process -FilePath $command.Source; $started=$true; $method='path-command' }\n"
    "  }\n"
    "  if (-not $started -and $n.Length -ge 3) {\n"
    "    $uninstallRoots = @('HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*','HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*','HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*')\n"
    "    $installed = foreach ($key in $uninstallRoots) { Get-ItemProperty -Path $key -ErrorAction SilentlyContinue }\n"
    "    $entry = $installed | Where-Object { $_.DisplayName -and (Normalize-AppName ([string]$_.DisplayName)).Length -ge 3 -and ((Normalize-AppName ([string]$_.DisplayName)) -eq $n -or (Normalize-AppName ([string]$_.DisplayName)).Contains($n) -or $n.Contains((Normalize-AppName ([string]$_.DisplayName)))) } | Sort-Object { (Normalize-AppName ([string]$_.DisplayName)).Length } -Descending | Select-Object -First 1\n"
    "    if ($entry) {\n"
    "      $exePath = ''\n"
    "      if ($entry.DisplayIcon) { $iconMatch = [regex]::Match([string]$entry.DisplayIcon, '^\\s*\"?(.+?\\.exe)\"?(?:,\\s*-?\\d+)?\\s*$', 'IgnoreCase'); if ($iconMatch.Success) { $exePath = $iconMatch.Groups[1].Value } }\n"
    "      if ($exePath -and (Test-Path -LiteralPath $exePath -PathType Leaf)) {\n"
    "        Start-Process -FilePath $exePath; $started=$true; $method='installed-program-registry'\n"
    "      } elseif ($entry.InstallLocation -and (Test-Path -LiteralPath $entry.InstallLocation -PathType Container)) {\n"
    "        $candidate = Get-ChildItem -LiteralPath $entry.InstallLocation -Filter '*.exe' -File -Recurse -Depth 2 -ErrorAction SilentlyContinue | Where-Object { (Normalize-AppName $_.BaseName).Contains($n) -or $n.Contains((Normalize-AppName $_.BaseName)) } | Select-Object -First 1\n"
    "        if ($candidate) { Start-Process -FilePath $candidate.FullName; $started=$true; $method='installed-program-location' }\n"
    "      }\n"
    "    }\n"
    "  }\n"
    "  if ($started) {\n"
    "    $result = @{ ok=$true; code='started'; message='Приложение запущено.'; method=$method }",
    "installed application registry lookup",
)


# --- Improve bilingual recognition selection using Vosk word confidence, not text length alone.
voice_agent_path = ROOT / "scripts" / "voice_agent.py"
voice_agent = voice_agent_path.read_text(encoding="utf-8")
voice_agent = replace_once(
    voice_agent,
    "        recognizer.SetWords(False)",
    "        recognizer.SetWords(True)",
    "Russian recognizer confidence output",
)
voice_agent = replace_once(
    voice_agent,
    "            english_recognizer.SetWords(False)",
    "            english_recognizer.SetWords(True)",
    "English recognizer confidence output",
)
old_candidates = """                candidates = []
                if recognizer.AcceptWaveform(audio):
                    candidates.append(json.loads(recognizer.Result()))
                if english_recognizer is not None and english_recognizer.AcceptWaveform(audio):
                    candidates.append(json.loads(english_recognizer.Result()))
                if candidates:
                    def script_score(item):
                        value = str(item.get("text", "")).strip()
                        latin = len(re.findall(r"[a-z]", value, flags=re.I))
                        cyrillic = len(re.findall(r"[а-яё]", value, flags=re.I))
                        return (max(latin, cyrillic), len(value))
                    best = max(candidates, key=script_score)
                    recognized = str(best.get("text", "")).strip()
                    if recognized:
                        emit({"type": "recognized", "text": recognized})
"""
new_candidates = """                candidates = []
                if recognizer.AcceptWaveform(audio):
                    candidates.append(("ru", json.loads(recognizer.Result())))
                if english_recognizer is not None and english_recognizer.AcceptWaveform(audio):
                    candidates.append(("en", json.loads(english_recognizer.Result())))
                if candidates:
                    def script_score(candidate):
                        language, item = candidate
                        value = str(item.get("text", "")).strip()
                        latin = len(re.findall(r"[a-z]", value, flags=re.I))
                        cyrillic = len(re.findall(r"[а-яё]", value, flags=re.I))
                        letters = max(1, latin + cyrillic)
                        expected_ratio = (cyrillic if language == "ru" else latin) / letters
                        word_results = item.get("result") or []
                        confidences = [
                            float(word.get("conf", 0.0))
                            for word in word_results
                            if isinstance(word, dict) and isinstance(word.get("conf"), (int, float))
                        ]
                        average_confidence = sum(confidences) / len(confidences) if confidences else 0.45
                        combined = (average_confidence * 0.72) + (expected_ratio * 0.28)
                        return (combined, min(len(value), 200))
                    best_language, best = max(candidates, key=script_score)
                    recognized = str(best.get("text", "")).strip()
                    if recognized:
                        emit({"type": "recognized", "text": recognized, "language": best_language})
"""
voice_agent = replace_once(voice_agent, old_candidates, new_candidates, "bilingual recognition confidence routing")
voice_agent_path.write_text(voice_agent, encoding="utf-8")

# Resolve standard folders even when the user does not explicitly say "папка".
common_folders = r"""  const commonFolderMatch = clean.match(/^(?:открой|открыть|покажи|open)\s+(?:папку\s+)?(рабочий\s+стол|загрузки|документы|фото\s+и\s+видео|фото|картинки|изображения|видео|музыка|downloads|documents|desktop|pictures|videos|music)$/iu);
  if (commonFolderMatch) {
    const folderName = cleanWindowsTarget(commonFolderMatch[1]);
    const folderResult = await runWindowsAppAction('open', 'folder:' + folderName);
    if (folderResult.ok) { recordActivity('Открыта папка: ' + folderName, 'success'); return { handled: true, text: 'Открываю папку «' + folderName + '».' }; }
    return { handled: true, text: 'Не удалось найти или открыть папку «' + folderName + '». ' + (folderResult.message || '') };
  }
"""
open_match = "  const openMatch = clean.match(/^(?:открой|открыть|открыл|открыла|открыли|запусти|запустить|запустил|запустила|запустили|включи|включить|включил|включила|open|launch|start)\\s+(.+)$/iu);"
main = replace_once(main, open_match, common_folders + open_match, "standard folder shortcuts")

# English aliases for standard Windows folders.
main = replace_once(
    main,
    "    'музыка' = [Environment]::GetFolderPath('MyMusic')\n",
    "    'музыка' = [Environment]::GetFolderPath('MyMusic')\n"
    "    'desktop' = [Environment]::GetFolderPath('Desktop')\n"
    "    'downloads' = (Join-Path $HOME 'Downloads')\n"
    "    'documents' = [Environment]::GetFolderPath('MyDocuments')\n"
    "    'pictures' = [Environment]::GetFolderPath('MyPictures')\n"
    "    'videos' = [Environment]::GetFolderPath('MyVideos')\n"
    "    'music' = [Environment]::GetFolderPath('MyMusic')\n",
    "English folder aliases",
)

# --- Add Azure MAI Voice 2.1 Flash with encrypted local key storage and Piper fallback.
speech_code = r'''
function getMicrosoftSpeechKey() {
  try {
    if (!store || !store.encryptedSpeechKey) return '';
    const safeStorage = require('electron').safeStorage;
    if (!safeStorage || !safeStorage.isEncryptionAvailable()) return '';
    return safeStorage.decryptString(Buffer.from(store.encryptedSpeechKey, 'base64'));
  } catch (error) {
    console.warn('[JARVIS Microsoft voice] Не удалось расшифровать ключ:', error.message);
    return '';
  }
}

function escapeSpeechXml(value) {
  return String(value || '').replace(/[<>&"']/g, (char) => ({
    '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;'
  })[char]);
}

const microsoftSpeechQueue = [];
let microsoftSpeechBusy = false;

function queueMicrosoftSpeech(rawText) {
  const text = String(rawText == null ? '' : rawText).trim().slice(0, 1800);
  if (!text) return false;
  microsoftSpeechQueue.push(text);
  void processMicrosoftSpeechQueue();
  return true;
}

async function processMicrosoftSpeechQueue() {
  if (microsoftSpeechBusy || microsoftSpeechQueue.length === 0) return;
  microsoftSpeechBusy = true;
  const text = microsoftSpeechQueue.shift();
  try {
    const key = getMicrosoftSpeechKey();
    if (!key) throw new Error('Не настроен ключ Azure Speech.');
    const settings = store && store.settings ? store.settings : {};
    const region = String(settings.speechRegion || 'westeurope').trim().toLowerCase();
    if (!/^[a-z0-9-]{3,32}$/.test(region)) throw new Error('Неверно указан регион Azure Speech.');
    const hasRussian = /[А-Яа-яЁё]/.test(text);
    const locale = hasRussian ? 'ru-RU' : 'en-GB';
    const voice = hasRussian
      ? 'ru-RU-Lev:MAI-Voice-2.1-Flash'
      : 'en-GB-Harry:MAI-Voice-2.1-Flash';
    const style = hasRussian
      ? (/[?？]\s*$/.test(text) ? 'curious' : /[!！]\s*$/.test(text) ? 'excited' : 'serious')
      : 'agent';
    const ssml = '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xmlns:mstts="http://www.w3.org/2001/mstts" xml:lang="' + locale + '">' +
      '<voice name="' + voice + '"><mstts:express-as style="' + style + '">' +
      escapeSpeechXml(text) +
      '</mstts:express-as></voice></speak>';
    const response = await fetch('https://' + region + '.tts.speech.microsoft.com/cognitiveservices/v1', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/ssml+xml',
        'X-Microsoft-OutputFormat': 'audio-24khz-160kbitrate-mono-mp3',
        'Ocp-Apim-Subscription-Key': key,
        'User-Agent': 'JARVIS-Desktop'
      },
      body: ssml,
      signal: AbortSignal.timeout(25000)
    });
    if (!response.ok) {
      const detail = (await response.text().catch(() => '')).slice(0, 350);
      throw new Error('Azure Speech вернул HTTP ' + response.status + (detail ? ': ' + detail : ''));
    }
    const audio = Buffer.from(await response.arrayBuffer());
    if (!audio.length) throw new Error('Azure Speech вернул пустое аудио.');
    emitVoiceEvent({ type: 'audio', mime: 'audio/mpeg', data: audio.toString('base64') });
  } catch (error) {
    console.warn('[JARVIS Microsoft voice]', error.message);
    try {
      // Keep JARVIS speaking when the network, Azure resource, or key is unavailable.
      speakWithVoiceAgent(text);
      emitVoiceEvent({
        type: 'status',
        state: 'speaking',
        message: 'Облачный голос недоступен. Переключился на автономный голос.'
      });
    } catch (fallbackError) {
      emitVoiceEvent({
        type: 'tts_error',
        message: 'Не удалось запустить ни Microsoft MAI Voice, ни автономный голос: ' + fallbackError.message
      });
    }
  } finally {
    microsoftSpeechBusy = false;
    if (microsoftSpeechQueue.length) setImmediate(processMicrosoftSpeechQueue);
  }
}

function speakWithPreferredVoice(rawText) {
  const text = String(rawText == null ? '' : rawText).trim().slice(0, 1800);
  if (!text) return false;
  if (store?.settings?.cloudSpeechEnabled === true && getMicrosoftSpeechKey()) {
    return queueMicrosoftSpeech(text);
  }
  return speakWithVoiceAgent(text);
}
'''

main = replace_once(
    main,
    "ipcMain.handle('voice:speak', (event, rawText) => {",
    speech_code + "\nipcMain.handle('voice:cloud-settings:get', (event) => {\n"
    "  assertTrusted(event);\n"
    "  return { enabled: store?.settings?.cloudSpeechEnabled === true, region: store?.settings?.speechRegion || 'westeurope', configured: Boolean(store?.encryptedSpeechKey) };\n"
    "});\n"
    "ipcMain.handle('voice:cloud-settings:save', (event, incoming = {}) => {\n"
    "  assertTrusted(event);\n"
    "  if (!store || !store.settings) throw new Error('Настройки JARVIS ещё не загружены.');\n"
    "  const key = String(incoming.speechKey || '').trim();\n"
    "  if (key) {\n"
    "    const safeStorage = require('electron').safeStorage;\n"
    "    if (!safeStorage || !safeStorage.isEncryptionAvailable()) throw new Error('Windows не предоставила защищённое хранилище для ключа Azure Speech.');\n"
    "    store.encryptedSpeechKey = safeStorage.encryptString(key).toString('base64');\n"
    "  }\n"
    "  if (incoming.clearSpeechKey === true) store.encryptedSpeechKey = '';\n"
    "  const region = String(incoming.speechRegion || 'westeurope').trim().toLowerCase();\n"
    "  if (!/^[a-z0-9-]{3,32}$/.test(region)) throw new Error('Проверьте регион Azure Speech.');\n"
    "  store.settings.cloudSpeechEnabled = Boolean(incoming.enabled);\n"
    "  store.settings.speechRegion = region;\n"
    "  saveStore();\n"
    "  return { enabled: store.settings.cloudSpeechEnabled, region, configured: Boolean(store.encryptedSpeechKey) };\n"
    "});\n"
    "ipcMain.handle('voice:speak', (event, rawText) => {",
    "Microsoft MAI voice queue and settings IPC",
)
main = replace_once(
    main,
    "  return speakWithVoiceAgent(rawText);\n});",
    "  return speakWithPreferredVoice(rawText);\n});",
    "preferred cloud / offline voice handler",
)
main_path.write_text(main, encoding="utf-8")

# --- Update preload bridge.
preload_path = ROOT / "preload.js"
preload = preload_path.read_text(encoding="utf-8")
preload = replace_once(
    preload,
    "  speakText: (text) => ipcRenderer.invoke('voice:speak', text),\n",
    "  speakText: (text) => ipcRenderer.invoke('voice:speak', text),\n"
    "  getCloudSpeechSettings: () => ipcRenderer.invoke('voice:cloud-settings:get'),\n"
    "  saveCloudSpeechSettings: (settings) => ipcRenderer.invoke('voice:cloud-settings:save', settings),\n",
    "preload cloud voice methods",
)
preload_path.write_text(preload, encoding="utf-8")

# --- Renderer: expose safe local configuration, queue received audio instead of cutting it off,
# and keep ordinary offline speech as the fallback.
renderer_path = ROOT / "src" / "renderer.js"
renderer = renderer_path.read_text(encoding="utf-8")
renderer = replace_once(
    renderer,
    "voiceAudio: null, pendingSpeechText: '', voiceOff: null",
    "voiceAudio: null, voiceAudioQueue: [], cloudVoice: null, pendingSpeechText: '', voiceOff: null",
    "renderer voice state",
)

start = renderer.find("  function finishSpeechPlayback() {")
end = renderer.find("  function sendVoiceCommand(command) {", start)
if start < 0 or end < 0:
    raise SystemExit("Не найден блок воспроизведения голоса в renderer.js.")
audio_block = r'''  function finishSpeechPlayback() {
    state.voiceAudio = null;
    if (state.voiceAudioQueue.length) {
      playNextVoiceAudio();
      return;
    }
    if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
    state.pendingSpeechText = '';
    const settings = state.data && state.data.settings ? state.data.settings : {};
    const microphoneActive = settings.alwaysListening !== false && settings.voiceConsent === true;
    setVoiceStatus(microphoneActive ? 'listening' : 'speaking-ready', voiceStatusLabel(microphoneActive ? 'listening' : 'speaking-ready'));
  }
  function playNextVoiceAudio() {
    const event = state.voiceAudioQueue.shift();
    if (!event || !event.data) {
      finishSpeechPlayback();
      return;
    }
    const audio = new Audio('data:' + (event.mime || 'audio/mpeg') + ';base64,' + event.data);
    state.voiceAudio = audio;
    audio.onended = finishSpeechPlayback;
    audio.onerror = () => {
      state.voiceAudio = null;
      state.voiceAudioQueue = [];
      state.pendingSpeechText = '';
      if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
      setVoiceStatus('error', 'ОШИБКА ВОСПРОИЗВЕДЕНИЯ ГОЛОСА');
      toast('Не удалось воспроизвести аудио JARVIS.', true);
    };
    audio.play().catch(error => {
      state.voiceAudio = null;
      state.voiceAudioQueue = [];
      state.pendingSpeechText = '';
      if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
      setVoiceStatus('error', 'ОШИБКА ВОСПРОИЗВЕДЕНИЯ ГОЛОСА');
      toast('Ошибка воспроизведения голоса: ' + (error.message || 'аудио недоступно'), true);
    });
  }
  function playNeuralAudio(event) {
    if (!event || !event.data) return;
    state.voiceAudioQueue.push(event);
    if (!state.voiceAudio) playNextVoiceAudio();
  }
'''
renderer = renderer[:start] + audio_block + renderer[end:]

renderer = replace_once(
    renderer,
    "    state.pendingSpeechText = value;\n    setVoiceStatus('speaking', voiceStatusLabel('speaking'));",
    "    state.pendingSpeechText = value;\n    state.voiceAudioQueue = [];\n    if (state.voiceAudio) { try { state.voiceAudio.pause(); } catch (_) {} state.voiceAudio = null; }\n    setVoiceStatus('speaking', voiceStatusLabel('speaking'));",
    "cancel queued speech on replacement response",
)

# Make the voice setting describe the cloud-first / offline fallback behavior.
renderer = replace_once(
    renderer,
    "> Отвечать автономным русским мужским голосом Piper</label>",
    "> Озвучивать ответы (Microsoft MAI Voice при наличии ключа, иначе офлайн Piper)</label>",
    "voice output setting label",
)
renderer = replace_once(
    renderer,
    "    const micOptions = '<option value=\"\">Системный микрофон по умолчанию</option>' +",
    "    const cv = state.cloudVoice || {};\n"
    "    const micOptions = '<option value=\"\">Системный микрофон по умолчанию</option>' +",
    "cloud voice settings model",
)

renderer = replace_once(
    renderer,
    "</p><label class=\"checkbox-field\"><input type=\"checkbox\" name=\"soundEffects\" ",
    "</p><div class=\"field\" style=\"margin-top:16px\"><label class=\"checkbox-field\"><input type=\"checkbox\" name=\"cloudSpeechEnabled\" ' + (cv.enabled ? 'checked' : '') + '> Использовать естественный голос Microsoft MAI Voice 2.1 Flash</label><div class=\"field-row\"><div class=\"field\"><label>Ключ Azure Speech</label><input name=\"speechKey\" type=\"password\" autocomplete=\"off\" placeholder=\"' + (cv.configured ? 'Ключ уже сохранён — оставьте пустым' : 'Вставьте ключ Azure Speech') + '\"></div><div class=\"field\"><label>Регион Azure Speech</label><select name=\"speechRegion\"><option value=\"westeurope\" ' + ((cv.region || 'westeurope') === 'westeurope' ? 'selected' : '') + '>West Europe</option><option value=\"francecentral\" ' + (cv.region === 'francecentral' ? 'selected' : '') + '>France Central</option><option value=\"northeurope\" ' + (cv.region === 'northeurope' ? 'selected' : '') + '>North Europe</option><option value=\"eastus\" ' + (cv.region === 'eastus' ? 'selected' : '') + '>East US</option></select></div></div><p class=\"voice-privacy-note\">В Microsoft отправляется только текст ответа для озвучивания, не запись микрофона и не история чата. Ключ хранится в защищённом хранилище Windows. Без ключа или при сбое сети JARVIS использует офлайн Piper.</p></div><label class=\"checkbox-field\"><input type=\"checkbox\" name=\"soundEffects\" ",
    "cloud voice settings controls",
)

renderer = replace_once(
    renderer,
    "    state.data = await api.bootstrap();\n    updateCommon();",
    "    state.data = await api.bootstrap();\n    state.cloudVoice = api.getCloudSpeechSettings ? await api.getCloudSpeechSettings().catch(() => null) : null;\n    updateCommon();",
    "load cloud speech settings",
)

renderer = replace_once(
    renderer,
    "        state.data.settings = await api.saveSettings(settings);\n        render();",
    "        state.data.settings = await api.saveSettings(settings);\n"
    "        if (api.saveCloudSpeechSettings) {\n"
    "          state.cloudVoice = await api.saveCloudSpeechSettings({\n"
    "            enabled: fd.get('cloudSpeechEnabled') === 'on',\n"
    "            speechKey: String(fd.get('speechKey') || ''),\n"
    "            speechRegion: String(fd.get('speechRegion') || 'westeurope')\n"
    "          });\n"
    "        }\n"
    "        render();",
    "save cloud speech settings",
)
renderer_path.write_text(renderer, encoding="utf-8")

# --- Update visible documentation and release version.
package_path = ROOT / "package.json"
package = json.loads(package_path.read_text(encoding="utf-8"))
package["version"] = "1.6.2"
package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

readme_path = ROOT / "README.md"
if readme_path.exists():
    readme = readme_path.read_text(encoding="utf-8")
    readme = readme.replace("# JARVIS Desktop 1.5.3", "# JARVIS Desktop 1.6.2")
    readme = readme.replace(
        "- Офлайн-синтез русского мужского голоса через Piper TTS, модель ru_RU-ruslan-medium.",
        "- Облачная выразительная озвучка через Microsoft MAI Voice 2.1 Flash (русский мужской Lev и британский английский Harry) при наличии собственного Azure Speech key; при отсутствии ключа или сбое сервиса автоматически используется офлайн Piper ru_RU-ruslan-medium."
    )
    readme = readme.replace(
        "- Микрофон, распознанный текст и ответы не отправляются в облачный TTS-сервис.",
        "- Запись микрофона и распознанная речь не отправляются в облачный TTS. При включённом Microsoft MAI Voice в облако передаётся только текст ответа, который JARVIS должен озвучить. Ключ хранится локально через защищённое хранилище Windows."
    )
    readme = readme.replace(
        "- Офлайн-распознавание русской речи через Vosk.",
        "- Офлайн-распознавание русской и английской речи через Vosk с выбором результата по уверенности распознавания и языку."
    )
    readme = readme.replace("JARVIS-Setup-1.5.3-x64.exe", "JARVIS-Setup-1.6.2-x64.exe")
    readme += "\n\n## Microsoft MAI Voice\n\nВ настройках включите Microsoft MAI Voice 2.1 Flash, укажите ключ Azure Speech и регион (по умолчанию West Europe). Для этого нужен собственный ресурс Azure Speech. Русская речь использует мужской голос Lev, английская — британский Harry. Ключ шифруется через защищённое хранилище Windows. При отсутствии ключа или недоступности Azure JARVIS автоматически возвращается к локальному Piper. В облако передаётся только текст ответа для озвучивания, не аудио микрофона.\n"
    readme_path.write_text(readme, encoding="utf-8")

# THIRD_PARTY_NOTICES is informational; update its release heading if present.
notices_path = ROOT / "THIRD_PARTY_NOTICES.md"
if notices_path.exists():
    notices = notices_path.read_text(encoding="utf-8")
    notices = notices.replace("JARVIS Desktop 1.5.3", "JARVIS Desktop 1.6.2")
    notices_path.write_text(notices, encoding="utf-8")

# Build-time assertions: fail instead of shipping a partial patch.
assert r"folder)\\s+" not in main
assert "folderCloseMatch" in main and "Shell.Application" in main
assert "[^\\p{L}\\p{N}]" in main
assert "[^a-z0-9а-яё]" not in main
assert "закрыл|закрыла|закрыли" in main
assert "открыл|открыла|открыли" in main
assert "ru-RU-Lev:MAI-Voice-2.1-Flash" in main
assert "getMicrosoftSpeechKey" in main and "voice:cloud-settings:save" in main
assert "'-Command', '-'" in main
assert "encoded = Buffer.from(WINDOWS_APP_ACTION_SCRIPT" not in main
assert "child.stdin.end(WINDOWS_APP_ACTION_SCRIPT, 'utf8')" in main
assert "default-browser" in main
assert "getCloudSpeechSettings" in preload and "saveCloudSpeechSettings" in preload
assert "voiceAudioQueue" in renderer and "cloudSpeechEnabled" in renderer
assert "avg_conf" not in renderer
assert package["version"] == "1.6.2"
print("Applied JARVIS 1.6.2: robust app/folder commands, language-confidence speech routing, Microsoft MAI Voice with encrypted key storage and Piper fallback.")
