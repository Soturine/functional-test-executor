// Shelfwise — a fictional library lending application used only for FTE qualification.
// Zero dependencies. All users, books and data are synthetic. Never expose outside localhost.
//
// Environment:
//   PORT            listen port (default 4310)
//   NOTIFY_URL      mock notification service base URL (optional)
//   FAULTS          comma list of deliberate defects, see FAULT_CATALOG below
//   SEED            path to a seed fixture JSON (default ./seed.json)
//   BUILD_ID        build identity exposed at /__build and in the X-Build header
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const FAULT_CATALOG = {
  'no-persist': 'add-book confirms but does not store the book',
  'dup-allowed': 'duplicate ISBN is accepted',
  'member-can-add': 'members may use the librarian-only add form',
  'compact-borrow-broken': 'compact layout borrow button does not create a loan',
  'renamed-selectors': 'non-semantic markup change: ids/classes renamed, behaviour identical',
  'no-reservations': 'reservation feature absent',
  'no-notify': 'loan does not call the notification service',
  'flaky-login-once': 'the first sign-in POST of the process lifetime returns 503',
  'add-link-missing': 'the catalog menu no longer offers "Add a book"; the /books/new address still works',
};
const FAULTS = new Set(String(process.env.FAULTS || '').split(',').map(s => s.trim()).filter(Boolean));
for (const f of FAULTS) if (!FAULT_CATALOG[f]) { console.error(`unknown fault ${f}`); process.exit(2); }
const PORT = Number(process.env.PORT || 4310);
const BUILD_ID = process.env.BUILD_ID || ('shelfwise-' + (FAULTS.size ? [...FAULTS].sort().join('+') : 'correct'));
const SEED = process.env.SEED || path.join(__dirname, 'seed.json');

let state;
let loginPosts = 0; // process lifetime, deliberately not reset by /__test/reset
function reset() {
  const seed = JSON.parse(fs.readFileSync(SEED, 'utf8'));
  state = { users: seed.users, books: seed.books.map(b => ({ ...b })), loans: [], reservations: [], sessions: {} };
}
reset();

const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const id = (name) => FAULTS.has('renamed-selectors') ? `x-${name}-v2` : name;

function page(title, body, layout) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${esc(title)} · Shelfwise</title>
<style>body{font:15px system-ui;margin:${layout === 'compact' ? '4px' : '24px'}}.compact li{display:inline-block;margin-right:8px}</style></head>
<body class="${layout}"><header><span data-build="${esc(BUILD_ID)}">Shelfwise</span></header><main>${body}</main></body></html>`;
}

function parseBody(req) {
  return new Promise((resolve) => {
    let data = '';
    req.on('data', c => { data += c; if (data.length > 1e5) req.destroy(); });
    req.on('end', () => {
      const type = req.headers['content-type'] || '';
      if (type.includes('application/json')) { try { resolve(JSON.parse(data || '{}')); } catch { resolve({}); } }
      else resolve(Object.fromEntries(new URLSearchParams(data)));
    });
  });
}

function cookies(req) {
  return Object.fromEntries(String(req.headers.cookie || '').split(';').map(s => s.trim().split('=')).filter(p => p[0]));
}

function session(req) {
  const sid = cookies(req).sid;
  return sid && state.sessions[sid] ? state.users.find(u => u.username === state.sessions[sid]) : null;
}

function layoutOf(req, url) {
  return url.searchParams.get('layout') || cookies(req).layout || 'standard';
}

function send(res, status, body, headers = {}) {
  res.writeHead(status, { 'Content-Type': 'text/html; charset=utf-8', 'X-Build': BUILD_ID, ...headers });
  res.end(body);
}

function json(res, status, value) {
  send(res, status, JSON.stringify(value), { 'Content-Type': 'application/json' });
}

function notify(message) {
  if (!process.env.NOTIFY_URL || FAULTS.has('no-notify')) return Promise.resolve();
  return new Promise((resolve) => {
    const req = http.request(process.env.NOTIFY_URL + '/messages', { method: 'POST', headers: { 'Content-Type': 'application/json' } },
      r => { r.resume(); r.on('end', resolve); });
    req.on('error', () => resolve());
    req.end(JSON.stringify(message));
  });
}

function catalog(user, layout, notice = '') {
  const items = state.books.map(b => {
    const loan = state.loans.find(l => l.isbn === b.isbn && !l.returned);
    let actions = '';
    if (user && user.role === 'member' && !loan) {
      actions += `<form method="post" action="/loans"><input type="hidden" name="isbn" value="${esc(b.isbn)}"><button id="${id('borrow-' + b.isbn)}" class="${id('borrow')}">Borrow</button></form>`;
    }
    if (user && user.role === 'member' && loan && !FAULTS.has('no-reservations')) {
      actions += `<form method="post" action="/reservations"><input type="hidden" name="isbn" value="${esc(b.isbn)}"><button class="${id('reserve')}">Reserve</button></form>`;
    }
    return `<li data-isbn="${esc(b.isbn)}" class="${id('book')}"><span class="title">${esc(b.title)}</span> — <span class="isbn">ISBN ${esc(b.isbn)}</span> <span class="status">${loan ? 'ON_LOAN' : 'AVAILABLE'}</span>${actions}</li>`;
  }).join('');
  const addLink = user && user.role === 'librarian' && !FAULTS.has('add-link-missing') ? `<a id="${id('add-book-link')}" href="/books/new">Add a book</a>` : '';
  return page('Catalog', `<h1>Catalog</h1><p role="status" id="${id('notice')}">${esc(notice)}</p>
