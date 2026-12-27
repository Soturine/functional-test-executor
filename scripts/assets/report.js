(() => {
  const root = document.documentElement, $ = (q, n = document) => n.querySelector(q), $$ = (q, n = document) => [...n.querySelectorAll(q)];
  const strings = JSON.parse($('#strings').textContent), codes = ['en', 'pt-BR', 'es'];
  const store = { get: k => { try { return localStorage.getItem('fte-' + k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem('fte-' + k, v); } catch { /* private window */ } } };
  let lang = 0, status = '', group = '';
  root.classList.add('js');
  $$('.tools,.find').forEach(n => { n.hidden = false; });
  const text = (key, args = []) => strings[key][lang].replace(/\{(\d)\}/g, (_, n) => args[n]);
  const tests = $$('.t'), blocks = $$('.track a');
  blocks.forEach((b, i) => { b.style.animationDelay = Math.min(i * 45, 900) + 'ms'; });

  function apply() {
    const words = $('#q').value.toLocaleLowerCase().normalize('NFD').replace(/\p{M}/gu, '').split(/\s+/).filter(Boolean);
    let shown = 0;
    tests.forEach((t, i) => {
      const name = $('.name', t).textContent.toLocaleLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
      const on = (!status || t.dataset.s === status) && (!group || t.dataset.g.split(' ').includes(group)) && words.every(w => name.includes(w));
      t.hidden = !on; blocks[i].classList.toggle('dim', !on); shown += on;
    });
    $$('[data-f]').forEach(b => b.setAttribute('aria-pressed', b.dataset.f === status));
    $('#empty').hidden = shown > 0;
    $('#clear').hidden = !(status || group || words.length);
    $('#shown').textContent = text('shown', [shown, tests.length]);
  }
  function translate() {
    root.lang = codes[lang];
    $$('[data-t]').forEach(n => { n.textContent = text(n.dataset.t, JSON.parse(n.dataset.a || '[]')); });
    $$('[data-tp]').forEach(n => { n.placeholder = text(n.dataset.tp); });
    blocks.forEach((b, i) => { b.title = $('strong', tests[i]).textContent + ': ' + text('s_' + tests[i].dataset.s); });
    document.title = text('title');
    apply();
  }
  function open(id) {
    const t = document.getElementById(id);
    if (!t || !t.classList.contains('t')) return;
    if (t.hidden) { status = group = ''; $('#q').value = ''; apply(); }
    $('details', t).open = true;
    t.classList.remove('hit'); void t.offsetWidth; t.classList.add('hit');
    t.scrollIntoView({ block: 'center' });
    $('summary', t).focus({ preventScroll: true });
  }
  const saved = store.get('lang'), wanted = (navigator.language || 'en').slice(0, 2);
  lang = saved !== null && codes[saved] ? +saved : Math.max(0, ['en', 'pt', 'es'].indexOf(wanted));
  $('#lang').value = lang;
  $('#lang').addEventListener('change', e => { lang = +e.target.value; store.set('lang', lang); translate(); });
  const theme = store.get('theme') || '';
  const paint = v => { if (v) root.dataset.theme = v; else delete root.dataset.theme; };
  $('#theme').value = theme; paint(theme);
  $('#theme').addEventListener('change', e => { store.set('theme', e.target.value); paint(e.target.value); });
  $('#q').addEventListener('input', apply);
  $('#clear').addEventListener('click', () => { status = group = ''; $('#q').value = ''; apply(); $('#q').focus(); });
  $$('[data-f]').forEach(b => b.addEventListener('click', () => { status = status === b.dataset.f ? '' : b.dataset.f; group = ''; apply(); }));
  $$('button[data-g]').forEach(b => b.addEventListener('click', () => { group = b.dataset.g; status = ''; apply(); $('#results').scrollIntoView(); $('#results').focus({ preventScroll: true }); }));
  blocks.forEach(b => b.addEventListener('click', e => { e.preventDefault(); history.replaceState(null, '', b.hash); open(b.hash.slice(1)); }));
  addEventListener('beforeprint', () => $$('.t>details').forEach(d => { d.open = true; }));
  translate();
  if (location.hash) open(location.hash.slice(1));
})();
