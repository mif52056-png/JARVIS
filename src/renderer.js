(() => {
  'use strict';
  const api = window.(?:aurel|аурел|аурэль);
  const $ = (selector, root = document) => root.querySelector(selector);
  const state = { page: 'home', data: null, busy: false, wakeUntil: 0, voiceAudio: null, pendingSpeechText: '', voiceOff: null, voiceState: 'starting', microphoneDevices: [] };
  const pageMeta = {
    home: ['CONTROL CENTER / OVERVIEW', 'Панель управления'],
    chat: ['ARTIFICIAL INTELLIGENCE / CHAT', 'ИИ-ассистент'],
    notes: ['PERSONAL MEMORY / NOTES', 'Заметки'],
    tasks: ['WORKSPACE / TASK TRACKER', 'Задачи'],
    system: ['DEVICE / DIAGNOSTICS', 'Система'],
    settings: ['CONFIGURATION / PREFERENCES', 'Настройки']
  };
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }
  function toast(message, error) {
    const node = document.createElement('div');
    node.className = 'toast' + (error ? ' error' : '');
    node.textContent = message;
    $('#toast-region').appendChild(node);
    setTimeout(() => node.remove(), 3600);
  }
  function fmtDate(value) {
    try { return new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)); }
    catch (_) { return ''; }
  }
  function updateClock() {
    const now = new Date();
    $('#clock').textContent = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit' }).format(now);
    $('#date-label').textContent = new Intl.DateTimeFormat('ru-RU', { weekday: 'long', day: 'numeric', month: 'long' }).format(now);
  }
  function updateCommon() {
    const d = state.data || {};
    const s = d.settings || {};
    $('#profile-name').textContent = s.displayName || 'Пользователь';
    $('#connection-label').textContent = s.hasApiKey ? 'ИИ подключён' : 'Локальный режим';
    $('#connection-hint').textContent = s.hasApiKey ? (s.model || 'Модель готова') : 'Добавьте API-ключ в настройках';
    $('#connection-dot').style.background = s.hasApiKey ? 'var(--green)' : 'var(--amber)';
    $('#system-status').textContent = 'СИСТЕМА ГОТОВА';
    $('#footer-version').textContent = 'AUREL DESKTOP • v' + (d.system && d.system.appVersion ? d.system.appVersion : '1.3.0');
    setVoiceStatus(state.voiceState, voiceStatusLabel(state.voiceState));
  }
  function go(page) {
    if (!pageMeta[page]) return;
    state.page = page;
    document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.page === page));
    $('#page-eyebrow').textContent = pageMeta[page][0];
    $('#page-title').textContent = pageMeta[page][1];
    render();
  }
  function panelHead(title, hint) {
    return '<div class="panel-head"><h3>' + title + '</h3><span>' + (hint || '') + '</span></div>';
  }
  function renderHome() {
    const d = state.data || {};
    const sys = d.system || {};
    const ram = Number(sys.usedMemoryPercent || 0);
    const activity = Array.isArray(d.activity) ? d.activity : [];
    const tasks = Array.isArray(d.tasks) ? d.tasks : [];
    const notes = Array.isArray(d.notes) ? d.notes : [];
    return '<div class="hero-grid"><section class="hero-card"><div class="hero-copy"><div class="tag">PERSONAL AI / ONLINE</div><h2>Добрый день.<br>Я готов к работе.</h2><p>Ваш персональный компьютерный ассистент. Управляйте задачами, сохраняйте заметки, задавайте вопросы и запускайте инструменты голосом или текстом.</p><div class="hero-actions"><button class="btn primary" data-action="open-chat">Начать диалог&nbsp; →</button><button class="btn ghost" data-page="settings">Подключить ИИ</button></div></div><div class="reactor"><div class="reactor-core">J</div></div></section><section class="panel"><div class="tag">ASSISTANT STATUS</div><h2 style="font-size:17px;font-weight:500;margin:13px 0 6px">A.U.R.E.L.</h2><p style="font-size:10px;color:#87a6bc;line-height:1.6;margin:0 0 13px">Локальные функции доступны сразу. Для диалога с нейросетью добавьте API-ключ в настройках.</p><div class="info-row"><span>Режим</span><strong>' + (d.settings && d.settings.hasApiKey ? 'AI ONLINE' : 'LOCAL') + '</strong></div><div class="info-row"><span>Активные задачи</span><strong>' + tasks.filter(t => !t.done).length + '</strong></div><div class="info-row"><span>Заметки</span><strong>' + notes.length + '</strong></div><button class="btn ghost" style="margin-top:13px;width:100%" data-page="settings">Настройки ассистента</button></section></div>' +
      '<div class="stats-grid"><div class="stat-card"><div class="stat-title">ОПЕРАЦИОННАЯ СИСТЕМА</div><div class="stat-value">' + esc(sys.platformName || 'Windows') + '</div><div class="stat-sub">' + esc(sys.arch || '—') + ' • версия ' + esc(sys.appVersion || '—') + '</div></div><div class="stat-card"><div class="stat-title">ПРОЦЕССОР</div><div class="stat-value">' + esc(sys.cpuCores || '—') + ' ядер</div><div class="stat-sub">' + esc(sys.cpu || 'Модель не определена') + '</div></div><div class="stat-card"><div class="stat-title">ИСПОЛЬЗОВАНИЕ RAM</div><div class="stat-value">' + ram + '%</div><div class="stat-sub">' + formatBytes(sys.totalMemory - sys.freeMemory) + ' из ' + formatBytes(sys.totalMemory) + '</div><div class="progress-track"><div class="progress-fill" style="width:' + ram + '%"></div></div></div><div class="stat-card"><div class="stat-title">ЛИЧНОЕ ПРОСТРАНСТВО</div><div class="stat-value">' + notes.length + ' / ' + tasks.length + '</div><div class="stat-sub">заметок / задач всего</div></div></div>' +
      '<div class="lower-grid"><section class="panel">' + panelHead('Последняя активность', 'EVENT LOG') + '<div class="activity-list">' + (activity.length ? activity.slice(0, 7).map(a => '<div class="activity-item"><i class="activity-bullet"></i><span>' + esc(a.text) + '<br><small style="color:#5e7b91">' + esc(fmtDate(a.at)) + '</small></span></div>').join('') : '<div class="empty-state">Здесь появятся события работы ассистента.</div>') + '</div></section><section class="panel">' + panelHead('Быстрые действия', 'SHORTCUTS') + '<div class="quick-grid"><button class="quick-action" data-action="launch" data-name="calculator"><span class="quick-icon">▦</span>Калькулятор</button><button class="quick-action" data-action="launch" data-name="notepad"><span class="quick-icon">▤</span>Блокнот</button><button class="quick-action" data-action="launch" data-name="explorer"><span class="quick-icon">▱</span>Проводник</button><button class="quick-action" data-action="launch" data-name="taskmanager"><span class="quick-icon">⌘</span>Диспетчер задач</button><button class="quick-action" data-action="open-site" data-name="youtube"><span class="quick-icon">▷</span>YouTube</button><button class="quick-action" data-action="open-site" data-name="google"><span class="quick-icon">⌕</span>Google</button></div></section></div>';
  }
  function formatBytes(value) {
    const n = Number(value || 0);
    if (!n) return '—';
    const units = ['Б','КБ','МБ','ГБ','ТБ'];
    const i = Math.min(Math.floor(Math.log(n) / Math.log(1024)), units.length - 1);
    return (n / Math.pow(1024, i)).toFixed(i > 1 ? 1 : 0) + ' ' + units[i];
  }
  function renderChat() {
    const d = state.data || {};
    const messages = Array.isArray(d.messages) ? d.messages : [];
    const settings = d.settings || {};
    return '<div class="chat-layout"><section class="panel chat-panel"><div class="chat-head"><div><strong>AUREL</strong><br><span>' + (settings.hasApiKey ? 'ИИ-ПОДКЛЮЧЕНИЕ АКТИВНО' : 'ЛОКАЛЬНЫЕ КОМАНДЫ ДОСТУПНЫ') + ' · ГОЛОСОВОЙ КОНТУР ВКЛЮЧЁН</span></div><button class="btn ghost" data-action="clear-chat">Очистить историю</button></div><div class="chat-messages" id="chat-messages">' + (messages.length ? messages.map(m => '<div class="message ' + (m.role === 'user' ? 'user' : 'assistant') + '"><div class="message-meta">' + (m.role === 'user' ? 'ВЫ' : 'A.U.R.E.L.') + '</div><div class="message-body">' + esc(m.content) + '</div></div>').join('') : '<div class="empty-state voice-welcome" style="margin:auto"><div class="welcome-core">A</div><strong>Я на связи.</strong>Просто скажите: «Aurel, открой калькулятор».<br>Микрофон работает автоматически, пока приложение открыто.</div>') + '</div><form class="chat-compose" id="chat-form"><textarea id="chat-input" maxlength="4000" placeholder="Напишите сообщение... (Enter — отправить)"></textarea><button class="btn primary" id="send-btn" type="submit">Отправить&nbsp; ➤</button></form></section></div>';
  }
  function renderNotes() {
    const notes = (state.data && state.data.notes) || [];
    return '<div class="page-heading"><div><h2>Личная память</h2><p>Сохраняйте важную информацию на этом компьютере.</p></div><span class="tag">' + notes.length + ' NOTES</span></div><form id="note-form" class="note-form"><input class="field-input" name="text" maxlength="2000" placeholder="Введите текст новой заметки..." required><button class="btn primary" type="submit">+ Добавить</button></form>' + (notes.length ? '<div class="note-grid">' + notes.map(n => '<article class="panel note-card"><p>' + esc(n.text) + '</p><small>' + esc(fmtDate(n.createdAt)) + '</small><div class="note-actions"><button class="btn danger" data-action="delete-note" data-id="' + esc(n.id) + '">Удалить</button></div></article>').join('') + '</div>' : '<div class="empty-state"><strong>Пока нет заметок</strong>Добавьте первую запись — она сохранится локально.</div>');
  }
  function renderTasks() {
    const tasks = (state.data && state.data.tasks) || [];
    const active = tasks.filter(t => !t.done);
    const done = tasks.filter(t => t.done);
    return '<div class="page-heading"><div><h2>Мои задачи</h2><p>Отмечайте выполненное и следите за текущими делами.</p></div><span class="tag">' + active.length + ' ACTIVE</span></div><form id="task-form" class="task-form"><input name="text" maxlength="500" placeholder="Какая задача нужна?" required><button class="btn primary" type="submit">+ Создать задачу</button></form><div class="task-list" style="grid-template-columns:1fr">' + (tasks.length ? tasks.map(t => '<div class="panel task-item ' + (t.done ? 'done' : '') + '"><input class="task-check" type="checkbox" data-action="toggle-task" data-id="' + esc(t.id) + '" ' + (t.done ? 'checked' : '') + '><span class="task-text">' + esc(t.text) + '</span><small style="color:#628198;font-size:8px">' + esc(fmtDate(t.createdAt)) + '</small><button class="btn danger" data-action="delete-task" data-id="' + esc(t.id) + '">×</button></div>').join('') : '<div class="empty-state"><strong>Список пуст</strong>Добавьте задачу, чтобы начать планирование.</div>') + '</div><p style="color:#648198;font-size:9px;margin-top:13px">Выполнено: ' + done.length + ' • Всего: ' + tasks.length + '</p>';
  }
  function renderSystem() {
    const s = (state.data && state.data.system) || {};
    const ram = Number(s.usedMemoryPercent || 0);
    return '<div class="page-heading"><div><h2>Диагностика устройства</h2><p>Информация, которую AUREL получает локально от Windows.</p></div><button class="btn" data-action="refresh-system">Обновить данные</button></div><div class="system-grid"><div class="panel system-card"><span>ОПЕРАЦИОННАЯ СИСТЕМА</span><strong>' + esc(s.platformName || '—') + '</strong><small style="color:#7392a9">' + esc(s.platform || '') + ' / ' + esc(s.arch || '') + '</small></div><div class="panel system-card"><span>ВЕРСИЯ AUREL</span><strong>' + esc(s.appVersion || '—') + '</strong><small style="color:#7392a9">Настольное приложение</small></div><div class="panel system-card"><span>ПРОЦЕССОР</span><strong>' + esc(s.cpuCores || 0) + ' ядер</strong><small style="color:#7392a9">' + esc(s.cpu || '—') + '</small></div><div class="panel system-card"><span>ОПЕРАТИВНАЯ ПАМЯТЬ</span><strong>' + formatBytes(s.totalMemory - s.freeMemory) + ' / ' + formatBytes(s.totalMemory) + '</strong><div class="progress-track"><div class="progress-fill" style="width:' + ram + '%"></div></div><small style="color:#7392a9">' + ram + '% используется</small></div><div class="panel system-card"><span>СВОБОДНО В RAM</span><strong>' + formatBytes(s.freeMemory) + '</strong><small style="color:#7392a9">Доступная память</small></div><div class="panel system-card"><span>ВРЕМЯ РАБОТЫ СИСТЕМЫ</span><strong>' + formatUptime(s.uptime) + '</strong><small style="color:#7392a9">С момента запуска ОС</small></div></div>';
  }
  function formatUptime(value) {
    const n = Math.max(0, Math.floor(Number(value || 0)));
    const days = Math.floor(n / 86400), hours = Math.floor((n % 86400) / 3600), mins = Math.floor((n % 3600) / 60);
    return days + ' дн. ' + hours + ' ч. ' + mins + ' мин.';
  }
  function renderSettings() {
    const s = (state.data && state.data.settings) || {};
    const micOptions = '<option value="">Системный микрофон по умолчанию</option>' +
      (state.microphoneDevices || []).map(device =>
        '<option value="' + esc(device.key) + '" ' + (device.key === s.microphoneDeviceKey ? 'selected' : '') + '>' +
        esc(device.name) + ' · ' + esc(device.hostApi) + (device.isDefault ? ' · по умолчанию' : '') + '</option>'
      ).join('');
    return '<div class="page-heading"><div><h2>Конфигурация AUREL</h2><p>Настройте ассистента и подключение к выбранному ИИ-провайдеру.</p></div><span class="tag">PREFERENCES</span></div><div class="panel" style="max-width:820px">' + panelHead('Профиль ассистента', 'LOCAL SETTINGS') + '<form id="settings-form"><div class="field-row"><div class="field"><label>Имя ассистента</label><input name="assistantName" maxlength="40" value="' + esc(s.assistantName || 'AUREL') + '" required></div><div class="field"><label>Ваше имя</label><input name="displayName" maxlength="60" value="' + esc(s.displayName || 'Пользователь') + '" required></div></div><div class="field"><label>API endpoint (OpenAI-compatible)</label><input name="endpoint" value="' + esc(s.endpoint || 'https://api.openai.com/v1') + '" placeholder="https://api.openai.com/v1" required></div><div class="field-row"><div class="field"><label>Модель</label><input name="model" value="' + esc(s.model || 'gpt-4o-mini') + '" placeholder="gpt-4o-mini" required></div><div class="field"><label>API-ключ ' + (s.hasApiKey ? '• сохранён' : '• не задан') + '</label><input name="apiKey" type="password" autocomplete="new-password" placeholder="' + (s.hasApiKey ? 'Оставьте пустым, чтобы не менять ключ' : 'Вставьте API-ключ') + '"></div></div><div class="field"><label>Микрофон на этом компьютере</label><select name="microphoneDeviceKey" id="microphone-device-select">' + micOptions + '</select><small style="color:#9e907a;font-size:9px">AUREL перечисляет все найденные устройства записи. Если выбранный микрофон отключат, будет использовано устройство Windows по умолчанию.</small></div><label class="checkbox-field"><input type="checkbox" name="alwaysListening" ' + (s.alwaysListening !== false ? 'checked' : '') + '> Всегда слушать слово активации «Aurel», пока приложение открыто</label><label class="checkbox-field"><input type="checkbox" name="voiceOutput" ' + (s.voiceOutput !== false ? 'checked' : '') + '> Отвечать автономным русским мужским голосом Piper</label><p class="voice-privacy-note">Распознавание речи и озвучивание ответов работают локально на компьютере. Интернет и API-ключ для голоса не требуются.</p><label class="checkbox-field"><input type="checkbox" name="soundEffects" ' + (s.soundEffects ? 'checked' : '') + '> Включить звуковые эффекты (резерв)</label><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:16px"><button type="submit" class="btn primary">Сохранить настройки</button><button type="button" class="btn danger" data-action="clear-api-key">Удалить сохранённый API-ключ</button></div></form></div><div class="panel" style="max-width:820px;margin-top:14px"><strong style="font-size:11px">Безопасность</strong><p style="color:#83a0b5;font-size:10px;line-height:1.7;margin-bottom:0">API-ключ хранится в локальном файле данных приложения в зашифрованном виде через системное хранилище Windows. Не вставляйте ключи в сообщения чата и не публикуйте их в GitHub.</p></div>';
  }
  function render() {
    const content = $('#content');
    if (state.page === 'home') content.innerHTML = renderHome();
    else if (state.page === 'chat') content.innerHTML = renderChat();
    else if (state.page === 'notes') content.innerHTML = renderNotes();
    else if (state.page === 'tasks') content.innerHTML = renderTasks();
    else if (state.page === 'system') content.innerHTML = renderSystem();
    else if (state.page === 'settings') content.innerHTML = renderSettings();
    updateCommon();
    if (state.page === 'chat') scrollChat();
  }
  function scrollChat() { const box = $('#chat-messages'); if (box) box.scrollTop = box.scrollHeight; }
  function voiceStatusLabel(status) {
    const labels = {
      starting: 'ЗАПУСК ГОЛОСА',
      listening: 'МИКРОФОН АКТИВЕН · СКАЖИТЕ «(?:aurel|аурел|аурэль)»',
      awake: 'СЛУШАЮ ВАС',
      working: 'ВЫПОЛНЯЮ КОМАНДУ',
      speaking: 'ОТВЕЧАЮ',
      disabled: 'ГОЛОС ВЫКЛЮЧЕН',
      error: 'МИКРОФОН НЕДОСТУПЕН',
      'speaking-ready': 'ГОЛОС ГОТОВ · МИКРОФОН НЕ ТРЕБУЕТСЯ'
    };
    return labels[status] || labels.starting;
  }
  function setVoiceStatus(status, message) {
    state.voiceState = status || state.voiceState;
    const chip = $('#voice-status');
    if (!chip) return;
    chip.dataset.state = state.voiceState;
    const label = $('#voice-status-text', chip);
    if (label) label.textContent = message || voiceStatusLabel(state.voiceState);
  }
  function speak(text) {
    const value = String(text || '').trim().slice(0, 1800);
    if (!value || !api || !state.data || !state.data.settings || state.data.settings.voiceOutput === false) return;
    state.pendingSpeechText = value;
    setVoiceStatus('speaking', voiceStatusLabel('speaking'));
    api.speakText(value).catch(error => {
      if (api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
      state.pendingSpeechText = '';
      setVoiceStatus('error', 'ОШИБКА АВТОНОМНОГО ГОЛОСА');
      toast('Piper не смог произнести ответ: ' + (error.message || 'ошибка'), true);
    });
  }
  function finishSpeechPlayback() {
    if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
    state.voiceAudio = null;
    state.pendingSpeechText = '';
    const settings = state.data && state.data.settings ? state.data.settings : {};
    const microphoneActive = settings.alwaysListening !== false && settings.voiceConsent === true;
    setVoiceStatus(microphoneActive ? 'listening' : 'speaking-ready', voiceStatusLabel(microphoneActive ? 'listening' : 'speaking-ready'));
  }
  function playNeuralAudio(event) {
    if (!event || !event.data) return;
    if (state.voiceAudio) {
      try { state.voiceAudio.pause(); } catch (_) {}
    }
    const audio = new Audio('data:' + (event.mime || 'audio/mpeg') + ';base64,' + event.data);
    state.voiceAudio = audio;
    audio.onended = finishSpeechPlayback;
    audio.onerror = () => {
      state.voiceAudio = null;
      state.pendingSpeechText = '';
      if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
      setVoiceStatus('error', 'ОШИБКА ВОСПРОИЗВЕДЕНИЯ PIPER');
      toast('Не удалось воспроизвести WAV Piper. Системный голос Windows не подменяет его.', true);
    };
    audio.play().catch(error => {
      state.voiceAudio = null;
      state.pendingSpeechText = '';
      if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
      setVoiceStatus('error', 'ОШИБКА ВОСПРОИЗВЕДЕНИЯ PIPER');
      toast('Ошибка воспроизведения Piper: ' + (error.message || 'аудио недоступно'), true);
    });
  }
  function sendVoiceCommand(command) {
    const value = String(command || '').trim();
    if (!value) return;
    if (state.busy) {
      toast('AUREL уже выполняет предыдущий запрос. Повторите команду через секунду.', true);
      setVoiceStatus('listening', voiceStatusLabel('listening'));
      return;
    }
    setVoiceStatus('working', voiceStatusLabel('working'));
    go('chat');
    sendMessage(value);
  }
  function handleRecognizedSpeech(rawText) {
    const text = String(rawText || '').toLowerCase().replace(/ё/g, 'е').replace(/\s+/g, ' ').trim();
    if (!text) return;
    const wake = text.match(/^(?:эй\s+)?(?:Aurel|(?:aurel|аурел|аурэль)|Aurel|(?:aurel|аурел|аурэль))(?=$|[\s,.:;!?—-])[\s,.:;!?—-]*(.*)$/iu);
    if (wake) {
      const command = String(wake[1] || '').trim();
      if (!command) {
        state.wakeUntil = Date.now() + 10000;
        setVoiceStatus('awake', 'СЛУШАЮ ВАС · КОМАНДА В ТЕЧЕНИЕ 10 СЕКУНД');
        return;
      }
      state.wakeUntil = 0;
      sendVoiceCommand(command);
      return;
    }
    if (state.wakeUntil > Date.now()) {
      state.wakeUntil = 0;
      sendVoiceCommand(text);
    }
  }
  function handleVoiceEvent(event) {
    if (!event) return;
    if (event.type === 'ready') {
      if (event.microphoneAvailable === false) {
        setVoiceStatus('speaking-ready', 'АВТОНОМНЫЙ ГОЛОС ГОТОВ · МИКРОФОН НЕ ПОДКЛЮЧЁН');
      } else {
        setVoiceStatus('listening', voiceStatusLabel('listening'));
      }
      return;
    }
    if (event.type === 'devices') {
      state.microphoneDevices = Array.isArray(event.devices) ? event.devices : [];
      if (state.page === 'settings') render();
      if (!state.microphoneDevices.length) {
        setVoiceStatus('error', 'МИКРОФОНЫ НЕ НАЙДЕНЫ');
        showMicrophoneDialog('Windows не обнаружила устройства записи. Подключите микрофон и проверьте настройки звука.');
      }
      return;
    }
    if (event.type === 'warning') {
      toast(event.message || 'Мало свободной оперативной памяти.', true);
      return;
    }
    if (event.type === 'status') {
      const next = event.state === 'disabled' ? 'disabled' : (event.state === 'error' || event.state === 'permission') ? 'error' : 'starting';
      setVoiceStatus(next, event.message || voiceStatusLabel(next));
      return;
    }
    if (event.type === 'recognized') {
      handleRecognizedSpeech(event.text);
      return;
    }
    if (event.type === 'audio') {
      playNeuralAudio(event);
      return;
    }
    if (event.type === 'tts_error') {
      setVoiceStatus('error', 'ОШИБКА АВТОНОМНОГО ГОЛОСА');
      state.pendingSpeechText = '';
      if (api && api.voiceSpeechFinished) api.voiceSpeechFinished().catch(() => {});
      toast(event.message || 'Piper не смог синтезировать голос. Windows SAPI не подменяет его.', true);
      return;
    }
    if (event.type === 'error') {
      setVoiceStatus('error', voiceStatusLabel('error'));
      if (event.category === 'microphone') {
        showMicrophoneDialog(event.message || 'Windows не предоставила доступ к микрофону.');
      } else {
        toast(event.message || 'Не удалось запустить голосовой модуль.', true);
      }
    }
  }

  function hideMicrophoneDialog() {
    const dialog = $('#mic-permission-dialog');
    if (dialog) dialog.remove();
  }
  function showMicrophoneDialog(errorText) {
    hideMicrophoneDialog();
    const dialog = document.createElement('div');
    dialog.id = 'mic-permission-dialog';
    dialog.className = 'mic-dialog-backdrop';
    dialog.innerHTML =
      '<section class="mic-dialog" role="dialog" aria-modal="true" aria-labelledby="mic-dialog-title">' +
        '<div class="mic-dialog-symbol">◖</div>' +
        '<div class="tag">AUREL VOICE ACCESS</div>' +
        '<h2 id="mic-dialog-title">Разрешить AUREL использовать микрофон?</h2>' +
        '<p>Микрофон работает только пока AUREL открыт и постоянное прослушивание включено. Распознавание выполняется локально на компьютере.</p>' +
        (errorText ? '<div class="mic-dialog-error">' + esc(errorText) + '</div>' : '') +
        '<div class="mic-dialog-actions">' +
          '<button type="button" class="btn primary" data-action="allow-microphone">Разрешить доступ</button>' +
          '<button type="button" class="btn ghost" data-action="open-mic-settings">Открыть разрешения Windows</button>' +
          '<button type="button" class="mic-dialog-later" data-action="dismiss-mic-dialog">Позже</button>' +
        '</div>' +
        '<small>Обычные Windows EXE-приложения используют общий переключатель «Разрешить классическим приложениям доступ к микрофону». Если доступ заблокирован, откройте настройки Windows.</small>' +
      '</section>';
    document.body.appendChild(dialog);
  }
  async function requestMicrophoneAndStart() {
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
      setVoiceStatus('error', 'НЕТ ДОСТУПА К МИКРОФОНУ');
      showMicrophoneDialog('Electron не предоставил доступ к микрофону. Перезапустите AUREL и проверьте настройки Windows.');
      return false;
    }
    setVoiceStatus('starting', 'ПРОВЕРЯЮ МИКРОФОН...');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }
      });
      const browserDevices = await navigator.mediaDevices.enumerateDevices().catch(() => []);
      const inputCount = browserDevices.filter(device => device.kind === 'audioinput').length;
      // Release Chromium's test stream before the native Windows audio helper opens the mic.
      stream.getTracks().forEach(track => track.stop());
      stream = null;

      const current = state.data.settings || {};
      if (current.voiceConsent !== true) {
        try {
          await api.grantMicrophoneConsent();
        } catch (consentError) {
          // A legacy settings-store validation error must not block the actual microphone start.
          toast('Не удалось сохранить разрешение в настройках. Пробую подключить микрофон в этой сессии.', true);
        }
        state.data.settings = { ...current, voiceConsent: true };
      }
      hideMicrophoneDialog();
      const result = await api.startVoice();
      if (!result || result.started !== true) {
        setVoiceStatus('error', 'НЕ УДАЛОСЬ ЗАПУСТИТЬ ГОЛОС');
        toast('AUREL получил разрешение, но голосовой модуль не запустился. Смотрите подробную ошибку.', true);
        return false;
      }
      if (!inputCount) toast('Список микрофонов Chromium пуст. AUREL дополнительно проверит аудиовходы Windows.', true);
      return true;
    } catch (error) {
      if (stream) stream.getTracks().forEach(track => track.stop());
      const message = error && error.name === 'NotAllowedError'
        ? 'Windows заблокировала микрофон. Включите «Разрешить классическим приложениям доступ к микрофону».'
        : error && error.name === 'NotFoundError'
          ? 'Микрофон не найден. Подключите его и проверьте Windows → Система → Звук → Ввод.'
          : error && error.name === 'NotReadableError'
            ? 'Микрофон найден, но занят другой программой или недоступен драйверу.'
            : (error && error.message) || 'Не удалось открыть микрофон.';
      setVoiceStatus('error', 'ТРЕБУЕТСЯ ДОСТУП К МИКРОФОНУ');
      showMicrophoneDialog(message);
      return false;
    }
  }
  async function initializeVoiceAccess() {
    const settings = state.data && state.data.settings ? state.data.settings : {};
    if (settings.alwaysListening === false) {
      setVoiceStatus('disabled', 'ГОЛОСОВОЙ РЕЖИМ ВЫКЛЮЧЕН');
      return;
    }
    if (settings.voiceConsent === true) {
      await requestMicrophoneAndStart();
    } else {
      setVoiceStatus('error', 'ОЖИДАЕТСЯ РАЗРЕШЕНИЕ МИКРОФОНА');
      showMicrophoneDialog('');
    }
  }
  async function refresh() {
    state.data = await api.bootstrap();
    updateCommon();
    render();
    await initializeVoiceAccess();
  }
  async function sendMessage(text) {
    const value = String(text || '').trim();
    if (!value || state.busy) return;
    state.busy = true;
    const input = $('#chat-input');
    if (input) input.value = '';
    const btn = $('#send-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Отправка...'; }
    try {
      const result = await api.sendMessage(value);
      state.data.messages = result.messages || state.data.messages || [];
      state.data.notes = result.notes || state.data.notes || [];
      state.data.tasks = result.tasks || state.data.tasks || [];
      if (result.settings) state.data.settings = result.settings;
      render();
      if (state.data.settings && state.data.settings.voiceOutput && result.answer) speak(result.answer);
      if (state.voiceState === 'working') setVoiceStatus('listening', voiceStatusLabel('listening'));
      if (result.error) toast('Запрос обработан с ошибкой. Проверьте настройки ИИ.', true);
    } catch (error) {
      const detail = String(error && error.message ? error.message : 'Не удалось связаться с ИИ-провайдером.');
      const visibleError = 'Не удалось получить ответ: ' + detail;
      if (state.data) {
        const messages = Array.isArray(state.data.messages) ? state.data.messages : [];
        state.data.messages = messages.concat([{ role: 'assistant', content: visibleError, at: new Date().toISOString() }]);
        render();
        if (state.data.settings && state.data.settings.voiceOutput) speak(visibleError);
      }
      toast(detail, true);
    } finally {
      state.busy = false;
      const input2 = $('#chat-input');
      if (input2) input2.focus();
      const btn2 = $('#send-btn');
      if (btn2) { btn2.disabled = false; btn2.textContent = 'Отправить ➤'; }
    }
  }
  async function handleAction(action, el) {
    const name = el.dataset.name;
    const id = el.dataset.id;
    if (action === 'minimize' || action === 'maximize' || action === 'close') return api.windowAction(action);
    if (action === 'open-chat') return go('chat');
    if (action === 'allow-microphone') return requestMicrophoneAndStart();
    if (action === 'open-mic-settings') return api.openMicrophoneSettings();
    if (action === 'dismiss-mic-dialog') { hideMicrophoneDialog(); setVoiceStatus('disabled', 'МИКРОФОН НЕ ПОДКЛЮЧЁН'); return; }
    if (action === 'launch') { const result = await api.launchApp(name); toast(result || 'Команда выполнена.'); return; }
    if (action === 'open-site') { await api.openSite(name); toast('Открываю сайт.'); return; }
    if (action === 'open-downloads') { await api.openDownloads(); toast('Папка загрузок открыта.'); return; }
    if (action === 'clear-chat') {
      if (!confirm('Очистить историю диалога?')) return;
      state.data.messages = await api.clearChat(); render(); toast('История диалога очищена.'); return;
    }
    if (action === 'speak') return speak(el.dataset.text || '');
    if (action === 'insert-command') {
      const input = $('#chat-input');
      if (input) { input.value = el.dataset.text || ''; input.focus(); }
      return;
    }
    if (action === 'delete-note') { state.data.notes = await api.deleteNote(id); render(); toast('Заметка удалена.'); return; }
    if (action === 'delete-task') { state.data.tasks = await api.deleteTask(id); render(); toast('Задача удалена.'); return; }
    if (action === 'refresh-system') { state.data.system = await api.getSystem(); render(); toast('Сведения о системе обновлены.'); return; }
    if (action === 'clear-api-key') {
      if (!confirm('Удалить сохранённый API-ключ?')) return;
      const s = state.data.settings;
      state.data.settings = await api.saveSettings({ ...s, apiKey: '', clearApiKey: true });
      render(); toast('API-ключ удалён.'); return;
    }
  }
  document.addEventListener('click', async event => {
    const nav = event.target.closest('[data-page]');
    if (nav && nav.dataset.page) { go(nav.dataset.page); return; }
    const action = event.target.closest('[data-action]');
    if (!action) return;
    try {
      if (action.dataset.action === 'toggle-task') {
        state.data.tasks = await api.toggleTask(action.dataset.id);
        render();
        return;
      }
      await handleAction(action.dataset.action, action);
    } catch (error) { toast(error.message || 'Не удалось выполнить действие.', true); }
  });
  document.addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.target;
    try {
      if (form.id === 'chat-form') {
        const input = $('#chat-input');
        await sendMessage(input ? input.value : '');
      } else if (form.id === 'note-form') {
        const text = new FormData(form).get('text');
        state.data.notes = await api.addNote(String(text || ''));
        render(); toast('Заметка сохранена.');
      } else if (form.id === 'task-form') {
        const text = new FormData(form).get('text');
        state.data.tasks = await api.addTask(String(text || ''));
        render(); toast('Задача добавлена.');
      } else if (form.id === 'settings-form') {
        const fd = new FormData(form);
        const previous = state.data.settings || {};
        const settings = {
          assistantName: String(fd.get('assistantName') || previous.assistantName || 'AUREL').trim().slice(0, 40),
          displayName: String(fd.get('displayName') || previous.displayName || 'Пользователь').trim().slice(0, 60),
          endpoint: String(fd.get('endpoint') || previous.endpoint || 'https://api.openai.com/v1').trim().slice(0, 500),
          model: String(fd.get('model') || previous.model || 'gpt-4o-mini').trim().slice(0, 120),
          apiKey: String(fd.get('apiKey') || ''),
          voiceOutput: fd.get('voiceOutput') === 'on',
          alwaysListening: fd.get('alwaysListening') === 'on',
          voiceConsent: state.data.settings.voiceConsent === true,
          microphoneDeviceKey: fd.get('microphoneDeviceKey') || '',
          soundEffects: fd.get('soundEffects') === 'on'
        };
        state.data.settings = await api.saveSettings(settings);
        render();
        if (settings.alwaysListening) {
          if (settings.voiceConsent) await requestMicrophoneAndStart();
          else showMicrophoneDialog('');
        } else {
          await api.stopVoice();
          setVoiceStatus('disabled', 'ГОЛОСОВОЙ РЕЖИМ ВЫКЛЮЧЕН');
        }
        toast('Настройки сохранены.');
      }
    } catch (error) { toast(error.message || 'Ошибка сохранения.', true); }
  });
  document.addEventListener('keydown', event => {
    if (event.target && event.target.id === 'chat-input' && event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      const form = $('#chat-form');
      if (form) form.requestSubmit();
    }
  });
  if (!api) {
    $('#content').innerHTML = '<div class="empty-state"><strong>Нет связи с основным процессом Electron</strong>Перезапустите приложение.</div>';
    return;
  }
  if (api.onVoiceEvent) state.voiceOff = api.onVoiceEvent(handleVoiceEvent);
  setVoiceStatus('starting', voiceStatusLabel('starting'));
  updateClock();
  setInterval(updateClock, 1000);
  refresh().catch(error => {
    $('#content').innerHTML = '<div class="empty-state"><strong>Не удалось загрузить AUREL</strong>' + esc(error.message) + '</div>';
    toast('Ошибка запуска интерфейса.', true);
  });
})();