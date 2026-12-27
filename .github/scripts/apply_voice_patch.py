from pathlib import Path
import json

ROOT = Path.cwd()

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if old not in source:
        if new in source:
            return source
        raise SystemExit("Не найден участок для обновления: " + label)
    return source.replace(old, new, 1)

main_path = ROOT / "main.js"
preload_path = ROOT / "preload.js"
package_path = ROOT / "package.json"
main = main_path.read_text(encoding="utf-8")
preload = preload_path.read_text(encoding="utf-8")

main = replace_once(
    main,
    "const { spawn } = require('node:child_process');",
    "const { spawn } = require('node:child_process');\nconst readline = require('node:readline');\nconst electronSession = require('electron').session;\nconst electronShell = require('electron').shell;\napp.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');",
    "imports and audio autoplay policy",
)
main = replace_once(
    main,
    "let store;",
    "let store;\nlet voiceTtsProcess;\nlet voiceTtsReady = false;\nlet voiceTtsPending = [];\nlet voiceAgentProcess;\nlet voiceAgentRestartTimer;\nlet voiceAgentRestartAttempts = 0;\nlet voiceAgentStopping = false;\nlet voiceAgentReportedError = false;\nlet appIsQuitting = false;",
    "voice runtime state",
)
main = replace_once(
    main,
    "    voiceOutput: true,\n    soundEffects: false",
    "    voiceOutput: true,\n    alwaysListening: true,\n    voiceConsent: false,\n    microphoneDeviceKey: '',\n    soundEffects: false",
    "default voice settings",
)

