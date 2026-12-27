(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var app = $("app"), typed = $("typed"), save = $("save"), books = $("books"), play = $("play"), steps = Array.from($("steps").children);
  var title = "[[The Lighthouse||O Farol]]", calm = matchMedia("(prefers-reduced-motion: reduce)").matches, turn = 0, played = false;

  function value(name) { return document.querySelector("input[name=" + name + "]:checked").value; }
  function wait(ms) { return new Promise(function (done) { setTimeout(done, calm ? 0 : ms); }); }
  function list(last) {
    books.textContent = "";
    ["[[The Paper Garden||O Jardim de Papel]]", "[[Tides||Marés]]"].forEach(function (name) { books.appendChild(document.createElement("li")).textContent = name; });
    if (!last) return;
    var item = books.appendChild(document.createElement("li"));
    item.className = last;
    item.textContent = last === "gone" ? "[[The new book is gone||O livro novo sumiu]]" : title;
  }
  function verdict(box, kind, word, why) {
    if (kind) box.dataset.is = kind; else delete box.dataset.is;
    box.querySelector("strong").textContent = word;
    var p = box.querySelector("p");
    if (p) p.textContent = why || "";
  }
  function reset() {
    turn += 1;
    typed.textContent = "";
    app.classList.remove("loading");
    list();
    steps.forEach(function (s) { s.classList.remove("on"); });
    verdict($("runner"), "", "…");
    verdict($("fte"), "", "…");
    play.disabled = false;
  }
  async function run() {
    reset();
    var mine = turn, build = value("build"), check = value("check"), stale = function () { return mine !== turn; };
    play.disabled = true;
    steps[0].classList.add("on");
    for (var i = 1; i <= title.length; i++) { typed.textContent = title.slice(0, i); await wait(55); if (stale()) return; }
    save.classList.add("press"); await wait(220); save.classList.remove("press");
    if (stale()) return;
    typed.textContent = ""; list("new");
    await wait(900); if (stale()) return;
    steps[1].classList.add("on"); app.classList.add("loading");
    await wait(1000); if (stale()) return;
    app.classList.remove("loading"); list(build === "works" ? "new" : "gone");
    await wait(700); if (stale()) return;
    if (check === "real") steps[2].classList.add("on");
    var failed = check === "real" && build === "loses";
    verdict($("runner"), failed ? "bad" : "ok", failed ? "[[Failed||Falhou]]" : "[[Passed||Passou]]");
    await wait(900); if (stale()) return;
    if (check === "click") verdict($("fte"), "doubt", "[[Not confirmed||Não confirmado]]", "[[Nothing looked at the list after the reload. The third step has no proof.||Ninguém olhou a lista depois de recarregar. O terceiro passo está sem prova.]]");
    else if (failed) verdict($("fte"), "bad", "[[Problem found||Problema encontrado]]", "[[Step 3: the book was saved on the screen but is not there after the reload.||Passo 3: o livro apareceu na tela, mas não está lá depois de recarregar.]]");
    else verdict($("fte"), "ok", "[[Passed, with proof||Passou, com prova]]", "[[The book was seen in the list after the reload, and the review agreed.||O livro foi visto na lista depois de recarregar, e a revisão concordou.]]");
    play.disabled = false;
    play.textContent = "[[Run again||Executar de novo]]";
  }
  play.addEventListener("click", function () { played = true; run(); });
  document.querySelectorAll(".choice input").forEach(function (input) { input.addEventListener("change", function () { played = true; run(); }); });

  reset();
  setTimeout(function () { if (!played) run(); }, 700);
})();
