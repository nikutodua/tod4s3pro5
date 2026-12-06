const $ = (selector) => document.querySelector(selector);
const deviceStorageKey = 'aitod4s3_web_device_v1';
const sessionStorageKey = 'aitod4s3_web_session_v1';
const chatStoragePrefix = 'aitod4s3_web_chats_v1_';
const sidebar = $('#sidebar');
const sidebarScrim = $('#sidebarScrim');
const transcript = $('#transcript');
const welcomePanel = $('#welcomePanel');
const promptInput = $('#promptInput');
const sendButton = $('#sendButton');
const chatForm = $('#chatForm');
const authDialog = $('#authDialog');
let session = readJson(localStorage, sessionStorageKey, null);
let conversations = [];
let activeConversationId = null;
let sending = false;
let thinkingMode = false;
let authMode = 'login';
let toastTimer;

function readJson(storage, key, fallback) {
  try {
    const value = storage.getItem(key);
    return value ? JSON.parse(value) : fallback;
  } catch {
    return fallback;
  }
}

function browserDeviceId() {
  try {
    let id = localStorage.getItem(deviceStorageKey);
    if (!id) {
      const bytes = new Uint8Array(8);
      crypto.getRandomValues(bytes);
      id = [...bytes].map((value) => value.toString(16).padStart(2, '0')).join('');
      localStorage.setItem(deviceStorageKey, id);
    }
    return id;
  } catch {
    return Array.from({ length: 8 }, () => Math.floor(Math.random() * 256).toString(16).padStart(2, '0')).join('');
  }
}

function chatStorageKey(username) {
  return `${chatStoragePrefix}${String(username || '').toLowerCase()}`;
}

function loadConversations() {
  conversations = session?.username ? readJson(localStorage, chatStorageKey(session.username), []) : [];
  if (!Array.isArray(conversations)) conversations = [];
  conversations = conversations.filter((item) => item && typeof item.id === 'string' && Array.isArray(item.messages));
  activeConversationId = null;
  renderConversationList();
  renderConversation();
}

function saveConversations() {
  if (!session?.username) return;
  try {
    localStorage.setItem(chatStorageKey(session.username), JSON.stringify(conversations.slice(0, 30)));
  } catch {
    showToast('No se pudo guardar el historial en este navegador.');
  }
}

function currentConversation() {
  return conversations.find((item) => item.id === activeConversationId) || null;
}

function renderConversationList() {
  const list = $('#conversationList');
  list.replaceChildren();
  if (!conversations.length) {
    const empty = document.createElement('p');
    empty.className = 'empty-history';
    empty.textContent = 'Tus conversaciones aparecerán aquí.';
    list.append(empty);
    return;
  }
  [...conversations].slice(0, 30).forEach((conversation) => {
    const button = document.createElement('button');
    button.className = `conversation-item${conversation.id === activeConversationId ? ' active' : ''}`;
    button.type = 'button';
    button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.6-3.3A7.5 7.5 0 1 1 20 11.5Z"/></svg>';
    const title = document.createElement('span');
    title.textContent = conversation.title || 'Nueva conversación';
    button.append(title);
    button.addEventListener('click', () => {
      activeConversationId = conversation.id;
      renderConversationList();
      renderConversation();
      closeSidebar();
      promptInput.focus();
    });
    list.append(button);
  });
}

function addMessageRow(role, content, pending = false) {
  const row = document.createElement('article');
  row.className = `message-row ${role}${pending ? ' pending' : ''}`;
  const avatar = document.createElement('span');
  avatar.className = 'message-avatar';
  avatar.textContent = role === 'user' ? initials(session?.username || 'Tú') : '✳';
  avatar.setAttribute('aria-hidden', 'true');
  const body = document.createElement('div');
  body.className = 'message-content';
  if (pending) {
    body.setAttribute('aria-label', 'La IA está pensando');
    body.innerHTML = '<span class="typing-dots"><i></i><i></i><i></i></span>';
  } else {
    body.textContent = content;
  }
  row.append(avatar, body);
  transcript.append(row);
  return row;
}

