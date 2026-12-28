from pathlib import Path
import json
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except (AttributeError, OSError):
    pass

ROOT = Path.cwd()
main_path = ROOT / "main.js"
package_path = ROOT / "package.json"
main = main_path.read_text(encoding="utf-8")


old = """    const builtIn = await handleBuiltInCommand(text);
    const answer = builtIn.handled ? builtIn.text : await askModel();"""
new = """    const builtIn = await handleBuiltInCommand(text);
    let answer;
    if (builtIn.handled) {
      answer = builtIn.text;
    } else if (isExplicitWebSearch(text)) {
      const searchText = stripWakeWord(text).replace(/^(?:найди(?:\s+мне)?\s+в\s+интернете|поищи(?:\s+мне)?\s+в\s+интернете|загугли|выполни\s+поиск|ищи\s+в\s+интернете|search\s+(?:the\s+)?web|google\s+search)\s*/iu, '').trim();
      await openUrl('https://www.google.com/search?q=' + encodeURIComponent(searchText));
      recordActivity('Интернет-поиск: ' + searchText, 'success');
      answer = 'Открыл результаты поиска в браузере: ' + searchText + '.';
    } else if (!getApiKey()) {
      answer = localConversationReply(text);
    } else {
      answer = await askModel();
    }"""
if old not in main:
    raise SystemExit("Не найден точный участок askModel в main.js; сборка остановлена.")
main = main.replace(old, new, 1)

