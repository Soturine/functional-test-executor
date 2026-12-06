// Appointly — fictional clinic appointment booking app, held out from FTE development.
// Zero dependencies, synthetic data, localhost only. FAULTS: double-booking, cancel-noop.
'use strict';
const http = require('http');
const crypto = require('crypto');

const FAULTS = new Set(String(process.env.FAULTS || '').split(',').filter(Boolean));
for (const f of FAULTS) if (!['double-booking', 'cancel-noop'].includes(f)) { console.error('unknown fault', f); process.exit(2); }
const PORT = Number(process.env.PORT || 4410);
const BUILD = 'appointly-' + (FAULTS.size ? [...FAULTS].sort().join('+') : 'correct');
const USERS = { 'rec.dana': ['synthetic-rec', 'receptionist', 'Dana (reception)'], 'pat.eli': ['synthetic-eli', 'patient', 'Eli (patient)'],
                'pat.fay': ['synthetic-fay', 'patient', 'Fay (patient)'] };
let slots, sessions;
function reset() {
  slots = [{ time: '09:00', patient: null }, { time: '10:00', patient: 'pat.eli' }, { time: '11:00', patient: null }];
  sessions = {};
}
reset();
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const page = (title, body) => `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${esc(title)}</title></head><body><main>${body}</main></body></html>`;
const who = req => { const m = /sid=([a-f0-9]+)/.exec(req.headers.cookie || ''); return m && sessions[m[1]]; };
const body = req => new Promise(r => { let d = ''; req.on('data', c => d += c); req.on('end', () => r(req.headers['content-type'] === 'application/json' ? JSON.parse(d || '{}') : Object.fromEntries(new URLSearchParams(d)))); });
const send = (res, code, html, headers = {}) => { res.writeHead(code, { 'Content-Type': 'text/html; charset=utf-8', ...headers }); res.end(html); };
const json = (res, code, v) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(v)); };

function schedule(user, notice) {
  const rows = slots.map(s => {
    let action = '';
    if (!s.patient && user && USERS[user][1] === 'patient') action = `<form method="post" action="/book"><input type="hidden" name="time" value="${s.time}"><button>Book ${s.time}</button></form>`;
    if (s.patient && user && USERS[user][1] === 'receptionist') action = `<form method="post" action="/cancel"><input type="hidden" name="time" value="${s.time}"><button>Cancel ${s.time}</button></form>`;
    const state = s.patient ? (s.patient === user ? 'BOOKED (you)' : 'BOOKED') : 'AVAILABLE';
    return `<tr><th scope="row">${s.time}</th><td>${state}</td><td>${action}</td></tr>`;
  }).join('');
  return page('Schedule', `<h1>Schedule</h1><p role="status">${esc(notice || '')}</p><p>Signed in: <b>${user ? esc(USERS[user][2]) : 'nobody'}</b></p><table><tbody>${rows}</tbody></table>`);
}

http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  const user = who(req);
  if (url.pathname === '/__build') return json(res, 200, { build: BUILD });
  if (url.pathname === '/__test/reset' && req.method === 'POST') { reset(); return json(res, 200, {}); }
  if (url.pathname === '/signin') {
    if (req.method === 'POST') {
      const b = await body(req);
      if (!USERS[b.user] || USERS[b.user][0] !== b.secret) return send(res, 401, page('Sign in', '<p role="alert">Unknown user or secret.</p>'));
      const sid = crypto.randomBytes(8).toString('hex'); sessions[sid] = b.user;
      return send(res, 303, '', { Location: '/schedule', 'Set-Cookie': `sid=${sid}; Path=/` });
    }
    return send(res, 200, page('Sign in', '<h1>Sign in</h1><form method="post"><label>User <input name="user"></label><label>Secret <input name="secret" type="password"></label><button>Enter</button></form>'));
  }
  if (url.pathname === '/schedule') return user ? send(res, 200, schedule(user, url.searchParams.get('n'))) : send(res, 303, '', { Location: '/signin' });
  if (url.pathname === '/book' && req.method === 'POST') {
    const b = await body(req);
    const slot = slots.find(s => s.time === b.time);
    if (!user || !slot) return json(res, 400, { error: 'bad request' });
    if (slot.patient && !FAULTS.has('double-booking')) {
      if (req.headers['content-type'] === 'application/json') return json(res, 409, { error: 'This slot is no longer available.' });
      return send(res, 409, page('Conflict', '<p role="alert">This slot is no longer available.</p>'));
    }
    slot.patient = user;
    if (req.headers['content-type'] === 'application/json') return json(res, 201, { booked: slot.time });
    return send(res, 303, '', { Location: '/schedule?n=' + encodeURIComponent(`Booked ${slot.time}.`) });
  }
  if (url.pathname === '/cancel' && req.method === 'POST') {
    const b = await body(req);
    const slot = slots.find(s => s.time === b.time);
    if (!user || USERS[user][1] !== 'receptionist' || !slot) return json(res, 403, { error: 'forbidden' });
    if (!FAULTS.has('cancel-noop')) slot.patient = null;
    return send(res, 303, '', { Location: '/schedule?n=' + encodeURIComponent(`Cancelled ${slot.time}.`) });
  }
  if (url.pathname === '/api/slots') return json(res, 200, slots);
  send(res, 404, page('Not found', '<h1>Not found</h1>'));
}).listen(PORT, '127.0.0.1', () => console.log('appointly', BUILD, PORT));
