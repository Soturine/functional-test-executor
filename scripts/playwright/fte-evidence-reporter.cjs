// FTE native evidence reporter for Playwright Test (schema fte.native-evidence.v1).
//
// Records what the native runner actually executed: every attempt, every step with its category
// (hook, fixture, test.step, expect, pw:api), parent, location, error and skip annotations, plus
// the source line of each expect call and the SHA-256 of each executed spec file. It observes the
// run; it does not decide functional verdicts. Use beside Playwright's own reporters:
//
//   npx playwright test --reporter=list,json,<skill>/scripts/playwright/fte-evidence-reporter.cjs
//   FTE_EVIDENCE_FILE=.fte/native/evidence.json   (or reporter option {outputFile})
//
// Privacy: paths are stored relative to the config rootDir; URL query values, bearer tokens and
// ANSI codes are removed from messages. This is pattern redaction, not complete secret detection.
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const SCHEMA = 'fte.native-evidence.v1';
const REPORTER_VERSION = '0.3.0';
const MAX_MESSAGE = 2000;

const os = require('os');
const LOCAL_PREFIXES = [];

function redact(text) {
  let value = String(text || '');
  for (const [prefix, label] of LOCAL_PREFIXES) value = value.split(prefix).join(label);
  return value
    .replace(/\u001b\[[0-9;]*m/g, '')
    .replace(/(Bearer|Basic)\s+[A-Za-z0-9._~+\/=-]+/g, '$1 <redacted>')
    // header lines of request call logs ("  - name: value") whose name looks like a credential; step titles are kept
    .replace(/^(\s*-\s+[A-Za-z0-9-]*(?:auth|token|secret|api-?key|cookie|session|password|passwd|signature)[A-Za-z0-9-]*\s*:\s*).+$/gim,
             '$1<redacted>')
    // JSON-looking fields with credential names
    .replace(/("[A-Za-z0-9_-]*(?:token|secret|password|passwd|api_?key|apikey|cookie|session)[A-Za-z0-9_-]*"\s*:\s*)"[^"]*"/gi,
             '$1"<redacted>"')
    .replace(/([?&][^=\s&#"']+=)[^&\s#"']+/g, '$1<redacted>')
    // What the test typed: Playwright puts it in the step title (`Fill "value"`) and in the call log (`fill("value")`).
    // The reporter cannot tell a password from a search term, so every typed value is dropped.
    .replace(/^(Fill|Type|Insert|Press sequentially) ".*"/s, '$1 "<redacted>"')
    // A value may span lines, so the first form runs to the `")` that closes a log line; the second covers one mid-line.
    .replace(/\b(fill|type|insertText|pressSequentially)\("[\s\S]*?"\)[^\S\n]*$/gm, '$1("<redacted>")')
    .replace(/\b(fill|type|insertText|pressSequentially)\(".*"\)/g, '$1("<redacted>")')
    .slice(0, MAX_MESSAGE);
}

// Static signals in executed spec files that need explicit semantic review. Route interception
// is not a reporter step in Playwright 1.64, so it can only be observed in source. Helper modules
// imported by a spec are not scanned: that limitation is reported, not hidden.
const SOURCE_SIGNALS = [
  ['NETWORK_INTERCEPTION', /\.(route|routeFromHAR|routeWebSocket|fulfill)\s*\(/],
  ['CONDITIONAL_SKIP', /\btest\.(skip|fixme)\s*\(|\.step\.skip\s*\(/],
  ['ERROR_SWALLOWING_CONSTRUCT', /\bcatch\s*(\(|\{)|\.catch\s*\(/],
];

// Absolute destinations written in executed source: only the origin is kept (user info and paths dropped), so the
// runtime can compare them with the destinations the binding declares. URLs built at run time are not seen.
const DESTINATION = /\b(https?|wss?):\/\/([^\s'"`\/?#]+)/gi;

function destinations(text, line) {
  const found = [];
  for (const match of text.matchAll(DESTINATION)) {
    const authority = match[2];
    const host = authority.includes('@') ? authority.slice(authority.lastIndexOf('@') + 1) : authority;
    found.push({ kind: 'ABSOLUTE_DESTINATION', line, origin: `${match[1].toLowerCase()}://${host.toLowerCase()}` });
    if (authority.includes('@')) found.push({ kind: 'URL_CREDENTIALS', line });
  }
  return found;
}

function scanSource(file) {
  let lines = [];
  try { lines = fs.readFileSync(file, 'utf8').split(/\r?\n/); } catch { return []; }
  const found = [];
  lines.forEach((text, index) => {
    for (const [kind, pattern] of SOURCE_SIGNALS) if (pattern.test(text)) found.push({ kind, line: index + 1 });
    found.push(...destinations(text, index + 1));
  });
  return found;
}

function sha256File(file) {
  try { return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'); } catch { return null; }
}

// Dependency closure of a spec, for the automation fingerprint an inherited review is bound to. Static and
// conservative: relative imports are followed transitively (cycles visited once); packages are recorded by
// installed version; Node built-ins are ignored; a non-literal require()/import() or an import that cannot be
// resolved makes the closure incomplete, and FTE then refuses to inherit a review for that spec.
const IMPORTS = [
  /\brequire\s*\(\s*(['"])([^'"\n]+)\1\s*\)/g,
  /\bimport\s*\(\s*(['"])([^'"\n]+)\1\s*\)/g,
  /\bimport\s+(?:[\w*{}\s,$]+?\s+from\s+)?(['"])([^'"\n]+)\1/g,
  /\bexport\s+(?:\*|\{[^}]*\})(?:\s+as\s+\w+)?\s+from\s+(['"])([^'"\n]+)\1/g,
];
const DYNAMIC = /\b(?:require|import)\s*\(\s*(?!['"][^'"\n]*['"]\s*\))/g;
const EXTENSIONS = ['.js', '.cjs', '.mjs', '.ts', '.cts', '.mts', '.tsx', '.jsx', '.json'];
const BUILTINS = new Set(require('module').builtinModules);

function resolveRelative(fromFile, specifier) {
  const base = path.resolve(path.dirname(fromFile), specifier);
  const candidates = [base, ...EXTENSIONS.map(e => base + e), ...EXTENSIONS.map(e => path.join(base, 'index' + e))];
  if (/\.(m|c)?js$/.test(base)) candidates.push(base.replace(/\.(m|c)?js$/, '.ts'), base.replace(/\.(m|c)?js$/, '.tsx'));
  return candidates.find(c => { try { return fs.statSync(c).isFile(); } catch { return false; } }) || null;
}

function packageVersion(fromFile, name) {
  let dir = path.dirname(fromFile);
  for (;;) {
    const manifest = path.join(dir, 'node_modules', ...name.split('/'), 'package.json');
    try { return JSON.parse(fs.readFileSync(manifest, 'utf8')).version || 'unknown'; } catch { /* keep walking up */ }
    const parent = path.dirname(dir);
    if (parent === dir) return null;
    dir = parent;
  }
}

function dependencyClosure(entries, rel, extra = {}) {
  const files = {}, packages = {}, unresolved = [];
  const queue = entries.filter(Boolean).map(f => path.resolve(f));
  const seen = new Set();
  while (queue.length) {
    const file = queue.shift();
    if (seen.has(file)) continue;
    seen.add(file);
    files[rel(file)] = sha256File(file);
    if (file.endsWith('.json')) continue;
    let text = '';
    try { text = fs.readFileSync(file, 'utf8'); } catch { unresolved.push({ from: rel(file), specifier: null, reason: 'UNREADABLE' }); continue; }
    if (DYNAMIC.test(text)) unresolved.push({ from: rel(file), specifier: null, reason: 'DYNAMIC_IMPORT' });
    DYNAMIC.lastIndex = 0;
    for (const pattern of IMPORTS) {
      pattern.lastIndex = 0;
      for (const match of text.matchAll(pattern)) {
        const specifier = match[2];
        if (specifier.startsWith('.') || path.isAbsolute(specifier)) {
          const target = resolveRelative(file, specifier);
          if (target) queue.push(target);
          else unresolved.push({ from: rel(file), specifier, reason: 'NOT_FOUND' });
          continue;
        }
        const bare = specifier.replace(/^node:/, '');
        if (specifier.startsWith('node:') || BUILTINS.has(bare.split('/')[0])) continue;
        const name = bare.startsWith('@') ? bare.split('/').slice(0, 2).join('/') : bare.split('/')[0];
        const version = packageVersion(file, name);
        if (version) packages[name] = version;
        else unresolved.push({ from: rel(file), specifier, reason: 'PACKAGE_NOT_FOUND' });
      }
    }
  }
  const lines = [...Object.entries(files).map(([f, h]) => `file:${f}:${h}`),
                 ...Object.entries(packages).map(([n, v]) => `package:${n}@${v}`),
                 ...Object.entries(extra).map(([k, v]) => `${k}:${v}`),
                 ...unresolved.map(u => `unresolved:${u.from}:${u.specifier}:${u.reason}`)].sort();
  return { fingerprint: crypto.createHash('sha256').update(lines.join('\n')).digest('hex'),
           complete: unresolved.length === 0, files, packages, unresolved };
}

class FteEvidenceReporter {
  constructor(options = {}) {
    this.outputFile = options.outputFile || process.env.FTE_EVIDENCE_FILE || 'fte-evidence.json';
    this.seq = 0;
    this.stepIds = new WeakMap();
    this.attempts = new Map();
    this.sources = {};
    this.signals = {};
    this.sourceLines = {};
    this.globalErrors = [];
  }

  rel(file) {
    if (!file) return null;
    const relative = path.relative(this.rootDir, file);
    return relative.split(path.sep).join('/');
  }

  sourceLine(file, line) {
    if (!file || !line) return null;
    if (!this.sourceLines[file]) {
      try { this.sourceLines[file] = fs.readFileSync(file, 'utf8').split(/\r?\n/); } catch { this.sourceLines[file] = []; }
    }
    return (this.sourceLines[file][line - 1] || '').trim().slice(0, 400);
  }

  onBegin(config, suite) {
    this.rootDir = config.rootDir;
    // Local paths are replaced by labels in every recorded message.
    for (const [prefix, label] of [[config.rootDir, '<rootDir>'], [path.dirname(config.configFile || config.rootDir), '<configDir>'], [os.homedir(), '<home>']]) {
      if (!prefix) continue;
      // Raw, forward-slash and JSON-escaped spellings; longest first so the most specific label wins.
      for (const variant of new Set([prefix, prefix.split(path.sep).join('/'), prefix.split('\\').join('\\\\')])) {
        LOCAL_PREFIXES.push([variant, label]);
      }
      LOCAL_PREFIXES.sort((a, b) => b[0].length - a[0].length);
    }
    this.startedAt = new Date().toISOString();
    this.nonce = crypto.randomBytes(16).toString('hex');
    this.config = config;
    this.projects = config.projects.map(p => {
      let origin = null;
      try { origin = p.use && p.use.baseURL ? new URL(p.use.baseURL).origin : null; } catch { origin = null; }
      return { name: p.name, browser_name: (p.use && p.use.browserName) || null, channel: (p.use && p.use.channel) || null, base_url_origin: origin,
               retries: p.retries, repeat_each: p.repeatEach };
    });
    this.total = suite.allTests().length;
  }

  attemptFor(test, result) {
    const key = test.id + '#' + result.retry;
    if (!this.attempts.has(key)) {
      this.attempts.set(key, { test, result, steps: [] });
      const file = test.location && test.location.file;
      if (file && !(this.rel(file) in this.sources)) {
        this.sources[this.rel(file)] = sha256File(file);
        this.signals[this.rel(file)] = scanSource(file);
      }
    }
    return this.attempts.get(key);
  }

  onTestBegin(test, result) { this.attemptFor(test, result); }

  onStepBegin(test, result, step) {
    this.seq += 1;
    this.stepIds.set(step, this.seq);
  }

  onStepEnd(test, result, step) {
    const attempt = this.attemptFor(test, result);
    const loc = step.location || null;
    const record = {
      seq: this.stepIds.get(step) || 0,
      parent_seq: step.parent ? (this.stepIds.get(step.parent) || null) : null,
      title: redact(step.title),
      category: step.category,
      file: loc ? this.rel(loc.file) : null,
      line: loc ? loc.line : null,
      duration_ms: step.duration,
      annotations: (step.annotations || []).map(a => a.type),
      error: step.error ? { message: redact(step.error.message || step.error.value || 'error') } : null,
    };
    if (step.category === 'expect' && loc) record.source = this.sourceLine(loc.file, loc.line);
    attempt.steps.push(record);
  }

  onError(error) { this.globalErrors.push(redact(error.message || error.value || 'error')); }

  onEnd(result) {
    const tests = new Map();
    for (const { test, result: r, steps } of this.attempts.values()) {
      if (!tests.has(test.id)) {
        const titlePath = test.titlePath().filter(Boolean);
        tests.set(test.id, {
          test_id: test.id,
          file: this.rel(test.location && test.location.file),
          title: test.title,
          title_path: titlePath,
          project: test.parent && test.parent.project() ? test.parent.project().name : null,
          expected_status: test.expectedStatus,
          outcome: test.outcome(),
          annotations: (test.annotations || []).map(a => ({ type: a.type, description: redact(a.description || '') })),
          attempts: [],
        });
      }
      steps.sort((a, b) => a.seq - b.seq);
      tests.get(test.id).attempts.push({
        retry: r.retry,
        status: r.status,
        duration_ms: r.duration,
        start_time: r.startTime ? new Date(r.startTime).toISOString() : null,
        errors: (r.errors || []).map(e => redact(e.message || e.value || 'error')),
        annotations: (r.annotations || []).map(a => ({ type: a.type, description: redact(a.description || '') })),
        attachments: (r.attachments || []).map(a => ({ name: a.name, content_type: a.contentType,
                                                        path: a.path ? this.rel(a.path) : null })),
        steps,
      });
    }
    for (const t of tests.values()) t.attempts.sort((a, b) => a.retry - b.retry);
    const document = {
      schema: SCHEMA,
      reporter_version: REPORTER_VERSION,
      playwright_version: this.config ? this.config.version : null,
      run_nonce: this.nonce,
      started_at: this.startedAt,
      ended_at: new Date().toISOString(),
      run_status: result.status,
      projects: this.projects,
      sources: this.sources,
      // the spec, its transitive local imports, the runner config and its imports, packages, runner version
      dependencies: Object.fromEntries(Object.keys(this.sources).map(spec => [spec, dependencyClosure(
        [path.resolve(this.rootDir, spec), this.config && this.config.configFile], f => this.rel(f),
        { playwright: this.config ? this.config.version : null })])),
      source_signals: this.signals,
      global_errors: this.globalErrors,
      selected_tests: this.total,
      tests: [...tests.values()],
    };
    const out = path.resolve(this.outputFile);
    fs.mkdirSync(path.dirname(out), { recursive: true });
    const tmp = out + '.' + process.pid + '.tmp';
    fs.writeFileSync(tmp, JSON.stringify(document, null, 2));
    fs.renameSync(tmp, out);
  }

  printsToStdio() { return false; }
}

module.exports = FteEvidenceReporter;
module.exports.redact = redact;
module.exports.destinations = destinations;
module.exports.dependencyClosure = dependencyClosure;