local_conversation_code = r'''
function stripWakeWord(value) {
  return String(value || '').trim().replace(/^(?:(?:эй\s+)?(?:aurel|аурел|аурэль)[,\s:;.!?—-]*)/iu, '').trim();
}
function isExplicitWebSearch(value) {
  const q = stripWakeWord(value);
  return /^(?:найди(?:\s+мне)?\s+в\s+интернете|поищи(?:\s+мне)?\s+в\s+интернете|загугли|выполни\s+поиск|ищи\s+в\s+интернете|search\s+(?:the\s+)?web|google\s+search)(?:\s|$)/iu.test(q);
}
function readAurelMemory() {
  try {
    const fs = require('node:fs');
    const path = require('node:path');
    const file = path.join(app.getPath('userData'), 'aurel-memory.json');
    if (!fs.existsSync(file)) return { displayName: '', facts: [] };
    const value = JSON.parse(fs.readFileSync(file, 'utf8'));
    return { displayName: String(value.displayName || ''), facts: Array.isArray(value.facts) ? value.facts.slice(-100) : [] };
  } catch (_) { return { displayName: '', facts: [] }; }
}
function writeAurelMemory(memory) {
  try {
    const fs = require('node:fs');
    const path = require('node:path');
    const dir = app.getPath('userData');
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'aurel-memory.json'), JSON.stringify(memory, null, 2), 'utf8');
    return true;
  } catch (error) {
    console.error('[AUREL memory]', error);
    return false;
  }
}
function localConversationReply(rawText) {
  const q = stripWakeWord(rawText).toLowerCase().replace(/[!?.,]/g, '').trim();
  const memory = readAurelMemory();
  const name = memory.displayName;
  if (/^(?:как\s+дела|как\s+ты|как\s+поживаешь|how\s+are\s+you)$/iu.test(q)) {
    return (name ? name + ', ' : '') + 'всё работает штатно. Я на связи и готов помочь.';
  }
  if (/^(?:как\s+меня\s+зовут|моё\s+имя|мое\s+имя|what\s+is\s+my\s+name)$/iu.test(q)) {
    return name ? 'Ты просил называть тебя ' + name + '.' : 'Ты ещё не говорил, как к тебе обращаться.';
  }
  if (/^(?:что\s+ты\s+обо\s+мне\s+помнишь|что\s+ты\s+помнишь)$/iu.test(q)) {
    return memory.facts.length ? 'Я помню: ' + memory.facts.join('; ') + '.' : 'Пока у меня нет сохранённых заметок о тебе.';
  }
  return 'Я услышал: «' + stripWakeWord(rawText) + '». Для свободного диалога подключи ИИ в настройках. Поиск в интернете запускается только по прямой просьбе найти информацию.';
}
async function handleAurelMemoryCommand(rawText) {
  const q = stripWakeWord(rawText);
  const nameMatch = q.match(/^(?:называй\s+меня|зови\s+меня|обращайся\s+ко\s+мне\s+как|запомни\s+что\s+меня\s+зовут)\s+(.+)$/iu);
  if (nameMatch) {
    const name = nameMatch[1].trim().replace(/[.!?,;:]+$/g, '').slice(0, 60);
    if (!name) return { handled: true, text: 'Скажи, как именно тебя называть.' };
    const memory = readAurelMemory();
    memory.displayName = name;
    if (!writeAurelMemory(memory)) return { handled: true, text: 'Не получилось сохранить имя. Проверь доступ к папке данных приложения.' };
    return { handled: true, text: 'Хорошо. Буду называть тебя «' + name + '». Я сохранил это и после перезапуска.' };
  }
  const factMatch = q.match(/^(?:запомни|сохрани)\s+(?:что\s+)?(.+)$/iu);
  if (factMatch) {
    const fact = factMatch[1].trim().replace(/[.!?]+$/g, '').slice(0, 500);
    if (!fact) return { handled: true, text: 'Скажи, что именно нужно запомнить.' };
    const memory = readAurelMemory();
    if (!memory.facts.includes(fact)) memory.facts.push(fact);
    memory.facts = memory.facts.slice(-100);
    if (!writeAurelMemory(memory)) return { handled: true, text: 'Не получилось сохранить заметку в памяти.' };
    return { handled: true, text: 'Запомнил: ' + fact + '. Сохранено локально на этом компьютере.' };
  }
  return { handled: false };
}
'''
windows_command_code = r'''
const WINDOWS_APP_ACTION_SCRIPT = String.raw`
$ErrorActionPreference = 'Stop'
$q = [Environment]::GetEnvironmentVariable('JARVIS_APP_QUERY')
$operation = [Environment]::GetEnvironmentVariable('JARVIS_APP_ACTION')

function Normalize-AppName([string]$value) {
  if ([string]::IsNullOrWhiteSpace($value)) { return '' }
  $normalized = $value.Normalize([Text.NormalizationForm]::FormKD).ToLowerInvariant()
  $normalized = [regex]::Replace($normalized, '\p{Mn}', '')
  return [regex]::Replace($normalized, '[^\p{L}\p{N}]', '')
}

if ($q.StartsWith('folder:')) {
  $folderName = $q.Substring(7).Trim()
  $folderKey = Normalize-AppName $folderName
  $knownFolders = @{
    'рабочийстол' = [Environment]::GetFolderPath('Desktop')
    'desktop' = [Environment]::GetFolderPath('Desktop')
    'документы' = [Environment]::GetFolderPath('MyDocuments')
    'documents' = [Environment]::GetFolderPath('MyDocuments')
    'загрузки' = (Join-Path $HOME 'Downloads')
    'downloads' = (Join-Path $HOME 'Downloads')
    'фото' = [Environment]::GetFolderPath('MyPictures')
    'картинки' = [Environment]::GetFolderPath('MyPictures')
    'изображения' = [Environment]::GetFolderPath('MyPictures')
    'pictures' = [Environment]::GetFolderPath('MyPictures')
    'видео' = [Environment]::GetFolderPath('MyVideos')
    'videos' = [Environment]::GetFolderPath('MyVideos')
    'музыка' = [Environment]::GetFolderPath('MyMusic')
    'music' = [Environment]::GetFolderPath('MyMusic')
    'home' = $HOME
    'домашняяпапка' = $HOME
  }
  $folderPath = $knownFolders[$folderKey]
  if (-not $folderPath) {
    $candidatePath = [Environment]::ExpandEnvironmentVariables($folderName)
    if (Test-Path -LiteralPath $candidatePath -PathType Container) {
      $folderPath = (Resolve-Path -LiteralPath $candidatePath).Path
    }
  }
  if (-not $folderPath) {
    $roots = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('MyDocuments'), (Join-Path $HOME 'Downloads'), [Environment]::GetFolderPath('MyPictures'), [Environment]::GetFolderPath('MyVideos'), (Join-Path $HOME 'OneDrive'), $HOME) |
      Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique
    foreach ($root in $roots) {
      $found = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
        Where-Object { (Normalize-AppName $_.Name) -eq $folderKey } | Select-Object -First 1
      if (-not $found) {
        $parents = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
          Where-Object { $_.FullName -notmatch '\\AppData\\|\\node_modules\\|\\WindowsApps\\|\\.git\\' }
        foreach ($parent in $parents) {
          $found = Get-ChildItem -LiteralPath $parent.FullName -Directory -ErrorAction SilentlyContinue |
            Where-Object { (Normalize-AppName $_.Name) -eq $folderKey } | Select-Object -First 1
          if ($found) { break }
        }
      }
      if ($found) { $folderPath = $found.FullName; break }
    }
  }
  if ($folderPath -and (Test-Path -LiteralPath $folderPath -PathType Container)) {
    if ($operation -eq 'open') {
      Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList ('"' + $folderPath + '"')
      $result = @{ ok=$true; code='folder_opened'; message='Папка открыта.' }
    } else {
      try {
        $shellApp = New-Object -ComObject Shell.Application
        $closed = 0
        foreach ($window in @($shellApp.Windows())) {
          try {
            $viewPath = [string]$window.Document.Folder.Self.Path
            if ([string]::Equals($viewPath, [string]$folderPath, [StringComparison]::OrdinalIgnoreCase)) { $window.Quit(); $closed++ }
          } catch { }
        }
        if ($closed -gt 0) { $result = @{ ok=$true; code='folder_closed'; message='Окно папки закрыто.' } }
        else { $result = @{ ok=$false; code='folder_not_open'; message='Эта папка сейчас не открыта в Проводнике.' } }
      } catch { $result = @{ ok=$false; code='folder_close_failed'; message=$_.Exception.Message } }
    }
  } else {
    $result = @{ ok=$false; code='folder_not_found'; message='Не нашёл эту папку. Назови её или укажи полный путь.' }
  }
  $result | ConvertTo-Json -Compress
  exit
}

$n = Normalize-AppName $q
$targets = @(
  @{ Key='notepad'; Aliases=@('notepad','блокнот','notepadexe'); Processes=@('notepad'); Launch='notepad' },
  @{ Key='discord'; Aliases=@('discord','дискорд'); Processes=@('Discord'); Launch='discord' },
  @{ Key='calculator'; Aliases=@('calculator','калькулятор','calc'); Processes=@('Calculator','calc'); Launch='calculator' },
  @{ Key='telegram'; Aliases=@('telegram','телеграм'); Processes=@('Telegram'); Launch='telegram' },
  @{ Key='steam'; Aliases=@('steam','стим'); Processes=@('steam'); Launch='steam' },
  @{ Key='chrome'; Aliases=@('chrome','хром','googlechrome','гуглхром'); Processes=@('chrome'); Launch='chrome' },
  @{ Key='opera'; Aliases=@('opera','operagx','operagxbrowser','опера','операгх','операгикс'); Processes=@('opera'); Launch='opera' },
  @{ Key='firefox'; Aliases=@('firefox','фаерфокс','файрфокс'); Processes=@('firefox'); Launch='firefox' },
  @{ Key='brave'; Aliases=@('brave','браве'); Processes=@('brave'); Launch='brave' },
  @{ Key='edge'; Aliases=@('edge','эдж','microsoftedge'); Processes=@('msedge'); Launch='edge' },
  @{ Key='vscode'; Aliases=@('vscode','visualstudiocode','код'); Processes=@('Code'); Launch='vscode' },
  @{ Key='word'; Aliases=@('word','ворд','microsoftword'); Processes=@('WINWORD'); Launch='word' },
  @{ Key='excel'; Aliases=@('excel','эксель'); Processes=@('EXCEL'); Launch='excel' },
  @{ Key='spotify'; Aliases=@('spotify','спотифай'); Processes=@('Spotify'); Launch='spotify' },
  @{ Key='vlc'; Aliases=@('vlc','vlcplayer','влс'); Processes=@('vlc'); Launch='vlc' },
  @{ Key='obs'; Aliases=@('obs','obsstudio','обс'); Processes=@('obs64','obs32'); Launch='obs' },
  @{ Key='epic'; Aliases=@('epicgames','epicgameslauncher','эпик','эпикгеймс'); Processes=@('EpicGamesLauncher'); Launch='epic' },
  @{ Key='winrar'; Aliases=@('winrar','винрар'); Processes=@('WinRAR'); Launch='winrar' },
  @{ Key='explorer'; Aliases=@('explorer','проводник'); Processes=@('explorer'); Launch='explorer' }
)

$target = $null
foreach ($item in $targets) {
  foreach ($alias in $item.Aliases) {
    $aliasNorm = Normalize-AppName $alias
    if ($n -eq $aliasNorm -or ($aliasNorm.Length -ge 4 -and $n.Contains($aliasNorm))) {
      $target = $item
      break
    }
  }
  if ($target) { break }
}

if ($operation -eq 'close') {
  if ($target -and $target.Key -eq 'explorer') {
    try {
      $shellApp = New-Object -ComObject Shell.Application
      $closed = 0
      foreach ($window in @($shellApp.Windows())) { try { $window.Quit(); $closed++ } catch { } }
      if ($closed -gt 0) { $result = @{ ok=$true; code='explorer_windows_closed'; message='Окна Проводника закрыты; рабочий стол и панель задач продолжают работать.' } }
      else { $result = @{ ok=$false; code='not_running'; message='Открытых окон Проводника нет.' } }
    } catch { $result = @{ ok=$false; code='close_failed'; message=$_.Exception.Message } }
  } else {
    if ($target) {
      $procs = @(Get-Process -Name $target.Processes -ErrorAction SilentlyContinue)
    } else {
      $procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $processName = Normalize-AppName $_.ProcessName
        $windowTitle = Normalize-AppName $_.MainWindowTitle
        $_.Id -ne $PID -and $_.MainWindowHandle -ne 0 -and $processName.Length -ge 3 -and
          ($processName -eq $n -or $processName.Contains($n) -or $n.Contains($processName) -or
           ($windowTitle.Length -ge 3 -and ($windowTitle.Contains($n) -or $n.Contains($windowTitle))))
      })
    }
    if ($procs.Count -eq 0) {
      $result = @{ ok=$false; code='not_running'; message='Это приложение сейчас не запущено.' }
    } else {
      $requested = 0
      $needsSave = 0
      foreach ($p in $procs) {
        try {
          if ($p.MainWindowHandle -ne 0) {
            if ($p.CloseMainWindow()) { $requested++ } else { $needsSave++ }
          } elseif ($target.Key -eq 'discord') {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            $requested++
          }
        } catch { }
      }
      if ($requested -gt 0) {
        $result = @{ ok=$true; code='close_sent'; message='Запрос на закрытие отправлен.' }
      } elseif ($needsSave -gt 0) {
        $result = @{ ok=$false; code='save_dialog'; message='Приложение не закрылось. Возможно, в нём есть несохранённые изменения.' }
      } else {
        $result = @{ ok=$false; code='no_window'; message='Процесс найден, но его окно не удалось закрыть.' }
      }
    }
  }
} else {
  $started = $false
  $method = ''
  if ($target) {
    switch ($target.Key) {
      'notepad' {
        Start-Process -FilePath (Join-Path $env:WINDIR 'System32\notepad.exe')
        $started = $true; $method = 'notepad'
      }
      'calculator' {
        Start-Process -FilePath (Join-Path $env:WINDIR 'System32\calc.exe')
        $started = $true; $method = 'calculator'
      }
      'discord' {
        $updater = Join-Path $env:LOCALAPPDATA 'Discord\Update.exe'
        if (Test-Path -LiteralPath $updater) {
          Start-Process -FilePath $updater -ArgumentList @('--processStart','Discord.exe') -WorkingDirectory (Split-Path $updater)
          $started = $true; $method = 'discord-updater'
        }
      }
      'telegram' {
        $telegramPaths = @(
          (Join-Path $env:APPDATA 'Telegram Desktop\Telegram.exe'),
          (Join-Path $env:LOCALAPPDATA 'Programs\Telegram Desktop\Telegram.exe')
        )
        $exe = $telegramPaths | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
        if ($exe) { Start-Process -FilePath $exe; $started = $true; $method='telegram-path' }
      }
      'steam' {
        $exe = Get-Command 'steam.exe' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='steam-path' }
      }
      'chrome' {
        $exe = Get-Command 'chrome.exe' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='chrome-path' }
      }
      'edge' {
        $exe = Get-Command 'msedge.exe' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='edge-path' }
      }
      'vscode' {
        $exe = Get-Command 'code.exe' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='vscode-path' }
      }
      'word' {
        $exe = Get-Command 'WINWORD.EXE' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='word-path' }
      }
      'excel' {
        $exe = Get-Command 'EXCEL.EXE' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='excel-path' }
      }
      'spotify' {
        $exe = Get-Command 'Spotify.exe' -ErrorAction SilentlyContinue
        if ($exe) { Start-Process -FilePath $exe.Source; $started=$true; $method='spotify-path' }
      }
      'explorer' {
        Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe')
        $started=$true; $method='explorer'
      }
    }
  }

  if (-not $started) {
    $roots = @(
      (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'),
      (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs')
    ) | Where-Object { Test-Path -LiteralPath $_ }
    $links = @()
    foreach ($root in $roots) {
      $links += Get-ChildItem -LiteralPath $root -Filter '*.lnk' -File -Recurse -ErrorAction SilentlyContinue
    }
    $link = $links | Where-Object {
      $name = Normalize-AppName $_.BaseName
      $name.Length -ge 3 -and ($name -eq $n -or $name.Contains($n) -or $n.Contains($name))
    } | Select-Object -First 1

    if ($link) {
      $shell = New-Object -ComObject WScript.Shell
      $shortcut = $shell.CreateShortcut($link.FullName)
      if ($shortcut.TargetPath -and (Test-Path -LiteralPath $shortcut.TargetPath)) {
        if ($shortcut.Arguments) {
          Start-Process -FilePath $shortcut.TargetPath -ArgumentList $shortcut.Arguments -WorkingDirectory $shortcut.WorkingDirectory
        } else {
          Start-Process -FilePath $shortcut.TargetPath -WorkingDirectory $shortcut.WorkingDirectory
        }
        $started=$true; $method='start-menu-shortcut'
      }
    }
  }

  if (-not $started -and $n.Length -ge 3) {
    $apps = @(Get-StartApps | Where-Object {
      $name = Normalize-AppName $_.Name
      $name -eq $n -or $name.Contains($n) -or $n.Contains($name)
    })
    if ($apps.Count -gt 0 -and $apps[0].AppID) {
      Start-Process -FilePath (Join-Path $env:WINDIR 'explorer.exe') -ArgumentList ('shell:AppsFolder\' + $apps[0].AppID)
      $started=$true; $method='windows-start-app'
    }
  }

  if ($started) {
    $result = @{ ok=$true; code='started'; message='Приложение запущено.'; method=$method }
  } else {
    $result = @{ ok=$false; code='app_not_found'; message='Не нашёл это приложение в меню «Пуск» или среди известных установленных программ.' }
  }
}
$result | ConvertTo-Json -Compress
`;

function runWindowsAppAction(action, query) {
  return new Promise((resolve) => {
    if (process.platform !== 'win32') {
      resolve({ ok: false, code: 'unsupported_os', message: 'Управление приложениями доступно только в Windows.' });
      return;
    }
    let child;
    let scriptFile = '';
    let fs;
    try {
      // A UTF-8-BOM temp script avoids both Windows command-line length limits
      // and locale-dependent decoding of Russian commands sent through stdin.
      fs = require('node:fs');
      const os = require('node:os');
      const path = require('node:path');
      scriptFile = path.join(os.tmpdir(), 'jarvis-app-action-' + process.pid + '-' + Date.now() + '.ps1');
      fs.writeFileSync(scriptFile, '\uFEFF' + WINDOWS_APP_ACTION_SCRIPT, { encoding: 'utf8' });
      child = spawn('powershell.exe', ['-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', scriptFile], {
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
        env: { ...process.env, JARVIS_APP_ACTION: action, JARVIS_APP_QUERY: query }
      });
    } catch (error) {
      if (fs && scriptFile) { try { fs.unlinkSync(scriptFile); } catch (_) {} }
      resolve({ ok: false, code: 'spawn_failed', message: error.message });
      return;
    }
    let stdout = '';
    let stderr = '';
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (scriptFile) { try { fs.unlinkSync(scriptFile); } catch (_) {} }
      resolve(value);
    };
    const timer = setTimeout(() => {
      try { child.kill(); } catch (_) {}
      finish({ ok: false, code: 'timeout', message: 'Windows не ответила на команду вовремя. Повторите её.' });
    }, 15000);
    if (typeof timer.unref === 'function') timer.unref();
    child.stdout.on('data', chunk => { if (stdout.length < 12000) stdout += String(chunk); });
    child.stderr.on('data', chunk => { if (stderr.length < 4000) stderr += String(chunk); });
    child.once('error', error => finish({ ok: false, code: 'spawn_failed', message: error.message }));
    child.once('close', code => {
      const lines = stdout.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
      for (let i = lines.length - 1; i >= 0; i--) {
        try { finish(JSON.parse(lines[i])); return; } catch (_) {}
      }
      finish({ ok: false, code: 'no_result', message: (stderr || 'Windows не вернула результат команды.').trim().slice(0, 500) + ' (код ' + code + ')' });
    });
  });
}

function cleanWindowsTarget(value) {
  return String(value || '')
    .replace(/\s+(?:котор(?:ый|ая|ое|ую)\b.*|у\s+меня\b.*|которое\s+есть\s+на\s+пк\b.*|на\s+(?:моем|моём)\s+компьютере\b.*)$/iu, '')
    .replace(/^(?:приложение|программу|программу\s+под\s+названием)\s+/iu, '')
    .replace(/[.!?,;:]+$/g, '')
    .trim();
}

async function handleWindowsAppCommand(rawText) {
  const clean = String(rawText || '').trim().replace(/^(?:(?:эй\s+)?(?:aurel|аурел|аурэль)[,\s:;.!?—-]*)/iu, '').trim();
  if (!clean) return { handled: false };

  if (/^(?:сверни(?:сь)?|свернуть|минимизируй|minimize)(?:\s+(?:(?:это|текущее|главное)\s+)?(?:окно|окна|приложение|aurel|desktop|window|app))?(?:\s+пожалуйста)?\s*$/iu.test(clean)) {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.minimize();
    return { handled: true, text: 'Сворачиваю окно AUREL.' };
  }
  if (/^(?:разверни|развернуть|максимизируй|раскрой|maximize)(?:\s+(?:(?:это|текущее|главное)\s+)?(?:окно|окна|приложение|aurel|desktop|window|app))?(?:\s+пожалуйста)?\s*$/iu.test(clean)) {
    if (mainWindow && !mainWindow.isDestroyed()) { mainWindow.show(); mainWindow.maximize(); mainWindow.focus(); }
    return { handled: true, text: 'Разворачиваю окно AUREL.' };
  }
  if (/^(?:восстанови|верни)(?:\s+(?:обычный\s+размер\s+)?(?:окно|окна|приложение|aurel|window|app))?(?:\s+пожалуйста)?\s*$/iu.test(clean)) {
    if (mainWindow && !mainWindow.isDestroyed()) { mainWindow.show(); mainWindow.unmaximize(); mainWindow.focus(); }
    return { handled: true, text: 'Возвращаю обычный размер окна.' };
  }
  if (/^(?:закрой|выключи|заверши|выход из)\s+(?:aurel|аурел|аурэль|джарвис|jarvis|приложение)\s*$/iu.test(clean)) {
    app.quit();
    return { handled: true, text: 'Завершаю работу AUREL.' };
  }

  const folderCloseMatch = clean.match(/^(?:закрой|закрыть|закрыл|закрыла|закрыли|close)\s+(?:папку|каталог|folder)\s+(.+)$/iu);
  const folderOpenMatch = clean.match(/^(?:открой|открыть|открыл|открыла|открыли|покажи|open)\s+(?:папку|каталог|folder)\s+(.+)$/iu);
  const commonFolderMatch = clean.match(/^(?:открой|открыть|открыл|открыла|покажи|open)\s+(рабочий\s+стол|загрузки|документы|фото\s+и\s+видео|фото|картинки|изображения|видео|музыка|desktop|downloads|documents|pictures|videos|music)$/iu);
  if (folderCloseMatch || folderOpenMatch || commonFolderMatch) {
    const folderName = cleanWindowsTarget((folderCloseMatch || folderOpenMatch || commonFolderMatch)[1]);
    const folderOperation = folderCloseMatch ? 'close' : 'open';
    const folderResult = await runWindowsAppAction(folderOperation, 'folder:' + folderName);
    if (folderResult.ok) {
      recordActivity((folderOperation === 'open' ? 'Открыта папка: ' : 'Закрыта папка: ') + folderName, 'success');
      return { handled: true, text: (folderOperation === 'open' ? 'Открываю папку «' : 'Закрываю папку «') + folderName + '».' };
    }
    return { handled: true, text: (folderOperation === 'open' ? 'Не удалось открыть папку «' : 'Не удалось закрыть папку «') + folderName + '». ' + (folderResult.message || '') };
  }

  const websiteOpenMatch = clean.match(/^(?:открой|открыть|открыл|открыла|открыли|зайди\s+на|перейди\s+на|open|go\s+to)\s+(?:сайт\s+)?(.+)$/iu);
  if (websiteOpenMatch) {
    const rawSite = websiteOpenMatch[1].trim().replace(/[.!?,;:]+$/g, '');
    const siteKey = rawSite.toLowerCase().replace(/^https?:\/\//i, '').replace(/^www\./i, '').replace(/\/.*$/g, '').replace(/[._\-\s]/g, '');
    const siteMap = {
      'youtube': 'https://www.youtube.com', 'youtubecom': 'https://www.youtube.com',
      'ютуб': 'https://www.youtube.com', 'ютубком': 'https://www.youtube.com',
      'browser': 'https://www.google.com', 'браузер': 'https://www.google.com',
      'google': 'https://www.google.com', 'googlecom': 'https://www.google.com', 'гугл': 'https://www.google.com',
      'yandex': 'https://ya.ru', 'yandexru': 'https://ya.ru', 'яндекс': 'https://ya.ru',
      'vk': 'https://vk.com', 'vkcom': 'https://vk.com', 'вк': 'https://vk.com', 'вконтакте': 'https://vk.com',
      'twitch': 'https://www.twitch.tv', 'twitchtv': 'https://www.twitch.tv',
      'github': 'https://github.com', 'githubcom': 'https://github.com', 'гитхаб': 'https://github.com',
      'gmail': 'https://mail.google.com', 'gmailcom': 'https://mail.google.com', 'почта': 'https://mail.google.com'
    };
    let url = siteMap[siteKey] || '';
    if (!url && /^(?:https?:\/\/)?(?:[a-z0-9-]+\.)+(?:com|ru|de|org|net|io|tv|app|ai|co|me|info|dev|gg|uk|fr|pl|ua|by)(?:\/[^\s]*)?$/i.test(rawSite)) {
      url = /^https?:\/\//i.test(rawSite) ? rawSite : 'https://' + rawSite;
    }
    if (url) {
      await openUrl(url);
      recordActivity('Открыт сайт: ' + rawSite, 'success');
      return { handled: true, text: 'Открываю ' + rawSite + ' в браузере.' };
    }
  }

  const openMatch = clean.match(/^(?:открой|открыть|открыл|открыла|открыли|запусти|запустить|запустил|запустила|запустили|включи|включить|включил|включила|open|launch|start)\s+(.+)$/iu);
  const closeMatch = clean.match(/^(?:закрой|закрыть|закрыл|закрыла|закрыли|закрыло|выключи|выключить|выключил|выключила|выключили|заверши|завершить|завершил|завершила|завершили|close|closed|quit|exit)\s+(.+)$/iu);
  const match = openMatch || closeMatch;
  if (!match) return { handled: false };

  const target = cleanWindowsTarget(match[1]);
  if (!target) return { handled: true, text: 'Назови приложение, которое нужно ' + (openMatch ? 'открыть.' : 'закрыть.') };

  const operation = openMatch ? 'open' : 'close';
  const result = await runWindowsAppAction(operation, target);
  if (result.ok) {
    recordActivity((operation === 'open' ? 'Запущено: ' : 'Закрытие: ') + target, 'success');
    if (operation === 'open') return { handled: true, text: 'Открываю ' + target + '.' };
    return { handled: true, text: 'Отправил запрос на закрытие ' + target + '. Если там есть несохранённые изменения, Windows предложит их сохранить.' };
  }
  recordActivity((operation === 'open' ? 'Не найдено приложение: ' : 'Не удалось закрыть: ') + target, 'warning');
  if (result.code === 'not_running') return { handled: true, text: target + ' сейчас не запущено.' };
  if (result.code === 'save_dialog') return { handled: true, text: target + ' не закрылся. Возможно, приложение ожидает сохранения изменений.' };
  if (operation === 'close' && result.code === 'app_not_found') return { handled: true, text: 'Не нашёл процесс ' + target + '. Возможно, приложение уже закрыто.' };
  return { handled: true, text: (operation === 'open' ? 'Не удалось открыть ' : 'Не удалось закрыть ') + target + '. ' + (result.message || 'Проверь, что приложение установлено.') };
}
'''