voice_main = r'''
function installVoicePermissionHandlers() {
  const ses = electronSession.defaultSession;
  const isTrustedWindow = (webContents) => Boolean(
    mainWindow && !mainWindow.isDestroyed() &&
    webContents && webContents.id === mainWindow.webContents.id &&
    String(webContents.getURL() || '').startsWith('file://')
  );
  ses.setPermissionCheckHandler((webContents, permission) => {
    return permission === 'media' && isTrustedWindow(webContents);
  });
  ses.setPermissionRequestHandler((webContents, permission, callback, details) => {
    const mediaTypes = details && Array.isArray(details.mediaTypes) ? details.mediaTypes : [];
    const audioOnly = mediaTypes.includes('audio') && !mediaTypes.includes('video');
    callback(permission === 'media' && audioOnly && isTrustedWindow(webContents));
  });
}

function emitVoiceEvent(payload) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  mainWindow.webContents.send('voice:event', payload);
}

function getVoiceRuntimePaths() {
  const root = app.isPackaged
    ? path.join(process.resourcesPath, 'voice')
    : path.join(__dirname, 'voice_runtime');
  return {
    executable: path.join(root, 'bin', 'JarvisVoice', 'JarvisVoice.exe'),
    model: path.join(root, 'model', 'vosk-model-small-ru-0.22'),
    modelEn: path.join(root, 'model', 'vosk-model-small-en-us-0.15'),
    ttsModel: path.join(root, 'model', 'tts', 'ru_RU-ruslan-medium.onnx')
  };
}

function writeVoiceAgentCommand(command) {
  if (!voiceAgentProcess || voiceAgentProcess.killed || !voiceAgentProcess.stdin.writable) {
    throw new Error('Голосовой модуль ещё запускается или недоступен.');
  }
  voiceAgentProcess.stdin.write(JSON.stringify(command) + '\n');
}

function startVoiceTts() {
  if (process.platform !== 'win32' || voiceTtsProcess) return Boolean(voiceTtsProcess);
  const paths = getVoiceRuntimePaths();
  if (!fs.existsSync(paths.executable) || !fs.existsSync(paths.ttsModel)) {
    emitVoiceEvent({ type: 'error', message: 'Не найдена встроенная модель автономного голоса Piper.' });
    return false;
  }
  try {
    const child = spawn(paths.executable, ['--model', paths.model, '--tts-model', paths.ttsModel, '--tts-only'], {
      cwd: path.dirname(paths.executable),
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' }
    });
    voiceTtsProcess = child;
    voiceTtsReady = false;
    const output = readline.createInterface({ input: child.stdout });
    output.on('line', (line) => {
      try {
        const payload = JSON.parse(line);
        if (payload.type === 'ready') {
          voiceTtsReady = true;
          const queued = voiceTtsPending.splice(0);
          for (const text of queued) writeVoiceTtsCommand({ type: 'speak', text });
        }
        emitVoiceEvent(payload);
      } catch (error) {
        console.warn('[JARVIS Piper]', error.message);
      }
    });
    child.stderr.on('data', chunk => {
      const message = String(chunk || '').trim();
      if (message) console.warn('[JARVIS Piper]', message.slice(0, 400));
    });
    child.on('error', error => {
      voiceTtsReady = false;
      emitVoiceEvent({ type: 'tts_error', message: 'Не удалось запустить автономный голос Piper: ' + error.message });
    });
    child.on('exit', code => {
      output.close();
      if (voiceTtsProcess === child) voiceTtsProcess = null;
      voiceTtsReady = false;
      if (!appIsQuitting && voiceTtsPending.length) {
        emitVoiceEvent({ type: 'tts_error', message: 'Автономный голос Piper завершился (код ' + code + ').' });
      }
    });
    return true;
  } catch (error) {
    voiceTtsProcess = null;
    voiceTtsReady = false;
    emitVoiceEvent({ type: 'tts_error', message: 'Ошибка запуска Piper: ' + error.message });
    return false;
  }
}

function writeVoiceTtsCommand(command) {
  if (!voiceTtsProcess || voiceTtsProcess.killed || !voiceTtsProcess.stdin.writable) {
    throw new Error('Автономный голос Piper ещё загружается.');
  }
  voiceTtsProcess.stdin.write(JSON.stringify(command) + '\n');
}

function stopVoiceTts() {
  const child = voiceTtsProcess;
  voiceTtsReady = false;
  voiceTtsPending = [];
  if (!child) return;
  try { if (child.stdin.writable) child.stdin.write(JSON.stringify({ type: 'stop' }) + '\n'); } catch (_) {}
  setTimeout(() => { if (voiceTtsProcess === child && !child.killed) child.kill(); }, 1200).unref?.();
}

function stopVoiceAgent() {
  if (voiceAgentRestartTimer) {
    clearTimeout(voiceAgentRestartTimer);
    voiceAgentRestartTimer = null;
  }
  if (!voiceAgentProcess) return;
  voiceAgentStopping = true;
  try { writeVoiceAgentCommand({ type: 'stop' }); } catch (_) {}
  const child = voiceAgentProcess;
  const killTimer = setTimeout(() => {
    if (voiceAgentProcess === child && !child.killed) child.kill();
  }, 1200);
  if (typeof killTimer.unref === 'function') killTimer.unref();
}

function startVoiceAgent() {
  if (process.platform !== 'win32') {
    emitVoiceEvent({ type: 'error', message: 'Голосовой режим в этой сборке поддерживается на Windows.' });
    return false;
  }
  if (store?.settings?.alwaysListening === false) {
    emitVoiceEvent({ type: 'status', state: 'disabled', message: 'Голосовой режим выключен в настройках.' });
    return false;
  }
  if (store?.settings?.voiceConsent !== true) {
    emitVoiceEvent({ type: 'status', state: 'permission', message: 'Сначала разрешите JARVIS использовать микрофон.' });
    return false;
  }
  if (voiceAgentProcess && !voiceAgentProcess.killed) return true;

  const paths = getVoiceRuntimePaths();
  if (!fs.existsSync(paths.executable) || !fs.existsSync(paths.model) || !fs.existsSync(paths.ttsModel)) {
    emitVoiceEvent({ type: 'error', message: 'Не найдены встроенные файлы автономного голосового модуля. Переустановите JARVIS.' });
    return false;
  }

  voiceAgentStopping = false;
  voiceAgentReportedError = false;
  emitVoiceEvent({ type: 'status', state: 'starting', message: 'Подключаю микрофон и загружаю автономный голос...' });

  try {
    const args = ['--model', paths.model, '--model-en', paths.modelEn, '--tts-model', paths.ttsModel];
    const deviceKey = String(store.settings.microphoneDeviceKey || '');
    if (deviceKey) args.push('--device-key', deviceKey);

    const child = spawn(paths.executable, args, {
      cwd: path.dirname(paths.executable),
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' }
    });
    voiceAgentProcess = child;

    const output = readline.createInterface({ input: child.stdout });
    output.on('line', (line) => {
      try {
        const payload = JSON.parse(line);
        if (payload.type === 'ready') voiceAgentRestartAttempts = 0;
        if (payload.type === 'error') voiceAgentReportedError = true;
        emitVoiceEvent(payload);
      } catch (error) {
        console.warn('[JARVIS voice] Некорректная строка голосового модуля:', error.message);
      }
    });
    child.stderr.on('data', (chunk) => {
      const message = String(chunk || '').trim();
      if (message) console.warn('[JARVIS voice]', message.slice(0, 500));
    });
    child.on('error', (error) => {
      voiceAgentReportedError = true;
      emitVoiceEvent({ type: 'error', message: 'Не удалось запустить голосовой модуль: ' + error.message });
    });
    child.on('exit', (code) => {
      output.close();
      if (voiceAgentProcess === child) voiceAgentProcess = null;
      if (appIsQuitting) {
        voiceAgentStopping = false;
        return;
      }
      if (voiceAgentStopping) {
        voiceAgentStopping = false;
        if (store?.settings?.alwaysListening !== false && store?.settings?.voiceConsent === true) {
          voiceAgentRestartTimer = setTimeout(() => {
            voiceAgentRestartTimer = null;
            startVoiceAgent();
          }, 500);
          if (typeof voiceAgentRestartTimer.unref === 'function') voiceAgentRestartTimer.unref();
        }
        return;
      }
      if (voiceAgentReportedError || code === 3) {
        voiceAgentReportedError = false;
        emitVoiceEvent({ type: 'status', state: 'error', message: 'Голосовой модуль остановлен. Устраните причину ошибки и нажмите «Повторить».' });
        return;
      }
      if (store?.settings?.alwaysListening !== false && store?.settings?.voiceConsent === true && voiceAgentRestartAttempts < 2) {
        voiceAgentRestartAttempts += 1;
        voiceAgentRestartTimer = setTimeout(() => {
          voiceAgentRestartTimer = null;
          startVoiceAgent();
        }, 5000);
        if (typeof voiceAgentRestartTimer.unref === 'function') voiceAgentRestartTimer.unref();
      } else {
        emitVoiceEvent({ type: 'status', state: 'error', message: 'Голосовой модуль завершил работу (код ' + code + ').' });
      }
    });
    return true;
  } catch (error) {
    voiceAgentProcess = null;
    voiceAgentReportedError = true;
    emitVoiceEvent({ type: 'error', message: 'Ошибка запуска микрофона: ' + error.message });
    return false;
  }
}

function speakWithVoiceAgent(rawText) {
  const text = String(rawText == null ? '' : rawText).trim().slice(0, 1800);
  if (!text) return false;
  if (voiceTtsReady) {
    writeVoiceTtsCommand({ type: 'speak', text });
  } else {
    voiceTtsPending.push(text);
    if (!startVoiceTts()) throw new Error('Не удалось запустить автономный голос Piper.');
  }
  return true;
}

'''

