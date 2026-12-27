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
    "const { spawn } = require('node:child_process');\nconst readline = require('node:readline');\napp.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');",
    "imports and audio autoplay policy",
)
main = replace_once(
    main,
    "let store;",
    "let store;\nlet voiceAgentProcess;\nlet voiceAgentRestartTimer;\nlet voiceAgentRestartAttempts = 0;\nlet voiceAgentStopping = false;\nlet appIsQuitting = false;",
    "voice runtime state",
)
main = replace_once(
    main,
    "    voiceOutput: true,\n    soundEffects: false",
    "    voiceOutput: true,\n    alwaysListening: true,\n    soundEffects: false",
    "default voice settings",
)

voice_main = r'''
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
    ttsModel: path.join(root, 'model', 'tts', 'ru_RU-denis-medium.onnx')
  };
}

function writeVoiceAgentCommand(command) {
  if (!voiceAgentProcess || voiceAgentProcess.killed || !voiceAgentProcess.stdin.writable) {
    throw new Error('Голосовой модуль ещё запускается или недоступен.');
  }
  voiceAgentProcess.stdin.write(JSON.stringify(command) + '\n');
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
    emitVoiceEvent({ type: 'error', message: 'Постоянный голосовой режим пока поддерживается в этой сборке только на Windows.' });
    return false;
  }
  if (store && store.settings && store.settings.alwaysListening === false) {
    emitVoiceEvent({ type: 'status', state: 'disabled', message: 'Голосовой режим выключен в настройках.' });
    return false;
  }
  if (voiceAgentProcess && !voiceAgentProcess.killed) return true;

  const paths = getVoiceRuntimePaths();
  if (!fs.existsSync(paths.executable) || !fs.existsSync(paths.model) || !fs.existsSync(paths.ttsModel)) {
    emitVoiceEvent({
      type: 'error',
      message: 'Не найдены встроенные файлы автономного голосового модуля. Переустановите JARVIS из последней сборки.'
    });
    return false;
  }

  voiceAgentStopping = false;
  emitVoiceEvent({ type: 'status', state: 'starting', message: 'Запускаю локальное распознавание речи...' });

  try {
    const child = spawn(paths.executable, ['--model', paths.model, '--tts-model', paths.ttsModel], {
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
        if (store && store.settings && store.settings.alwaysListening !== false) {
          voiceAgentRestartTimer = setTimeout(() => {
            voiceAgentRestartTimer = null;
            startVoiceAgent();
          }, 400);
          if (typeof voiceAgentRestartTimer.unref === 'function') voiceAgentRestartTimer.unref();
        }
        return;
      }
      emitVoiceEvent({
        type: 'error',
        message: 'Голосовой модуль остановился (код ' + code + '). Проверяю возможность перезапуска.'
      });
      if (store && store.settings && store.settings.alwaysListening !== false && voiceAgentRestartAttempts < 3) {
        voiceAgentRestartAttempts += 1;
        voiceAgentRestartTimer = setTimeout(() => {
          voiceAgentRestartTimer = null;
          startVoiceAgent();
        }, 4000);
        if (typeof voiceAgentRestartTimer.unref === 'function') voiceAgentRestartTimer.unref();
      }
    });
    return true;
  } catch (error) {
    voiceAgentProcess = null;
    emitVoiceEvent({ type: 'error', message: 'Ошибка запуска микрофона: ' + error.message });
    return false;
  }
}

function speakWithVoiceAgent(rawText) {
  const text = cleanText(rawText, 1800);
  writeVoiceAgentCommand({ type: 'speak', text });
  return true;
}
'''
main = replace_once(main, "function createWindow() {", voice_main + "\nfunction createWindow() {", "voice runtime functions")
main = replace_once(
    main,
    "backgroundColor: '#070b12',",
    "backgroundColor: '#0b0c0e',",
    "graphite window background",
)
main = replace_once(
    main,
    "  mainWindow.once('ready-to-show', () => mainWindow.show());",
    "  mainWindow.once('ready-to-show', () => {\n    mainWindow.show();\n    if (store?.settings?.alwaysListening !== false) startVoiceAgent();\n  });",
    "automatic microphone startup",
)

voice_ipc = r'''
ipcMain.handle('voice:start', (event) => {
  assertTrusted(event);
  return { started: startVoiceAgent() };
});
ipcMain.handle('voice:stop', (event) => {
  assertTrusted(event);
  stopVoiceAgent();
  emitVoiceEvent({ type: 'status', state: 'disabled', message: 'Голосовой режим выключен.' });
  return true;
});
ipcMain.handle('voice:speak', (event, rawText) => {
  assertTrusted(event);
  return speakWithVoiceAgent(rawText);
});
ipcMain.on('voice:speech-finished', (event) => {
  try {
    assertTrusted(event);
    writeVoiceAgentCommand({ type: 'resume' });
  } catch (error) {
    console.warn('[JARVIS voice] Не удалось возобновить микрофон:', error.message);
  }
});
'''
main = replace_once(main, "ipcMain.handle('app:bootstrap'", voice_ipc + "\nipcMain.handle('app:bootstrap'", "voice IPC handlers")
main = replace_once(
    main,
    "  store.settings = { ...store.settings, assistantName, displayName, endpoint, model, voiceOutput: Boolean(incoming.voiceOutput), soundEffects: Boolean(incoming.soundEffects) };",
    "  store.settings = { ...store.settings, assistantName, displayName, endpoint, model, voiceOutput: Boolean(incoming.voiceOutput), alwaysListening: incoming.alwaysListening === undefined ? store.settings.alwaysListening !== false : Boolean(incoming.alwaysListening), soundEffects: Boolean(incoming.soundEffects) };",
    "save always-listening preference",
)
main = replace_once(
    main,
    "  if (incoming.clearApiKey === true) store.encryptedApiKey = '';",
    "  if (incoming.clearApiKey === true) store.encryptedApiKey = '';\n  if (store.settings.alwaysListening) startVoiceAgent(); else stopVoiceAgent();",
    "apply voice preference immediately",
)
main = replace_once(
    main,
    "app.on('before-quit', () => { if (store && dataFile) saveStore(); });",
    "app.on('before-quit', () => { appIsQuitting = true; stopVoiceAgent(); if (store && dataFile) saveStore(); });",
    "stop voice runtime on quit",
)

preload = replace_once(
    preload,
    "  setTheme: (theme) => ipcRenderer.invoke('system:theme', theme)\n",
    "  setTheme: (theme) => ipcRenderer.invoke('system:theme', theme),\n"
    "  startVoice: () => ipcRenderer.invoke('voice:start'),\n"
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
package["version"] = "1.4.0"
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
print("Applied JARVIS 1.4.0 voice patch. Always-on offline Russian recognition and offline Piper speech are enabled.")