# Let explicit Windows app/window commands run before legacy search fallbacks.
built_in_marker = "async function handleBuiltInCommand(text) {"
if built_in_marker not in main:
    raise SystemExit("Не найден обработчик встроенных команд Windows.")
main = main.replace(
    built_in_marker,
    local_conversation_code + "\n" + windows_command_code + "\n" + built_in_marker,
    1,
)
command_hook = "async function handleBuiltInCommand(text) {\n  const q = text.toLowerCase().replace(/[!?.,]/g, '').trim();"
command_hook_new = "async function handleBuiltInCommand(text) {\n  const personalMemory = await handleAurelMemoryCommand(text);\n  if (personalMemory.handled) return personalMemory;\n  const windowsCommand = await handleWindowsAppCommand(text);\n  if (windowsCommand.handled) return windowsCommand;\n  const q = text.toLowerCase().replace(/[!?.,]/g, '').trim();"
if command_hook not in main:
    raise SystemExit("Не найдено место для подключения команд открытия/закрытия приложений.")
main = main.replace(command_hook, command_hook_new, 1)

package = json.loads(package_path.read_text(encoding="utf-8"))
package["version"] = "1.5.5"
package.setdefault("build", {})["artifactName"] = "AUREL-Setup-${version}-x64.${ext}"
package["build"].setdefault("nsis", {})["shortcutName"] = "AUREL"
main_path.write_text(main, encoding="utf-8")
package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