function renderConversation(pending = false) {
  const conversation = currentConversation();
  const messages = conversation?.messages || [];
  const hasMessages = messages.length > 0;
  welcomePanel.hidden = hasMessages;
  transcript.hidden = !hasMessages && !pending;
  transcript.replaceChildren();
  messages.forEach((message) => addMessageRow(message.role, message.content));
  if (pending) addMessageRow('assistant', '', true);
  if (hasMessages || pending) requestAnimationFrame(() => {
    $('#chatArea').scrollTop = $('#chatArea').scrollHeight;
  });
}

function createConversation(firstMessage = '') {
  const conversation = {
    id: globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    title: firstMessage.trim().slice(0, 42) || 'Nueva conversación',
    messages: [],
    updatedAt: Date.now(),
  };
  conversations.unshift(conversation);
  conversations = conversations.slice(0, 30);
  activeConversationId = conversation.id;
  return conversation;
}

function initials(name) {
  return String(name || 'AI').trim().slice(0, 2).toUpperCase();
}

function updateAccountUi() {
  const signedIn = Boolean(session?.token && session?.username);
  $('#accountAvatar').textContent = signedIn ? initials(session.username) : 'AI';
  $('#accountName').textContent = signedIn ? session.username : 'Inicia sesión';
  $('#accountStatus').textContent = signedIn ? 'Cuenta conectada' : 'Tu asistente personal';
  $('#loginButton').textContent = signedIn ? 'Cerrar sesión' : 'Iniciar sesión';
  $('#connectionLabel').textContent = signedIn ? 'Conectado' : 'Listo';
  $('#connectionLabel').previousElementSibling.style.background = signedIn ? '#91c9a6' : '#8d79d4';
}

function showToast(message) {
  const toast = $('#toast');
  toast.textContent = message;
  toast.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove('visible'), 3600);
}

function closeSidebar() {
  sidebar.classList.remove('open');
  sidebarScrim.classList.remove('open');
}

function openAuth(mode = 'login') {
  setAuthMode(mode);
  $('#authMessage').textContent = '';
  $('#passwordInput').value = '';
  if (!authDialog.open) authDialog.showModal();
  window.setTimeout(() => $('#usernameInput').focus(), 60);
}

function setAuthMode(mode) {
  authMode = mode;
  const requesting = mode === 'register';
  $('#authEyebrow').textContent = requesting ? 'CREA TU ESPACIO' : 'BIENVENIDO';
  $('#authTitle').textContent = requesting ? 'Solicitar acceso' : 'Inicia sesión';
  $('#authDescription').textContent = requesting
    ? 'Envía una solicitud de cuenta. Podrás entrar cuando el administrador la apruebe.'
    : 'Entra a tu cuenta para continuar tus conversaciones.';
  $('#authSubmit').innerHTML = requesting ? 'Enviar solicitud <span>→</span>' : 'Entrar <span>→</span>';
  $('#passwordInput').autocomplete = requesting ? 'new-password' : 'current-password';
  $('#authSwitchText').textContent = requesting ? '¿Ya tienes una cuenta?' : '¿Aún no tienes una cuenta?';
  $('#authSwitch').textContent = requesting ? 'Iniciar sesión' : 'Solicitar acceso';
  $('#authMessage').textContent = '';
  $('#authMessage').classList.remove('success');
}

