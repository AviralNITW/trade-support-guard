let thread = null;
let busy = false;
const chat = document.querySelector('#chat');
const events = document.querySelector('#events');
const approval = document.querySelector('#approval');
const caseId = document.querySelector('#caseId');
const input = document.querySelector('#question');
const send = document.querySelector('#send');

function scrollChat() { chat.scrollTop = chat.scrollHeight; }

function renderMarkdown(text) {
  const esc = String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const html = esc
    .replace(/^\s*[*-]\s+/gm, '• ')
    .replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>')
    .replace(/__(.+?)__/g, '<strong>$1</strong>')
    .replace(/`([^`\n]+?)`/g, '<code>$1</code>')
    .replace(/(^|[^*])\*([^\s*][^*\n]*?)\*(?!\*)/g, '$1<em>$2</em>');
  return { __html: html };
}

function bubble(text, cls) {
  const row = document.createElement('div');
  row.className = 'msg ' + (cls === 'user' ? 'user' : 'ai') + (cls === 'error' ? ' error' : '');
  const avatar = document.createElement('div');
  avatar.className = 'avatar';
  avatar.textContent = cls === 'user' ? 'You' : (cls === 'error' ? '!' : 'S');
  const body = document.createElement('div');
  body.className = 'body';
  if (cls === 'user') body.textContent = text;
  else body.innerHTML = renderMarkdown(text).__html;
  row.append(avatar, body);
  chat.append(row);
  scrollChat();
  return row;
}

function typing() {
  const row = document.createElement('div');
  row.className = 'msg ai';
  row.innerHTML = '<div class="avatar">S</div><div class="body"><span class="typing"><i></i><i></i><i></i></span></div>';
  chat.append(row);
  scrollChat();
  return row;
}

async function post(url, data) {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof j.detail === 'string' ? j.detail : 'Request failed');
  return j;
}

async function refresh() {
  if (!thread) return;
  try {
    const r = await fetch('/api/events/' + encodeURIComponent(thread));
    const rows = await r.json();
    events.replaceChildren();
    if (!rows.length) {
      const p = document.createElement('p');
      p.className = 'empty';
      p.textContent = 'No events for this case yet.';
      events.append(p);
      return;
    }
    rows.forEach(x => {
      const d = document.createElement('div');
      d.className = 'event k-' + x.kind;
      const b = document.createElement('b');
      b.textContent = x.kind;
      const s = document.createElement('small');
      const detail = x.detail && typeof x.detail === 'object'
        ? Object.entries(x.detail).map(([k, v]) => k + ': ' + (typeof v === 'object' ? JSON.stringify(v) : v)).join('\n')
        : String(x.detail);
      s.textContent = detail;
      d.append(b, s);
      events.append(d);
    });
    events.scrollTop = events.scrollHeight;
  } catch (e) { /* trace is best-effort */ }
}

function render(x) {
  thread = x.thread_id;
  caseId.textContent = 'case ' + String(thread).slice(0, 8);
  if (x.status === 'approval_required') {
    approval.classList.remove('hidden');
    document.querySelector('#approvalText').textContent =
      'Order ' + x.approval.order_id + ' · $' + x.approval.amount + ' · ' + x.approval.reason;
    bubble('This refund needs a human reviewer. Use the approval card below.', 'ai');
  } else {
    approval.classList.add('hidden');
    bubble(x.answer, 'ai');
  }
  refresh();
}

function setBusy(v) {
  busy = v;
  send.disabled = v;
  input.disabled = v;
}

document.querySelector('#form').addEventListener('submit', async e => {
  e.preventDefault();
  if (busy) return;
  const q = input.value.trim();
  if (!q) return;
  input.value = '';
  bubble(q, 'user');
  const t = typing();
  setBusy(true);
  try {
    const data = await post('/api/chat', { question: q, thread_id: thread });
    t.remove();
    render(data);
  } catch (err) {
    t.remove();
    bubble(err.message, 'error');
    refresh();
  } finally {
    setBusy(false);
    input.focus();
  }
});

async function decide(approved) {
  if (busy) return;
  setBusy(true);
  try {
    const r = await fetch('/api/approve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ thread_id: thread, approved }),
    });
    const data = await r.json();
    if (!r.ok) throw Error(data.detail || 'Approval failed');
    render(data);
  } catch (err) {
    bubble(err.message, 'error');
  } finally {
    setBusy(false);
  }
}

document.querySelector('#yes').onclick = () => decide(true);
document.querySelector('#no').onclick = () => decide(false);

document.querySelector('#chips').addEventListener('click', e => {
  const b = e.target.closest('button[data-q]');
  if (!b || busy) return;
  input.value = b.dataset.q;
  document.querySelector('#form').requestSubmit();
});

document.querySelector('#new').onclick = () => {
  if (busy) return;
  thread = null;
  approval.classList.add('hidden');
  chat.replaceChildren();
  caseId.textContent = 'new case';
  events.innerHTML = '<p class="empty">Agent events will appear here.</p>';
  bubble('New case started. Ask about an order, a policy, or a refund.', 'ai');
  input.focus();
};
