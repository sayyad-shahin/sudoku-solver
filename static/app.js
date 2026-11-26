(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const RATES = [2, 5, 15, 40, 100, 250, 700, 2000, 6000];            // animation steps per second
  const state = { puzzle: Array(81).fill(0), shown: Array(81).fill(0), anim: null, serverBad: [] };
  const cells = [];

  // ---- units, used to highlight mistakes while typing ----------------------
  const UNITS = [];
  for (let k = 0; k < 9; k++) {
    UNITS.push([...Array(9)].map((_, i) => k * 9 + i), [...Array(9)].map((_, i) => i * 9 + k));
    UNITS.push([...Array(9)].map((_, i) => (Math.floor(k / 3) * 3 + Math.floor(i / 3)) * 9 + (k % 3) * 3 + (i % 3)));
  }
  function conflicts(grid) {
    const bad = new Set();
    UNITS.forEach((u) => {
      const seen = {};
      u.forEach((i) => { if (grid[i]) (seen[grid[i]] = seen[grid[i]] || []).push(i); });
      Object.values(seen).forEach((l) => { if (l.length > 1) l.forEach((i) => bad.add(i)); });
    });
    return bad;
  }

  // ---- helpers ---------------------------------------------------------------
  const puzzleText = () => state.puzzle.join("");
  function say(text, kind) { const m = $("message"); m.textContent = text; m.className = "message" + (kind ? " " + kind : ""); }
  async function api(url, body) {
    const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "Request failed");
    return d;
  }
  function setBusy(b) { ["solveBtn", "vizBtn", "cmpBtn", "genBtn", "checkBtn"].forEach((id) => { $(id).disabled = b; }); }

  // ---- board -----------------------------------------------------------------
  function buildBoard() {
    const board = $("board");
    for (let i = 0; i < 81; i++) {
      const r = Math.floor(i / 9), c = i % 9;
      const el = document.createElement("input");
      el.className = "cell" + (c % 3 === 2 && c < 8 ? " br" : "") + (r % 3 === 2 && r < 8 ? " bb" : "");
      el.setAttribute("inputmode", "numeric");
      el.setAttribute("autocomplete", "off");
      el.setAttribute("aria-label", `Row ${r + 1}, column ${c + 1}`);
      el.addEventListener("focus", () => el.select());
      el.addEventListener("click", () => el.select());
      el.addEventListener("input", () => {
        const ch = el.value.slice(-1);
        setCell(i, /[1-9]/.test(ch) ? +ch : 0);
      });
      el.addEventListener("keydown", (e) => {
        const move = { ArrowUp: -9, ArrowDown: 9, ArrowLeft: -1, ArrowRight: 1 }[e.key];
        if (move !== undefined) {
          const n = i + move;
          const wraps = (e.key === "ArrowLeft" && c === 0) || (e.key === "ArrowRight" && c === 8);
          if (n >= 0 && n < 81 && !wraps) { e.preventDefault(); cells[n].focus(); }
        } else if (e.key === "Backspace" || e.key === "Delete" || e.key === " " || e.key === "0") {
          e.preventDefault(); setCell(i, 0);
        }
      });
      board.appendChild(el);
      cells.push(el);
    }
  }

  function render() {
    const bad = conflicts(state.shown);
    state.serverBad.forEach((i) => bad.add(i));
    cells.forEach((el, i) => {
      const v = state.shown[i];
      el.value = v ? String(v) : "";
      el.classList.toggle("given", state.puzzle[i] !== 0);
      el.classList.toggle("bad", bad.has(i));
    });
    $("text").value = puzzleText();
  }

  function resetShown() { state.shown = state.puzzle.slice(); state.serverBad = []; }

  function setCell(i, v) {
    stopAnim();
    state.puzzle[i] = v;
    resetShown();
    render();
    say("");
  }

  function loadPuzzle(text) {
    const clean = [...text].filter((ch) => !" \t\r\n|+-_".includes(ch));
    if (clean.length !== 81 || clean.some((ch) => !/[0-9.]/.test(ch))) {
      say("A puzzle needs exactly 81 characters: digits 1-9, and 0 or . for empty cells.", "err");
      return false;
    }
    stopAnim();
    state.puzzle = clean.map((ch) => (ch === "." ? 0 : +ch));
    resetShown(); render(); clearStats(); $("compareBox").classList.add("hidden");
    return true;
  }

  // ---- statistics --------------------------------------------------------------
  const STATUS = { solved: "Solved", no_solution: "No solution", timeout: "Too slow", not_found: "Gave up" };
  function showStats(r) {
    $("sStatus").textContent = STATUS[r.status] || r.status;
    $("sTime").textContent = r.time_ms >= 1000 ? (r.time_ms / 1000).toFixed(2) + " s" : r.time_ms.toFixed(1) + " ms";
    $("sNodes").textContent = r.nodes.toLocaleString();
    $("sBack").textContent = r.backtracks.toLocaleString();
  }
  function clearStats() { ["sStatus", "sTime", "sNodes", "sBack"].forEach((id) => { $(id).textContent = "-"; }); }

  function finish(r) {
    const name = $("algo").selectedOptions[0].textContent;
    if (r.solved) {
      state.shown = r.solution.split("").map(Number);
      render();
      say(`Solved with ${name} in ${r.time_ms >= 1000 ? (r.time_ms / 1000).toFixed(2) + " s" : r.time_ms.toFixed(1) + " ms"}.`, "ok");
    } else if (r.status === "timeout") say(`${name} ran out of time on this puzzle. Try a smarter algorithm such as Dancing Links.`, "err");
    else if (r.status === "no_solution") say("This puzzle has no solution.", "err");
    else say("Simulated annealing did not find a solution this time. It is not guaranteed to. Try again or pick a complete algorithm.", "err");
  }

  // ---- solve and animate ----------------------------------------------------------
  async function solve(trace) {
    stopAnim(); resetShown(); render();
    if (conflicts(state.puzzle).size) { say("The puzzle breaks the rules: a digit repeats in a row, column or box.", "err"); return; }
    setBusy(true); say("Solving...");
    try {
      const r = await api("/api/solve", { puzzle: puzzleText(), algorithm: $("algo").value, trace, time_limit: 5 });
      showStats(r);
      if (trace && r.events.length) animate(r); else finish(r);
    } catch (e) { say(e.message, "err"); } finally { setBusy(false); }
  }

  function animate(r) {
    resetShown(); render();
    const ev = r.events;
    const a = state.anim = { i: 0, paused: false, acc: 0, timer: null, r };
    $("playback").classList.remove("hidden");
    $("pauseBtn").textContent = "Pause";
    say(`Watching ${$("algo").selectedOptions[0].textContent}...`);
    a.timer = setInterval(() => {
      if (a.paused) return;
      const rate = RATES[$("speed").value - 1];
      a.acc += rate * 0.03;
      const n = Math.floor(a.acc);
      if (n < 1) return;
      a.acc -= n;
      const end = Math.min(ev.length, a.i + n);
      for (; a.i < end; a.i++) {
        const [cell, digit] = ev[a.i];
        state.shown[cell] = digit;
        if (n <= 8) { const el = cells[cell]; el.classList.remove("place", "clear"); void el.offsetWidth; el.classList.add(digit ? "place" : "clear"); }
      }
      render();
      $("progress").textContent = `Step ${a.i.toLocaleString()} / ${ev.length.toLocaleString()}`;
      if (a.i >= ev.length) endAnim();
    }, 30);
  }

  function endAnim() {
    const a = state.anim; if (!a) return;
    clearInterval(a.timer); state.anim = null;
    $("playback").classList.add("hidden");
    finish(a.r);
    if (a.r.truncated) say($("message").textContent + " (The animation shows the first 40,000 steps.)", "ok");
  }
  function stopAnim() { if (state.anim) { clearInterval(state.anim.timer); state.anim = null; $("playback").classList.add("hidden"); } }

  // ---- compare ------------------------------------------------------------------------
  async function compare() {
    stopAnim();
    if (conflicts(state.puzzle).size) { say("The puzzle breaks the rules: a digit repeats in a row, column or box.", "err"); return; }
    setBusy(true); say("Running every algorithm (up to 2 seconds each)...");
    try {
      const list = await api("/api/compare", { puzzle: puzzleText() });
      const solvedTimes = list.filter((r) => r.solved).map((r) => r.time_ms);
      const max = Math.max(1, ...solvedTimes), body = $("cmpRows");
      body.innerHTML = "";
      list.forEach((r) => {
        const tr = document.createElement("tr");
        const nameTd = document.createElement("td");
        nameTd.textContent = r.name;
        if (r.solved) { const bar = document.createElement("div"); bar.className = "bar"; bar.style.width = Math.max(2, 100 * Math.log10(1 + r.time_ms) / Math.log10(1 + max)) + "%"; nameTd.appendChild(bar); }
        const tag = document.createElement("td"), t = document.createElement("span");
        t.className = "tag " + (r.solved ? "solved" : "fail"); t.textContent = STATUS[r.status] || r.status; tag.appendChild(t);
        const time = document.createElement("td"); time.className = "num"; time.textContent = r.time_ms >= 1000 ? (r.time_ms / 1000).toFixed(2) + " s" : r.time_ms.toFixed(1) + " ms";
        const nodes = document.createElement("td"); nodes.className = "num"; nodes.textContent = r.nodes.toLocaleString();
        tr.append(nameTd, tag, time, nodes); body.appendChild(tr);
      });
      $("compareBox").classList.remove("hidden");
      const best = list.filter((r) => r.solved).sort((a, b) => a.time_ms - b.time_ms)[0];
      if (best) { state.shown = best.solution.split("").map(Number); render(); say(`Fastest: ${best.name} (${best.time_ms.toFixed(1)} ms). Bars use a log scale.`, "ok"); }
      else say("No algorithm solved this puzzle. It may have no solution.", "err");
    } catch (e) { say(e.message, "err"); } finally { setBusy(false); }
  }

  // ---- other buttons ----------------------------------------------------------------------
  async function check() {
    if (!state.puzzle.some(Boolean)) { say("The board is empty. Any valid grid is a solution!", "ok"); return; }
    setBusy(true);
    try {
      const r = await api("/api/validate", { puzzle: puzzleText() });
      state.serverBad = r.conflicts; render();
      say(`${r.clues} clues. ${r.message}`, r.solutions === 1 ? "ok" : "err");
    } catch (e) { say(e.message, "err"); } finally { setBusy(false); }
  }
  async function generate() {
    setBusy(true); say("Generating a puzzle...");
    try {
      const r = await api("/api/generate", { level: $("level").value });
      loadPuzzle(r.puzzle); $("sample").value = "";
      say(`New ${r.level} puzzle with ${r.clues} clues and exactly one solution.`, "ok");
    } catch (e) { say(e.message, "err"); } finally { setBusy(false); }
  }

  function updateAlgoText(algos) {
    const a = algos.find((x) => x.key === $("algo").value);
    $("algoDesc").textContent = a ? a.description : "";
  }
  function updateSpeed() { $("speedVal").textContent = RATES[$("speed").value - 1].toLocaleString() + " steps/s"; }

  async function init() {
    buildBoard(); render(); updateSpeed();
    const [algos, samples] = await Promise.all([api("/api/algorithms"), api("/api/samples")]);
    algos.forEach((a) => { const o = document.createElement("option"); o.value = a.key; o.textContent = a.name; $("algo").appendChild(o); });
    $("algo").value = "propagation"; updateAlgoText(algos);
    $("algo").addEventListener("change", () => updateAlgoText(algos));
    samples.forEach((s) => { const o = document.createElement("option"); o.value = s.puzzle; o.textContent = `${s.name} (${s.clues} clues)`; o.title = s.description; $("sample").appendChild(o); });
    $("sample").addEventListener("change", () => {
      if (!$("sample").value) return;
      const s = samples.find((x) => x.puzzle === $("sample").value);
      if (loadPuzzle($("sample").value)) say(s.description);
    });
    $("solveBtn").addEventListener("click", () => solve(false));
    $("vizBtn").addEventListener("click", () => solve(true));
    $("cmpBtn").addEventListener("click", compare);
    $("genBtn").addEventListener("click", generate);
    $("checkBtn").addEventListener("click", check);
    $("clearBtn").addEventListener("click", () => { loadPuzzle("0".repeat(81)); $("sample").value = ""; say("Board cleared."); });
    $("loadBtn").addEventListener("click", () => { if (loadPuzzle($("text").value)) say("Puzzle loaded."); });
    $("text").addEventListener("keydown", (e) => { if (e.key === "Enter") $("loadBtn").click(); });
    $("copyBtn").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(puzzleText()); say("Puzzle text copied.", "ok"); }
      catch (_) { $("text").select(); say("Press Ctrl+C to copy the selected text."); }
    });
    $("pauseBtn").addEventListener("click", () => { if (state.anim) { state.anim.paused = !state.anim.paused; $("pauseBtn").textContent = state.anim.paused ? "Resume" : "Pause"; } });
    $("skipBtn").addEventListener("click", () => { const a = state.anim; if (a) endAnim(); });
    $("speed").addEventListener("input", updateSpeed);
    loadPuzzle(samples[0].puzzle); $("sample").selectedIndex = 1; say(samples[0].description);
  }
  init().catch((e) => say("Could not load the page data: " + e.message, "err"));
})();