function friendlyError(code) {
  const errors = {
    invalid_credentials: 'Usuario o contraseña incorrectos.',
    invalid_username: 'El usuario debe tener entre 3 y 32 caracteres válidos.',
    invalid_password: 'La contraseña debe tener al menos 10 caracteres.',
    invalid_device: 'No se pudo identificar este navegador. Actualiza e inténtalo de nuevo.',
    invalid_platform: 'No se pudo validar este acceso web.',
    device_in_use: 'Esta cuenta ya está vinculada a otro navegador. Contacta al administrador para restablecer el acceso web.',
    account_exists: 'Ese usuario ya tiene una cuenta activa. Prueba iniciar sesión.',
    request_exists: 'Ya existe una solicitud pendiente para ese usuario.',
    login_rate_limited: 'Demasiados intentos. Espera unos minutos antes de volver a probar.',
    auth_service_unavailable: 'El servicio de cuentas no está disponible ahora. Inténtalo más tarde.',
    unauthorized: 'Tu sesión terminó. Inicia sesión de nuevo.',
    ai_rate_limited: 'Has enviado varios mensajes seguidos. Espera un momento.',
    ai_daily_limit: 'Alcanzaste el límite diario de mensajes de esta cuenta.',
    ai_fallback_unavailable: 'La IA no está disponible en este momento. Inténtalo de nuevo más tarde.',
    ai_busy: 'La IA está ocupada. Espera un instante e inténtalo otra vez.',
  };
  return errors[code] || 'No se pudo completar la solicitud. Inténtalo de nuevo.';
}

async function postJson(path, body, token = '') {
  const headers = { 'Content-Type': 'application/json' };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
    headers['X-Ai-Device-Id'] = browserDeviceId();
    headers['X-Ai-Platform'] = 'web';
  }
  const response = await fetch(path, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
    cache: 'no-store',
    credentials: 'same-origin',
  });
  const payload = await response.json().catch(() => ({}));
  return { response, payload };
}

async function handleAuth(event) {
  event.preventDefault();
  const username = $('#usernameInput').value.trim();
  const password = $('#passwordInput').value;
  const button = $('#authSubmit');
  const message = $('#authMessage');
  message.textContent = '';
  button.disabled = true;
  button.textContent = authMode === 'register' ? 'Enviando…' : 'Conectando…';
  try {
    const isRegister = authMode === 'register';
    const { response, payload } = await postJson(
      isRegister ? '/api/ai/register' : '/api/ai/login',
      { username, password, device_id: browserDeviceId(), platform: 'web' },
    );
    if (isRegister && response.status === 202 && payload.pending) {
      message.classList.add('success');
      message.textContent = 'Solicitud enviada. Espera la aprobación del administrador.';
      $('#passwordInput').value = '';
      setAuthMode('login');
      message.classList.add('success');
      message.textContent = 'Solicitud enviada. Espera la aprobación del administrador.';
      return;
    }
    if (!response.ok || !payload.ok || !payload.token) {
      message.classList.remove('success');
      message.textContent = friendlyError(payload.error);
      return;
    }
    session = { token: payload.token, username, expiresAt: payload.expires_at };
    localStorage.setItem(sessionStorageKey, JSON.stringify(session));
    authDialog.close();
    updateAccountUi();
    loadConversations();
    showToast('Sesión iniciada. ¡Empecemos!');
    promptInput.focus();
  } catch {
    message.classList.remove('success');
    message.textContent = 'No se pudo conectar con el servidor. Comprueba tu conexión.';
  } finally {
    button.disabled = false;
    button.innerHTML = authMode === 'register' ? 'Enviar solicitud <span>→</span>' : 'Entrar <span>→</span>';
  }
}

async function logout() {
  if (!session?.token) return;
  try {
    await postJson('/api/ai/logout', {}, session.token);
  } catch {
    // Se elimina el token local aunque el servidor no esté disponible.
  }
  localStorage.removeItem(sessionStorageKey);
  session = null;
  conversations = [];
  activeConversationId = null;
  renderConversationList();
  renderConversation();
  updateAccountUi();
  closeSidebar();
  showToast('Sesión cerrada.');
}

