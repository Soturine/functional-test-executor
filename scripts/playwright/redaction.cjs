// What the evidence reporter may write down. Used by fte-evidence-reporter.cjs before anything is saved.
//
// Two layers. Patterns: credentials in URLs, headers, JSON and form fields. Known values: everything the test typed
// and the credentials in this process environment, removed wherever they show up again.
// Assertion values are reduced to their shape unless the run asks for them (FTE_EVIDENCE_VALUES=visible, for
// synthetic data): numbers, booleans and element states stay, because they are the diagnosis; texts do not.
//
// This is not complete secret detection. Screenshots, videos, traces, HAR files, storageState and the raw output of
// other reporters are never opened here.
'use strict';

const MAX_MESSAGE = 2000;
const HIDDEN = '<redacted>';
const CREDENTIAL = '[\\w-]*(?:token|secret|password|passwd|senha|api[_-]?key|private[_-]?key|cookie|session|authorization|credential|signature)[\\w-]*';
const ENVIRONMENT_CREDENTIAL = /(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY|CREDENTIAL)/i;
const TYPED_TITLE = /^(Fill|Type|Insert|Press sequentially) "([\s\S]*)"/;
// Request and response headers whose value describes the exchange, not the person or the session.
const PLAIN_HEADERS = new Set(['accept', 'accept-encoding', 'accept-language', 'allow', 'cache-control', 'connection',
  'content-encoding', 'content-length', 'content-type', 'date', 'server', 'transfer-encoding', 'user-agent', 'vary']);
const LOG_LINE = String.raw`(?=\n\s*(?:-\s|\d+ × )|\s*$)`;
const LABEL = /^((?:Expected|Received)(?: [a-z][a-z ]*)?:)([^\S\n]*)([\s\S]*)$/;
const NEXT_LABEL = /^(?:(?:Expected|Received)(?: [a-z][a-z ]*)?:|Locator:|Timeout:|Call log:|Error:|- Expected\b)/;
const STATE = 'visible|hidden|enabled|disabled|editable|readonly|readOnly|checked|unchecked|indeterminate|focused|inactive|attached|detached|empty|notEmpty|in viewport|outside viewport|success|failure';
const PLAIN_VALUE = new RegExp(
  `^(?:not )?(?:[<>]=? ?)?(?:-?\\d+(?:\\.\\d+)?|"\\d{1,3}"|true|false|null|undefined|NaN|-?Infinity|${STATE}|<element\\(s\\) not found>|<no response>)$`);