main = replace_once(main, "function createWindow() {", voice_main + "\nfunction createWindow() {\n  installVoicePermissionHandlers();", "voice runtime functions and mic permission handlers")
main = replace_once(
    main,
    "backgroundColor: '#070b12',",
    "backgroundColor: '#0b0c0e',",
    "graphite window background",
)
main = replace_once(
    main,
    "  mainWindow.once('ready-to-show', () => mainWindow.show());",
    "  mainWindow.once('ready-to-show', () => {\n    mainWindow.show();\n    if (store?.settings?.voiceOutput !== false) startVoiceTts();\n  });",
    "start offline speech service independently of microphone consent",
)

voice_ipc = r'''
ipcMain.handle('voice:consent', (event) => {
  assertTrusted(event);
  if (!store || !store.settings) throw new Error('Настройки JARVIS ещё не загружены.');
  store.settings = { ...store.settings, voiceConsent: true };
  // Consent must not be blocked by unrelated invalid legacy settings or a store-write error.
  try { saveStore(); } catch (error) {
    console.warn('[JARVIS voice] Не удалось сохранить согласие микрофона; оно действует до закрытия приложения:', error.message);
  }
  return { voiceConsent: true };
});
ipcMain.handle('voice:start', (event) => {
  assertTrusted(event);
  if (!store || !store.settings) throw new Error('Настройки JARVIS ещё не загружены.');
  store.settings = { ...store.settings, voiceConsent: true };
  return { started: startVoiceAgent() };
});
ipcMain.handle('voice:open-settings', (event) => {
  assertTrusted(event);
  return electronShell.openExternal('ms-settings:privacy-microphone');
});
ipcMain.handle('voice:stop', (event) => {
  assertTrusted(event);
  // Stop microphone recognition only. Speech output is independent from mic listening.
  stopVoiceAgent();
  emitVoiceEvent({ type: 'status', state: 'disabled', message: 'Голосовое управление выключено. Озвучивание ответов остаётся доступным.' });
  return true;
});
ipcMain.handle('voice:speak', (event, rawText) => {
  assertTrusted(event);
  return speakWithVoiceAgent(rawText);
});
ipcMain.on('voice:speech-finished', (event) => {
  try {
    assertTrusted(event);
    if (voiceTtsProcess && !voiceTtsProcess.killed && voiceTtsProcess.stdin.writable) writeVoiceTtsCommand({ type: 'resume' });
    if (voiceAgentProcess && !voiceAgentProcess.killed && voiceAgentProcess.stdin.writable) writeVoiceAgentCommand({ type: 'resume' });
  } catch (error) {
    console.warn('[JARVIS voice] Не удалось возобновить микрофон:', error.message);
  }
});
'''
main = replace_once(main, "ipcMain.handle('app:bootstrap'", voice_ipc + "\nipcMain.handle('app:bootstrap'", "voice IPC handlers")
main = replace_once(
    main,
    "  store.settings = { ...store.settings, assistantName, displayName, endpoint, model, voiceOutput: Boolean(incoming.voiceOutput), soundEffects: Boolean(incoming.soundEffects) };",
    "  store.settings = { ...store.settings, assistantName, displayName, endpoint, model, voiceOutput: Boolean(incoming.voiceOutput), alwaysListening: incoming.alwaysListening === undefined ? store.settings.alwaysListening !== false : Boolean(incoming.alwaysListening), voiceConsent: incoming.voiceConsent === true ? true : store.settings.voiceConsent === true, microphoneDeviceKey: incoming.microphoneDeviceKey === undefined ? (store.settings.microphoneDeviceKey || '') : String(incoming.microphoneDeviceKey || '').trim().slice(0, 240), soundEffects: Boolean(incoming.soundEffects) };",
    "save always-listening preference",
)
main = replace_once(
    main,
    "  if (incoming.clearApiKey === true) store.encryptedApiKey = '';",
    "  if (incoming.clearApiKey === true) store.encryptedApiKey = '';\n  if (store.settings.alwaysListening && store.settings.voiceConsent === true) {\n    if (voiceAgentProcess) stopVoiceAgent(); else startVoiceAgent();\n  } else {\n    stopVoiceAgent();\n  }\n  if (store.settings.voiceOutput) startVoiceTts(); else stopVoiceTts();",
    "apply voice preference immediately",
)
main = replace_once(
    main,
    "app.on('before-quit', () => { if (store && dataFile) saveStore(); });",
    "app.on('before-quit', () => { appIsQuitting = true; stopVoiceAgent(); stopVoiceTts(); if (store && dataFile) saveStore(); });",
    "stop voice runtime on quit",
)