async function sendMessage(text) {
  const prompt = String(text || '').trim();
  if (!prompt || sending) return;
  if (!session?.token) {
    openAuth('login');
    showToast('Inicia sesión para conversar con la IA.');
    return;
  }
  let conversation = currentConversation();
  if (!conversation) conversation = createConversation(prompt);
  conversation.messages.push({ role: 'user', content: prompt });
  conversation.updatedAt = Date.now();
  if (conversation.messages.filter((item) => item.role === 'user').length === 1) {
    conversation.title = prompt.slice(0, 42);
  }
  saveConversations();
  renderConversationList();
  renderConversation(true);
  closeSidebar();
  sending = true;
  sendButton.disabled = true;
  $('#connectionLabel').textContent = 'Pensando…';
  try {
    const messages = conversation.messages.slice(-12);
    const { response, payload } = await postJson('/api/ai/chat', {
      messages,
      mode: thinkingMode ? 'deep' : 'fast',
      deep_thinking: thinkingMode,
    }, session.token);
    if (!response.ok || !payload.ok || typeof payload.reply !== 'string' || !payload.reply.trim()) {
      if (response.status === 401 || payload.error === 'unauthorized') {
        conversation.messages.pop();
        saveConversations();
        renderConversation();
        await logout();
        openAuth('login');
      } else {
        throw new Error(payload.error || 'ai_unavailable');
      }
      return;
    }
    conversation.messages.push({ role: 'assistant', content: payload.reply.trim() });
    conversation.updatedAt = Date.now();
    conversations.sort((a, b) => b.updatedAt - a.updatedAt);
    saveConversations();
    renderConversationList();
    renderConversation();
  } catch (error) {
    conversation.messages.pop();
    saveConversations();
    renderConversationList();
    renderConversation();
    showToast(friendlyError(error.message));
  } finally {
    sending = false;
    sendButton.disabled = !promptInput.value.trim();
    updateAccountUi();
    if (session) $('#connectionLabel').textContent = 'Conectado';
  }
}

$('#authForm').addEventListener('submit', handleAuth);
$('#authSwitch').addEventListener('click', () => setAuthMode(authMode === 'login' ? 'register' : 'login'));
$('#closeAuth').addEventListener('click', () => authDialog.close());
$('#loginButton').addEventListener('click', () => session ? logout() : openAuth('login'));
$('#accountButton').addEventListener('click', () => session ? logout() : openAuth('login'));
$('#newChatButton').addEventListener('click', () => {
  activeConversationId = null;
  renderConversationList();
  renderConversation();
  closeSidebar();
  promptInput.focus();
});
$('#menuToggle').addEventListener('click', () => {
  sidebar.classList.add('open');
  sidebarScrim.classList.add('open');
});
$('#sidebarClose').addEventListener('click', closeSidebar);
sidebarScrim.addEventListener('click', closeSidebar);
$('#thinkingToggle').addEventListener('click', (event) => {
  thinkingMode = !thinkingMode;
  event.currentTarget.setAttribute('aria-pressed', String(thinkingMode));
  event.currentTarget.title = thinkingMode ? 'Las respuestas pueden tardar un poco más' : 'Activa respuestas con más análisis';
});
$('#suggestionGrid').addEventListener('click', (event) => {
  const button = event.target.closest('[data-prompt]');
  if (!button) return;
  promptInput.value = button.dataset.prompt;
  promptInput.dispatchEvent(new Event('input', { bubbles: true }));
  promptInput.focus();
});

promptInput.addEventListener('input', () => {
  promptInput.style.height = 'auto';
  promptInput.style.height = `${Math.min(promptInput.scrollHeight, 180)}px`;
  sendButton.disabled = sending || !promptInput.value.trim();
});
promptInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});
chatForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const value = promptInput.value;
  if (!value.trim() || sending) return;
  if (!session?.token) {
    openAuth('login');
    showToast('Inicia sesión para conversar con la IA.');
    return;
  }
  promptInput.value = '';
  promptInput.style.height = 'auto';
  sendButton.disabled = true;
  await sendMessage(value);
  promptInput.focus();
});

document.addEventListener('keydown', (event) => {
  const isMac = navigator.platform.toUpperCase().includes('MAC');
  if ((isMac ? event.metaKey : event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    $('#newChatButton').click();
  }
  if (event.key === 'Escape') closeSidebar();
});

updateAccountUi();
loadConversations();