function patterns(text) {
  return text
    .replace(/\u001b\[[0-9;]*m/g, '')
    .replace(/\r\n/g, '\n')
    .replace(/\b([a-z][a-z0-9+.-]*:\/\/)[^\s/@"'`]+@/gi, `$1${HIDDEN}@`)
    .replace(/(Bearer|Basic)\s+[A-Za-z0-9._~+\/=-]+/g, `$1 ${HIDDEN}`)
    // Header lines of a request log ("    - name: value").
    .replace(/^(\s*-\s+)([A-Za-z0-9-]+)(:[^\S\n]+)\S.*$/gm,
             (line, dash, name, colon) => (PLAIN_HEADERS.has(name.toLowerCase()) ? line : `${dash}${name}${colon}${HIDDEN}`))
    .replace(/\b((?:set-)?cookie|(?:proxy-)?authorization|x-api-key)(\s*:\s*)(?!<redacted>|(?:Bearer|Basic) <redacted>)\S.*$/gim, `$1$2${HIDDEN}`)
    // "password": "...", 'token': 123, password: '...'
    .replace(new RegExp(`((["'])${CREDENTIAL}\\2\\s*:\\s*)(?:"(?:\\\\[\\s\\S]|[^"\\\\])*"|'(?:\\\\[\\s\\S]|[^'\\\\])*'|[^\\s,}\\]]+)`, 'gi'),
             `$1"${HIDDEN}"`)
    .replace(new RegExp(`\\b(${CREDENTIAL}\\s*:\\s*)(?:"(?:\\\\[\\s\\S]|[^"\\\\])*"|'(?:\\\\[\\s\\S]|[^'\\\\])*')`, 'gi'), `$1"${HIDDEN}"`)
    .replace(/([?&#][^=\s&#"'<>]+=)[^&\s#"'<>]+/g, `$1${HIDDEN}`)
    .replace(new RegExp(`\\b(${CREDENTIAL}=)[^&\\s"'<>]+`, 'gi'), `$1${HIDDEN}`)
    // What the test typed: Playwright puts it in the step title and in the call log. The reporter cannot tell a
    // password from a search term, so every typed value is dropped.
    .replace(/^(Fill|Type|Insert|Press sequentially) "[\s\S]*"/, `$1 "${HIDDEN}"`)
    .replace(/^Press "[^\s"]"/, `Press "${HIDDEN}"`)
    .replace(/\b(fill|type|insertText|pressSequentially)\("[\s\S]*?(?:"\)[^\S\n]*(?=\n\s*(?:- (?:attempting|waiting|element|scrolling|performing|retrying|done|locator)|\d+ × )|\n?$|\n\n)|$(?![\s\S]))/g,
             `$1("${HIDDEN}")`)
    .replace(/\b(fill|type|insertText|pressSequentially)\("(?!<redacted>)[^\n]*"\)/g, `$1("${HIDDEN}")`);
}

function shape(value) {
  const text = value.trim();
  if (!text || PLAIN_VALUE.test(text)) return value;
  const quoted = /^"([\s\S]*)"$/.exec(text);
  if (quoted) return `"<text: ${quoted[1].length} chars>"`;
  if (/^\/[\s\S]*\/[a-z]*$/.test(text)) return '/<pattern>/';
  if (text.startsWith('[')) return '[<list>]';
  if (text.startsWith('{')) return '{<object>}';
  return '<value>';
}

function element(html) {
  const open = /^<([a-zA-Z][\w-]*)((?:\s+[^\s=>/]+(?:="[^"]*")?)*)/.exec(html);
  if (!open) return '<element>';
  const names = [...open[2].matchAll(/([^\s=>/"]+)(?:="([^"]*)")?/g)]
    .map(([, name, value]) => (name === 'type' && /^[a-z-]+$/.test(value || '') ? `type="${value}"` : name));
  return `<${[open[1], ...names].join(' ')}>`;
}

function diffLine(line) {
  const [, sign, indent, key, body] = /^([-+ ]?)(\s*)("[^"]*": )?([\s\S]*)$/.exec(line);
  const bare = body.replace(/,$/, '');
  const structural = /^(?:[A-Z]\w* )?[\[{][\]}]?$|^[\]}]$/.test(bare);
  return !bare || structural || PLAIN_VALUE.test(bare) ? line : `${sign}${indent}${key || ''}<text>`;
}

// Assertion messages: expected and received values, the object diff and the page content in the call log.
function assertionValues(text) {
  const [message, ...logs] = text.split(/^(?=Call log:)/m);
  const out = [];
  const lines = message.split('\n');
  for (let i = 0; i < lines.length; i += 1) {
    if (/^- Expected\s+- \d+/.test(lines[i])) {
      out.push(lines[i]);
      while (i + 1 < lines.length) { i += 1; out.push(/^\+ Received\s+\+ \d+/.test(lines[i]) ? lines[i] : diffLine(lines[i])); }
      break;
    }
    if (!LABEL.test(lines[i])) { out.push(lines[i]); continue; }
    const block = [lines[i]];
    while (i + 1 < lines.length && !NEXT_LABEL.test(lines[i + 1])) { i += 1; block.push(lines[i]); }
    let tail = '';
    while (block.length > 1 && !block[block.length - 1].trim()) { block.pop(); tail += '\n'; }
    const [, label, gap, value] = LABEL.exec(block.join('\n'));
    out.push(label + gap + shape(value) + tail);
  }
  const log = logs.join('')
    .replace(new RegExp(`(unexpected value )("[\\s\\S]*?")${LOG_LINE}`, 'g'), (_, lead, value) => lead + shape(value))
    .replace(new RegExp(`(resolved to )(<[\\s\\S]*?)${LOG_LINE}`, 'g'), (_, lead, html) => lead + element(html))
    .replace(/(Response text:)[\s\S]*$/, `$1 ${HIDDEN}`);
  return (out.join('\n') + (logs.length ? `\n${log}` : ''))
    .replace(/\n{2,}(?=Call log:)/, '\n\n')
    .replace(/^(\s*\d+\) )(<.*)$/gm, (_, lead, html) => lead + element(html));
}

// An assertion's source line is kept for one purpose: to show whether it checks anything real. Text literals are
// replaced one for one (equal texts stay equal); assertion ids and locators stay readable.
function sourceShape(line) {
  const known = new Map();
  const label = value => { if (!known.has(value)) known.set(value, `<text ${known.size + 1}>`); return known.get(value); };
  const shaped = line.replace(/((?:getBy\w+|locator|frameLocator)\(\s*|\bname:\s*)?(?:(["'`])((?:\\.|(?!\2).)*)(\2|$)|(?<=[(,]\s*)\/(?![/*])(?:\\.|[^/\\])+\/[a-z]*)/g,
    (whole, lead, quote, value) => {
      if (!quote) return '/<pattern>/';
      if (lead) return whole;
      const id = /^\s*\[A[\w.-]+\]/.exec(value);
      if (id) return `${quote}${id[0]}${quote}`;
      return value ? `${lead || ''}${quote}${label(value)}${quote}` : whole;
    });
  return patterns(shaped).slice(0, 400);
}

class Redactor {
  constructor({ environment = process.env, values = process.env.FTE_EVIDENCE_VALUES } = {}) {
    this.showValues = values === 'visible';
    this.paths = [];
    this.typed = new Set();
    this.compiled = new Map();
    this.credentials = Object.entries(environment)
      .filter(([name, value]) => ENVIRONMENT_CREDENTIAL.test(name) && value && value.length >= 6).map(([, value]) => value);
  }

  addPath(prefix, label) {
    // Raw, forward-slash and JSON-escaped spellings; longest first so the most specific label wins.
    for (const variant of new Set([prefix, prefix.split('\\').join('/'), prefix.split('\\').join('\\\\')])) this.paths.push([variant, label]);
    this.paths.sort((a, b) => b[0].length - a[0].length);
  }

  observe(title) {
    const match = TYPED_TITLE.exec(String(title || ''));
    if (!match) return;
    // One- to three-character values ("2", "ab") occur everywhere; removing them would destroy the evidence.
    for (const value of [match[2], ...match[2].split(/\r?\n/)]) if (value.trim().length >= 4) this.typed.add(value.trim());
  }

  // One expression for all known values, rebuilt only when a new one was typed.
  known(kind) {
    const values = kind === 'typed' ? [...this.typed] : kind === 'credentials' ? this.credentials : [...this.credentials, ...this.typed];
    const cached = this.compiled.get(kind);
    if (cached && cached.size === values.length) return cached.pattern;
    const spellings = new Set();
    for (const value of values) {
      for (const spelling of [value, JSON.stringify(value).slice(1, -1), encodeURIComponent(value.toWellFormed ? value.toWellFormed() : value)]) spellings.add(spelling);
    }
    // A typed word is not removed from inside a longer word.
    const word = char => /[\p{L}\p{N}_]/u.test(char || '');
    const parts = [...spellings].sort((a, b) => b.length - a.length).map(value => {
      const chars = [...value];
      return (word(chars[0]) ? '(?<![\\p{L}\\p{N}_])' : '') + value.replace(/[\\^$.*+?()[\]{}|\/]/g, '\\$&')
        + (word(chars[chars.length - 1]) ? '(?![\\p{L}\\p{N}_])' : '');
    });
    const pattern = parts.length ? new RegExp(parts.join('|'), 'gu') : null;
    this.compiled.set(kind, { size: values.length, pattern });
    return pattern;
  }

  without(text, kind) {
    const pattern = this.known(kind);
    return pattern ? text.replace(pattern, HIDDEN) : text;
  }

  local(text) {
    let out = String(text ?? '');
    for (const [prefix, label] of this.paths) out = out.split(prefix).join(label);
    return out;
  }

  // Names a binding matches (test and step titles, projects, actors, files): only credentials are removed, because a
  // typed word such as a product name is often part of the title.
  name(text) {
    return patterns(this.without(this.local(text), 'credentials')).slice(0, MAX_MESSAGE);
  }

  message(text) {
    // Shapes first: a removed value must not hide where the quoted text ends. Truncation is always the last step.
    let out = this.local(text).replace(/\u001b\[[0-9;]*m/g, '').replace(/\r\n/g, '\n');
    if (!this.showValues) out = assertionValues(out);
    out = patterns(out);
    return this.without(out, 'all').slice(0, MAX_MESSAGE);
  }

  source(line) { return line === null || line === undefined ? null : sourceShape(this.without(line, 'credentials')); }

  hasTyped(text) { return this.without(String(text || ''), 'typed') !== String(text || ''); }
}

module.exports = { Redactor, patterns, assertionValues, sourceShape, MAX_MESSAGE };