preload = replace_once(
    preload,
    "  setTheme: (theme) => ipcRenderer.invoke('system:theme', theme)\n",
    "  setTheme: (theme) => ipcRenderer.invoke('system:theme', theme),\n"
    "  grantMicrophoneConsent: () => ipcRenderer.invoke('voice:consent'),\n"    "  startVoice: () => ipcRenderer.invoke('voice:start'),\n"
    "  openMicrophoneSettings: () => ipcRenderer.invoke('voice:open-settings'),\n"
    "  stopVoice: () => ipcRenderer.invoke('voice:stop'),\n"
    "  speakText: (text) => ipcRenderer.invoke('voice:speak', text),\n"
    "  voiceSpeechFinished: () => ipcRenderer.send('voice:speech-finished'),\n"
    "  onVoiceEvent: (callback) => {\n"
    "    if (typeof callback !== 'function') return () => {};\n"
    "    const listener = (_event, payload) => callback(payload);\n"
    "    ipcRenderer.on('voice:event', listener);\n"
    "    return () => ipcRenderer.removeListener('voice:event', listener);\n"
    "  }\n",
    "preload voice bridge",
)

# Keep all user data and the original files. Only upgrade the application manifest.
package = json.loads(package_path.read_text(encoding="utf-8"))
package["version"] = "1.5.3"
build = package.setdefault("build", {})
resources = build.setdefault("extraResources", [])
voice_resource = {
    "from": "voice_runtime",
    "to": "voice",
    "filter": ["bin/**/*", "model/**/*"]
}
if voice_resource not in resources:
    resources.append(voice_resource)

main_path.write_text(main, encoding="utf-8")
preload_path.write_text(preload, encoding="utf-8")
package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# Basic structural assertions to fail the build early if the patch ever drifts.
assert "function startVoiceAgent()" in main
assert "voice:event" in main
assert "alwaysListening" in main
assert "onVoiceEvent" in preload
assert any(x.get("to") == "voice" for x in resources)
print("Applied JARVIS 1.5.3: dedicated microphone consent IPC and safe empty microphone selection.")