<p>Signed in as <strong id="${id('whoami')}">${user ? esc(user.display) : 'guest'}</strong> (${user ? esc(user.role) : '-'})</p>${addLink}
<ul id="${id('books')}">${items}</ul>`, layout);
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  const user = session(req);
  const layout = layoutOf(req, url);
  const setLayout = url.searchParams.get('layout') ? { 'Set-Cookie': `layout=${layout}; Path=/; HttpOnly` } : {};
  try {
    if (url.pathname === '/__build') return json(res, 200, { build: BUILD_ID, faults: [...FAULTS].sort() });
    if (url.pathname === '/__test/reset' && req.method === 'POST') { reset(); return json(res, 200, { reset: true }); }
    if (url.pathname === '/' || url.pathname === '/login') {
      if (req.method === 'POST') {
        const body = await parseBody(req);
        loginPosts += 1;
        if (FAULTS.has('flaky-login-once') && loginPosts === 1) return send(res, 503, page('Unavailable', '<h1>Service temporarily unavailable</h1>', layout));
        const found = state.users.find(u => u.username === body.username && u.password === body.password);
        if (!found) return send(res, 401, page('Sign in', `<h1>Sign in</h1><p role="alert" id="${id('login-error')}">Invalid username or password.</p>${loginForm()}`, layout));
        const sid = crypto.randomBytes(12).toString('hex');
        state.sessions[sid] = found.username;
        return send(res, 303, '', { Location: '/catalog', 'Set-Cookie': `sid=${sid}; Path=/; HttpOnly; SameSite=Lax` });
      }
      return send(res, 200, page('Sign in', `<h1>Sign in</h1>${loginForm()}`, layout), setLayout);
    }
    if (url.pathname === '/catalog') {
      if (!user) return send(res, 303, '', { Location: '/login' });
      return send(res, 200, catalog(user, layout, url.searchParams.get('notice') || ''), setLayout);
    }
    if (url.pathname === '/books/new') {
      if (!user) return send(res, 303, '', { Location: '/login' });
      const allowed = user.role === 'librarian' || FAULTS.has('member-can-add');
      if (!allowed) return send(res, 403, page('Forbidden', `<h1>Forbidden</h1><p role="alert" id="${id('forbidden')}">Only librarians can add books.</p>`, layout));
      if (req.method === 'POST') {
        const body = await parseBody(req);
        const title = String(body.title || '').trim();
        const isbn = String(body.isbn || '').trim();
        const errors = [];
        if (!title) errors.push('Title is required.');
        if (!/^\d{13}$/.test(isbn)) errors.push('ISBN must have 13 digits.');
        if (state.books.some(b => b.isbn === isbn) && !FAULTS.has('dup-allowed')) errors.push('A book with this ISBN already exists.');
        if (errors.length) return send(res, 422, page('Add a book', `<h1>Add a book</h1><ul role="alert" id="${id('form-errors')}">${errors.map(e => `<li>${esc(e)}</li>`).join('')}</ul>${bookForm(title, isbn)}`, layout));
        if (!FAULTS.has('no-persist')) state.books.push({ title, isbn });
        return send(res, 303, '', { Location: '/catalog?notice=' + encodeURIComponent(`Added '${title}'.`) });
      }
      return send(res, 200, page('Add a book', `<h1>Add a book</h1>${bookForm('', '')}`, layout));
    }
    if (url.pathname === '/loans' && req.method === 'POST') {
      if (!user) return send(res, 303, '', { Location: '/login' });
      const body = await parseBody(req);
      const book = state.books.find(b => b.isbn === body.isbn);
      if (!book) return send(res, 404, page('Not found', '<h1>Unknown book</h1>', layout));
      if (state.loans.some(l => l.isbn === book.isbn && !l.returned)) return send(res, 409, page('Conflict', `<h1>Already on loan</h1><p role="alert">This book is already on loan.</p>`, layout));
      if (!(layout === 'compact' && FAULTS.has('compact-borrow-broken'))) {
        state.loans.push({ isbn: book.isbn, member: user.username, returned: false });
        await notify({ to: user.username, text: `Loan confirmed: ${book.title}` });
      }
      return send(res, 303, '', { Location: '/catalog?notice=' + encodeURIComponent(`Borrowed '${book.title}'.`) });
    }
    if (url.pathname === '/reservations' && req.method === 'POST') {
      if (FAULTS.has('no-reservations')) return send(res, 404, page('Not found', '<h1>Not found</h1>', layout));
      const body = await parseBody(req);
      state.reservations.push({ isbn: body.isbn, member: user && user.username });
      return send(res, 303, '', { Location: '/catalog?notice=' + encodeURIComponent('Reserved.') });
    }
    if (url.pathname === '/api/books') return json(res, 200, state.books.map(b => ({ ...b, on_loan: state.loans.some(l => l.isbn === b.isbn && !l.returned) })));
    if (url.pathname === '/api/loans') return json(res, 200, state.loans);
    return send(res, 404, page('Not found', '<h1>Not found</h1>', layout));
  } catch (err) {
    return send(res, 500, page('Error', '<h1>Internal error</h1>', layout));
  }
});

function loginForm() {
  return `<form method="post" action="/login"><label>Username <input name="username" id="${id('username')}"></label>
<label>Password <input name="password" type="password" id="${id('password')}"></label><button id="${id('sign-in')}">Sign in</button></form>`;
}

function bookForm(title, isbn) {
  return `<form method="post" action="/books/new"><label>Title <input name="title" id="${id('title')}" value="${esc(title)}"></label>
<label>ISBN <input name="isbn" id="${id('isbn')}" value="${esc(isbn)}"></label><button id="${id('save-book')}">Save book</button></form>`;
}

server.listen(PORT, '127.0.0.1', () => console.log(`shelfwise ${BUILD_ID} on http://127.0.0.1:${PORT}`));
