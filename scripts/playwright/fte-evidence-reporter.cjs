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
// Privacy: see redaction.cjs. Values are removed before the file is written and before messages are cut.
// FTE_EVIDENCE_VALUES=visible (or reporter option {values: 'visible'}) keeps expected and received texts; use it
// only with synthetic data. Attachments are listed, never opened: the `privacy` block of the output says so.
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const SCHEMA = 'fte.native-evidence.v1';
const REPORTER_VERSION = '0.3.0';
const os = require('os');
const { Redactor } = require('./redaction.cjs');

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

// Where Node looks for a package: node_modules of each folder up to the root, then NODE_PATH.
function packageVersion(fromFile, name) {
  const roots = [];
  for (let dir = path.dirname(fromFile); ; dir = path.dirname(dir)) {
    roots.push(path.join(dir, 'node_modules'));
    if (path.dirname(dir) === dir) break;
  }
  roots.push(...(process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean));
  for (const root of roots) {
    const manifest = path.join(root, ...name.split('/'), 'package.json');
    try { return JSON.parse(fs.readFileSync(manifest, 'utf8')).version || 'unknown'; } catch { /* keep looking */ }
  }
  return null;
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
    this.redactor = new Redactor(options.values ? { values: options.values } : {});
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
    // On another drive there is no relative path: the absolute one would name local folders.
    return path.isAbsolute(relative) ? '<external>/' + path.basename(file) : relative.split(path.sep).join('/');
  }

  sourceLine(file, line) {
    if (!file || !line) return null;
    if (!this.sourceLines[file]) {
      try { this.sourceLines[file] = fs.readFileSync(file, 'utf8').split(/\r?\n/); } catch { this.sourceLines[file] = []; }
    }
    return (this.sourceLines[file][line - 1] || '').trim();
  }

  onBegin(config, suite) {
    this.rootDir = config.rootDir;
    // Local paths are replaced by labels in every recorded message.
    for (const [prefix, label] of [[config.rootDir, '<rootDir>'], [path.dirname(config.configFile || config.rootDir), '<configDir>'], [os.homedir(), '<home>']]) {
      if (prefix) this.redactor.addPath(prefix, label);
    }
    this.startedAt = new Date().toISOString();
    this.nonce = crypto.randomBytes(16).toString('hex');
    this.config = config;
    this.projects = config.projects.map(p => {
      let origin = null;
      try { origin = p.use && p.use.baseURL ? new URL(p.use.baseURL).origin : null; } catch { origin = null; }
      return { name: this.redactor.name(p.name), browser_name: (p.use && p.use.browserName) || null, channel: (p.use && p.use.channel) || null, base_url_origin: origin,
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
    this.redactor.observe(step.title);
  }

  onStepEnd(test, result, step) {
    const attempt = this.attemptFor(test, result);
    const loc = step.location || null;
    const record = {
      seq: this.stepIds.get(step) || 0,
      parent_seq: step.parent ? (this.stepIds.get(step.parent) || null) : null,
      title: step.title,
      category: step.category,
      file: loc ? this.rel(loc.file) : null,
      line: loc ? loc.line : null,
      duration_ms: step.duration,
      annotations: (step.annotations || []).map(a => a.type),
      error: step.error ? { message: step.error.message || step.error.value || 'error' } : null,
    };
    if (step.category === 'expect' && loc) record.source = this.sourceLine(loc.file, loc.line);
    attempt.steps.push(record);
  }

  onError(error) { this.globalErrors.push(error.message || error.value || 'error'); }

  // Raw text stays in memory until the end: a value typed in one step is removed from all of them.
  cleanStep(step) {
    if (step.category === 'test.step' || step.category === 'expect') this.typedInNames(step.title, step.file, step.line);
    const clean = { ...step, title: this.redactor.name(step.title), error: step.error ? { message: this.redactor.message(step.error.message) } : null };
    if ('source' in step) clean.source = this.redactor.source(step.source);
    return clean;
  }

  typedInNames(title, file, line) {
    if (this.redactor.hasTyped(title)) this.typedNames.push({ file, line });
  }

  onEnd(result) {
    this.typedNames = [];
    const name = text => this.redactor.name(text), message = text => this.redactor.message(text);
    let attachmentCount = 0;
    const tests = new Map();
    for (const { test, result: r, steps } of this.attempts.values()) {
      if (!tests.has(test.id)) {
        const titlePath = test.titlePath().filter(Boolean);
        this.typedInNames(test.title, this.rel(test.location && test.location.file), test.location ? test.location.line : null);
        tests.set(test.id, {
          test_id: test.id,
          file: this.rel(test.location && test.location.file),
          title: name(test.title),
          title_path: titlePath.map(name),
          project: test.parent && test.parent.project() ? name(test.parent.project().name) : null,
          expected_status: test.expectedStatus,
          outcome: test.outcome(),
          annotations: (test.annotations || []).map(a => ({ type: a.type, description: name(a.description || '') })),
          attempts: [],
        });
      }
      steps.sort((a, b) => a.seq - b.seq);
      tests.get(test.id).attempts.push({
        retry: r.retry,
        status: r.status,
        duration_ms: r.duration,
        start_time: r.startTime ? new Date(r.startTime).toISOString() : null,
        errors: (r.errors || []).map(e => message(e.message || e.value || 'error')),
        annotations: (r.annotations || []).map(a => ({ type: a.type, description: name(a.description || '') })),
        attachments: (r.attachments || []).map(a => ({ name: name(a.name), content_type: a.contentType,
                                                        path: a.path ? name(this.rel(a.path)) : null })),
        steps: steps.map(step => this.cleanStep(step)),
      });
      attachmentCount += (r.attachments || []).length;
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
      global_errors: this.globalErrors.map(message),
      privacy: {
        assertion_values: this.redactor.showValues ? 'VISIBLE' : 'SHAPE_ONLY',
        attachments_not_scanned: attachmentCount,
        typed_values_in_titles: this.typedNames,
      },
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
module.exports.redact = text => new Redactor({ environment: {} }).message(text);
module.exports.destinations = destinations;
module.exports.dependencyClosure = dependencyClosure;
