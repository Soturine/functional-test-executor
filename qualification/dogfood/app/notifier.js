// Mock notification service (controlled external integration). Records messages in memory.
'use strict';
const http = require('http');
const PORT = Number(process.env.NOTIFY_PORT || 4320);
let messages = [];
http.createServer((req, res) => {
  if (req.method === 'POST' && req.url === '/messages') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => { try { messages.push(JSON.parse(body)); } catch { /* ignore */ } res.writeHead(201); res.end(); });
    return;
  }
  if (req.method === 'POST' && req.url === '/__reset') { messages = []; res.writeHead(200); return res.end('{}'); }
  res.writeHead(200, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(messages));
}).listen(PORT, '127.0.0.1', () => console.log(`notifier on ${PORT}`));