assert "isExplicitWebSearch(text)" in main
assert "localConversationReply(text)" in main
assert "handleAurelMemoryCommand(text)" in main
assert "aurel-memory.json" in main
assert "if (!getApiKey())" in main
assert "async function handleWindowsAppCommand" in main
assert "CloseMainWindow()" in main
assert "Get-StartApps" in main
assert "'-File', scriptFile" in main
assert "fs.writeFileSync(scriptFile" in main
assert "fs.writeFileSync(scriptFile, '\\uFEFF'" in main
assert "child.stdin.end(WINDOWS_APP_ACTION_SCRIPT" not in main
assert "child.stdin.end(WINDOWS_APP_ACTION_SCRIPT" not in main
assert "'-File', scriptFile" in main
assert "encoded = Buffer.from(WINDOWS_APP_ACTION_SCRIPT" not in main

assert "[^\\p{L}\\p{N}]" in main
assert "youtube" in main.lower() and "ютуб" in main.lower()
assert "folderCloseMatch" in main and "folderOpenMatch" in main
assert "ArgumentList ('\"' + $folderPath + '\"')" in main
assert "закрыл|закрыла|закрыли" in main
assert "открыл|открыла|открыли" in main
assert "explorer_windows_closed" in main
assert package["version"] == "1.5.5"
assert package["build"]["artifactName"] == "AUREL-Setup-${version}-x64.${ext}"
assert "aurel|аурел|аурэль" in main.lower()

assert "const windowsCommand = await handleWindowsAppCommand(text);" in main
assert "Открыл результаты поиска в браузере: " in main
assert "сверни(?:сь)?" in main
assert "minimize" in main
assert package["version"] == "1.5.5"
print("Applied AUREL 1.5.5 targeted Windows app, site, and folder command expansion.")
