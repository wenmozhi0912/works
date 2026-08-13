from __future__ import annotations

import argparse
from pathlib import Path


PALETTES_JSON = r'''
[
  {"code":"01","name":"\u51b0\u5ddd\u84dd","colors":["#EAF2F7","#C7DCE9","#99BDD2","#6598B7","#356D91"],"mode":"sequential"},
  {"code":"02","name":"\u6df1\u6d77\u84dd","colors":["#E4F2F5","#B5D8E2","#7EB9CC","#418EAA","#17627F"],"mode":"sequential"},
  {"code":"03","name":"\u51b0\u9752\u8272","colors":["#E8F6F3","#BDE6DF","#83CEC3","#45AB9F","#1F7D75"],"mode":"sequential"},
  {"code":"04","name":"\u68ee\u6797\u7eff","colors":["#ECF3E7","#C9DDC0","#9BC593","#66A96A","#3D7E4B"],"mode":"sequential"},
  {"code":"05","name":"\u82d4\u85d3\u6a44\u6984","colors":["#F2F1DF","#D9D7AE","#B8BA79","#8F984E","#65702F"],"mode":"sequential"},
  {"code":"06","name":"\u9f20\u5c3e\u8349\u7eff","colors":["#EFF4EE","#D3E1D2","#AAC5AA","#7E9F80","#547458"],"mode":"sequential"},
  {"code":"07","name":"\u9ec4\u7eff\u8272","colors":["#F6F4D8","#E2E5A7","#C4D176","#95B252","#5E8B3D"],"mode":"sequential"},
  {"code":"08","name":"\u6c99\u91d1\u8272","colors":["#FBF3DF","#EEDDB2","#DCC47D","#BE9A4B","#8D6B27"],"mode":"sequential"},
  {"code":"09","name":"\u6696\u6a59\u8272","colors":["#FCEDE2","#F5CFB3","#EAA87C","#D97A52","#AE4932"],"mode":"sequential"},
  {"code":"10","name":"\u73ca\u745a\u7ea2","colors":["#F8E9E9","#EFC2C0","#DF908D","#C85D5C","#97363D"],"mode":"sequential"},
  {"code":"11","name":"\u73ab\u7470\u6d0b\u7ea2","colors":["#F7EAF0","#E9C3D4","#D493B4","#B65F91","#853B6D"],"mode":"sequential"},
  {"code":"12","name":"\u7d2b\u7f57\u5170","colors":["#F0EDF7","#D7CDE9","#B4A3D3","#8875B5","#5D4A8C"],"mode":"sequential"},
  {"code":"13","name":"\u77f3\u677f\u84dd","colors":["#EDF0F5","#CDD5E3","#A2B0CA","#7489AD","#49648A"],"mode":"sequential"},
  {"code":"14","name":"\u571f\u58e4\u68d5","colors":["#F3ECE5","#DFCBBB","#BEA184","#947357","#674A37"],"mode":"sequential"},
  {"code":"15","name":"\u4e2d\u6027\u7070","colors":["#F3F3F3","#D7D7D7","#B0B0B0","#7C7C7C","#444444"],"mode":"sequential"},
  {"code":"16","name":"\u84dd\u7ea2\u53d1\u6563","colors":["#3D6F9F","#8EB3D1","#F2F0EB","#E3A19A","#B74B49"],"mode":"diverging"},
  {"code":"17","name":"\u9752\u6a59\u53d1\u6563","colors":["#2F8580","#8BC0B9","#F3F0E7","#E7B276","#C46A3B"],"mode":"diverging"},
  {"code":"18","name":"\u7eff\u7d2b\u53d1\u6563","colors":["#3E8457","#9AC0A3","#F3F0EB","#B49BC5","#79558F"],"mode":"diverging"},
  {"code":"19","name":"\u7d2b\u91d1\u53d1\u6563","colors":["#66518F","#AA9BC1","#F3F0E7","#E1C76B","#AA7C24"],"mode":"diverging"},
  {"code":"20","name":"\u84dd\u7eff\u9ec4\u591a\u8272","colors":["#3B4F78","#4D7E9B","#61A49C","#A1BE68","#DFC85E"],"mode":"diverging"}
]
'''.strip()


HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fig. 2 \u8272\u5f69\u7f16\u8f91\u5668</title>
  <style>
    :root {
      color-scheme: light;
      font-family: Arial, "Microsoft YaHei", sans-serif;
      background: #eceff1;
      color: #202528;
      letter-spacing: 0;
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; height: 100%; overflow: hidden; }
    button, input { font: inherit; letter-spacing: 0; }
    button { color: inherit; }
    .app { height: 100%; display: grid; grid-template-columns: 390px minmax(0, 1fr); }
    .sidebar {
      min-height: 0;
      display: flex;
      flex-direction: column;
      background: #f8f9f9;
      border-right: 1px solid #cfd5d8;
    }
    .sidebar-header { padding: 18px 18px 14px; border-bottom: 1px solid #d9dee0; }
    h1 { margin: 0; font-size: 20px; line-height: 1.25; font-weight: 700; }
    .scope { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 12px; color: #5e696e; }
    .scope-mark { width: 8px; height: 8px; border-radius: 50%; background: #45ab9f; box-shadow: 0 0 0 3px #dff1ed; }
    .current { padding: 14px 18px 16px; border-bottom: 1px solid #d9dee0; }
    .section-title { margin: 0 0 10px; font-size: 12px; font-weight: 700; color: #586267; text-transform: uppercase; }
    .current-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 7px; }
    .color-control { min-width: 0; text-align: center; }
    .color-picker-wrap { position: relative; display: block; width: 42px; height: 42px; margin: 0 auto 6px; }
    .color-picker-wrap::after { content: ""; position: absolute; inset: 0; border: 1px solid rgba(20,30,35,.22); border-radius: 50%; pointer-events: none; }
    .color-picker { width: 42px; height: 42px; padding: 0; border: 0; border-radius: 50%; overflow: hidden; background: transparent; cursor: pointer; }
    .color-picker::-webkit-color-swatch-wrapper { padding: 0; }
    .color-picker::-webkit-color-swatch { border: 0; border-radius: 50%; }
    .hex-input { width: 100%; min-width: 0; border: 1px solid #ccd3d6; background: white; padding: 5px 2px; text-align: center; font-size: 10px; color: #30383b; }
    .mode-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-top: 12px; }
    .segmented { display: inline-flex; border: 1px solid #c8d0d3; background: #fff; }
    .segmented button { border: 0; background: transparent; padding: 6px 11px; font-size: 11px; cursor: pointer; }
    .segmented button[aria-pressed="true"] { background: #dcefea; color: #1f625b; font-weight: 700; }
    .active-name { min-width: 0; font-size: 12px; color: #394247; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .presets { min-height: 0; flex: 1; overflow: auto; padding: 12px 10px 18px; }
    .preset {
      width: 100%; border: 1px solid transparent; border-bottom-color: #e0e4e6; background: transparent;
      display: grid; grid-template-columns: 104px 1fr; align-items: center; gap: 8px;
      padding: 9px 8px; cursor: pointer; text-align: left;
    }
    .preset:hover { background: #eef3f3; }
    .preset.active { border-color: #78b9b0; background: #e7f2f0; }
    .preset-name { font-size: 12px; font-weight: 700; line-height: 1.35; }
    .preset-swatches { display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; }
    .mini { min-width: 0; text-align: center; }
    .mini-dot { width: 23px; height: 23px; margin: 0 auto 4px; border-radius: 50%; border: 1px solid rgba(20,30,35,.2); }
    .mini-code { display: block; font-size: 7.5px; color: #687277; white-space: nowrap; }
    .workspace { min-width: 0; min-height: 0; display: grid; grid-template-rows: 52px minmax(0, 1fr); background: #e5e9eb; }
    .toolbar { display: flex; align-items: center; gap: 7px; padding: 0 12px; background: #fff; border-bottom: 1px solid #cfd5d8; }
    .tool-btn { height: 32px; min-width: 32px; border: 1px solid #cbd2d5; background: #fff; cursor: pointer; display: inline-grid; place-items: center; padding: 0 9px; }
    .tool-btn:hover:not(:disabled) { background: #eef3f3; }
    .tool-btn:disabled { color: #abb2b5; cursor: default; }
    .command { display: inline-flex; align-items: center; gap: 7px; font-size: 12px; font-weight: 700; }
    .primary { background: #2f8580; color: #fff; border-color: #2f8580; }
    .primary:hover:not(:disabled) { background: #286f6b; }
    .separator { width: 1px; height: 24px; background: #d8dddf; margin: 0 2px; }
    .spacer { flex: 1; }
    .zoom-label { width: 54px; text-align: center; font-size: 11px; color: #596469; }
    .canvas-wrap { overflow: auto; padding: 22px; position: relative; }
    .canvas {
      width: max-content; min-width: 100%; min-height: 100%; display: grid; place-items: start center;
    }
    .figure-stage { transform-origin: top center; background: white; box-shadow: 0 3px 14px rgba(30,40,45,.16); }
    .figure-stage svg { display: block; width: 1000px; height: auto; background: white; }
    .toast { position: fixed; right: 24px; bottom: 24px; padding: 10px 14px; background: #263238; color: white; font-size: 12px; opacity: 0; transform: translateY(8px); pointer-events: none; transition: .18s ease; }
    .toast.show { opacity: 1; transform: translateY(0); }
    @media (max-width: 900px) {
      .app { grid-template-columns: 320px minmax(0, 1fr); }
      .sidebar-header, .current { padding-left: 12px; padding-right: 12px; }
      .figure-stage svg { width: 780px; }
      .command span { display: none; }
    }
    @media print {
      html, body { overflow: visible; background: white; }
      .app { display: block; height: auto; }
      .sidebar, .toolbar { display: none !important; }
      .workspace { display: block; background: white; }
      .canvas-wrap { overflow: visible; padding: 0; }
      .canvas { display: block; min-height: 0; }
      .figure-stage { transform: none !important; box-shadow: none; }
      .figure-stage svg { width: 100%; height: auto; }
    }
  </style>
</head>
<body>
  <div class="app">
    <aside class="sidebar">
      <header class="sidebar-header">
        <h1>Fig. 2 \u8272\u5f69\u7f16\u8f91\u5668</h1>
        <div class="scope"><span class="scope-mark"></span><span>\u56fa\u5b9a\u66ff\u6362\u8303\u56f4\uff1aA / F / J</span></div>
      </header>
      <section class="current">
        <h2 class="section-title">\u5f53\u524d\u4e94\u7ea7\u8272</h2>
        <div class="current-grid" id="currentGrid"></div>
        <div class="mode-row">
          <div class="active-name" id="activeName"></div>
          <div class="segmented" aria-label="\u914d\u8272\u6620\u5c04\u6a21\u5f0f">
            <button id="seqMode" aria-pressed="true">\u987a\u5e8f</button>
            <button id="divMode" aria-pressed="false">\u53d1\u6563</button>
          </div>
        </div>
      </section>
      <section class="presets" id="presetList" aria-label="20\u5957\u9884\u8bbe\u914d\u8272"></section>
    </aside>
    <main class="workspace">
      <div class="toolbar">
        <button class="tool-btn" id="undoBtn" title="\u64a4\u9500" aria-label="\u64a4\u9500">&#8630;</button>
        <button class="tool-btn" id="redoBtn" title="\u91cd\u505a" aria-label="\u91cd\u505a">&#8631;</button>
        <button class="tool-btn" id="resetBtn" title="\u6062\u590d 03 \u51b0\u9752\u8272" aria-label="\u6062\u590d 03 \u51b0\u9752\u8272">&#8635;</button>
        <span class="separator"></span>
        <button class="tool-btn" id="zoomOut" title="\u7f29\u5c0f" aria-label="\u7f29\u5c0f">&#8722;</button>
        <span class="zoom-label" id="zoomLabel">100%</span>
        <button class="tool-btn" id="zoomIn" title="\u653e\u5927" aria-label="\u653e\u5927">&#43;</button>
        <button class="tool-btn" id="fitBtn" title="\u9002\u5408\u7a97\u53e3" aria-label="\u9002\u5408\u7a97\u53e3">&#9633;</button>
        <span class="spacer"></span>
        <button class="tool-btn command" id="pdfBtn" title="\u6253\u5370\u6216\u53e6\u5b58\u4e3a PDF"><b>PDF</b><span>\u6253\u5370</span></button>
        <button class="tool-btn command primary" id="svgBtn" title="\u4e0b\u8f7d\u5f53\u524d\u53ef\u7f16\u8f91 SVG"><b>SVG</b><span>\u5bfc\u51fa</span></button>
      </div>
      <div class="canvas-wrap" id="canvasWrap">
        <div class="canvas">
          <div class="figure-stage" id="figureStage">
<!--FIGURE_SVG-->
          </div>
        </div>
      </div>
    </main>
  </div>
  <div class="toast" id="toast"></div>
  <script>
    const palettes = __PALETTES__;
    const sourceRoles = {
      "#5ea572": "A1", "#5374a8": "A2", "#ba575f": "A3",
      "#c1af7b": "A4", "#7c74ac": "A5", "#62adc2": "A6",
      "#8b93c9": "F", "#cd7478": "J1", "#87474a": "J2",
      "#6cb1ad": "J3", "#4a7e7c": "J4"
    };
    const figure = document.querySelector("#figureStage svg");
    const presetList = document.getElementById("presetList");
    const currentGrid = document.getElementById("currentGrid");
    const activeName = document.getElementById("activeName");
    const seqMode = document.getElementById("seqMode");
    const divMode = document.getElementById("divMode");
    const undoBtn = document.getElementById("undoBtn");
    const redoBtn = document.getElementById("redoBtn");
    const stage = document.getElementById("figureStage");
    const wrap = document.getElementById("canvasWrap");
    const zoomLabel = document.getElementById("zoomLabel");
    const toast = document.getElementById("toast");
    let state = { colors: palettes[2].colors.slice(), mode: "sequential", code: "03", name: palettes[2].name };
    let history = [];
    let future = [];
    let zoom = 1;

    function normalizeHex(value) {
      const clean = value.trim().replace(/^#/, "");
      if (/^[0-9a-fA-F]{6}$/.test(clean)) return "#" + clean.toUpperCase();
      if (/^[0-9a-fA-F]{3}$/.test(clean)) return "#" + clean.split("").map(x => x + x).join("").toUpperCase();
      return null;
    }

    function hexToRgb(hex) {
      return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
    }

    function rgbToHex(rgb) {
      return "#" + rgb.map(x => Math.round(x).toString(16).padStart(2, "0")).join("").toUpperCase();
    }

    function interpolate(colors, count) {
      const rgb = colors.map(hexToRgb);
      return Array.from({ length: count }, (_, i) => {
        const pos = i * (rgb.length - 1) / (count - 1);
        const left = Math.min(Math.floor(pos), rgb.length - 2);
        const mix = pos - left;
        return rgbToHex(rgb[left].map((v, channel) => v * (1 - mix) + rgb[left + 1][channel] * mix));
      });
    }

    function roleTargets(current) {
      const a = interpolate(current.colors, 6);
      const p = current.colors;
      const f = current.mode === "diverging" ? p[1] : p[2];
      return {
        A1: a[0], A2: a[1], A3: a[2], A4: a[3], A5: a[4], A6: a[5], F: f,
        J1: p[3], J2: p[4], J3: p[1], J4: current.mode === "diverging" ? p[0] : p[2]
      };
    }

    function indexFigureTargets() {
      figure.querySelectorAll("[fill], [stroke]").forEach(el => {
        const fill = (el.getAttribute("fill") || "").toLowerCase();
        const stroke = (el.getAttribute("stroke") || "").toLowerCase();
        if (sourceRoles[fill]) el.dataset.fillRole = sourceRoles[fill];
        if (sourceRoles[stroke]) el.dataset.strokeRole = sourceRoles[stroke];
      });
    }

    function paintFigure() {
      const targets = roleTargets(state);
      figure.querySelectorAll("[data-fill-role]").forEach(el => el.setAttribute("fill", targets[el.dataset.fillRole]));
      figure.querySelectorAll("[data-stroke-role]").forEach(el => el.setAttribute("stroke", targets[el.dataset.strokeRole]));
    }

    function sameState(a, b) {
      return a.mode === b.mode && a.colors.join("") === b.colors.join("");
    }

    function snapshot() {
      return { colors: state.colors.slice(), mode: state.mode, code: state.code, name: state.name };
    }

    function commit(next, push = true) {
      if (push && !sameState(state, next)) {
        history.push(snapshot());
        if (history.length > 60) history.shift();
        future = [];
      }
      state = { colors: next.colors.slice(), mode: next.mode, code: next.code || "custom", name: next.name || "\u81ea\u5b9a\u4e49" };
      paintFigure();
      renderCurrent();
      renderPresetSelection();
      updateHistoryButtons();
      localStorage.setItem("fig2zPaletteState", JSON.stringify(state));
    }

    function renderCurrent() {
      currentGrid.innerHTML = "";
      state.colors.forEach((color, index) => {
        const item = document.createElement("div");
        item.className = "color-control";
        item.innerHTML = `<label class="color-picker-wrap" title="\u8272\u4f4d ${index + 1}\uff1a${color}"><input class="color-picker" type="color" value="${color}" aria-label="\u8272\u4f4d ${index + 1}"></label><input class="hex-input" value="${color}" aria-label="\u8272\u4f4d ${index + 1} HEX">`;
        const picker = item.querySelector(".color-picker");
        const input = item.querySelector(".hex-input");
        picker.addEventListener("input", () => {
          const colors = state.colors.slice(); colors[index] = picker.value.toUpperCase();
          commit({ colors, mode: state.mode, name: "\u81ea\u5b9a\u4e49", code: "custom" });
        });
        input.addEventListener("change", () => {
          const value = normalizeHex(input.value);
          if (!value) { input.value = state.colors[index]; showToast("HEX \u8272\u53f7\u683c\u5f0f\u4e0d\u6b63\u786e"); return; }
          const colors = state.colors.slice(); colors[index] = value;
          commit({ colors, mode: state.mode, name: "\u81ea\u5b9a\u4e49", code: "custom" });
        });
        currentGrid.appendChild(item);
      });
      activeName.textContent = state.code === "custom" ? "\u81ea\u5b9a\u4e49\u914d\u8272" : `${state.code} ${state.name}`;
      seqMode.setAttribute("aria-pressed", String(state.mode === "sequential"));
      divMode.setAttribute("aria-pressed", String(state.mode === "diverging"));
    }

    function renderPresets() {
      palettes.forEach(palette => {
        const button = document.createElement("button");
        button.className = "preset";
        button.dataset.code = palette.code;
        const swatches = palette.colors.map(color => `<span class="mini"><span class="mini-dot" style="background:${color}" title="${color}"></span><span class="mini-code">${color}</span></span>`).join("");
        button.innerHTML = `<span class="preset-name">${palette.code} ${palette.name}</span><span class="preset-swatches">${swatches}</span>`;
        button.addEventListener("click", () => commit(palette));
        presetList.appendChild(button);
      });
    }

    function renderPresetSelection() {
      presetList.querySelectorAll(".preset").forEach(el => el.classList.toggle("active", el.dataset.code === state.code));
    }

    function updateHistoryButtons() {
      undoBtn.disabled = history.length === 0;
      redoBtn.disabled = future.length === 0;
    }

    function setMode(mode) {
      commit({ colors: state.colors, mode, name: state.code === "custom" ? state.name : state.name, code: "custom" });
    }

    function setZoom(value) {
      zoom = Math.max(.45, Math.min(2.2, value));
      stage.style.transform = `scale(${zoom})`;
      stage.style.marginBottom = `${Math.max(0, stage.offsetHeight * (zoom - 1))}px`;
      zoomLabel.textContent = `${Math.round(zoom * 100)}%`;
    }

    function fitWindow() {
      const svgWidth = 1000;
      setZoom(Math.min(1, (wrap.clientWidth - 46) / svgWidth));
      wrap.scrollTo({ top: 0, left: 0, behavior: "smooth" });
    }

    function showToast(message) {
      toast.textContent = message;
      toast.classList.add("show");
      clearTimeout(showToast.timer);
      showToast.timer = setTimeout(() => toast.classList.remove("show"), 1800);
    }

    function exportSvg() {
      const clone = figure.cloneNode(true);
      clone.querySelectorAll("[data-fill-role]").forEach(el => delete el.dataset.fillRole);
      clone.querySelectorAll("[data-stroke-role]").forEach(el => delete el.dataset.strokeRole);
      clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
      const xml = `<?xml version="1.0" encoding="UTF-8"?>\n${new XMLSerializer().serializeToString(clone)}`;
      const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `fig2z_${state.code}_${state.name}_AFJ.svg`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      showToast("SVG \u5df2\u5bfc\u51fa");
    }

    undoBtn.addEventListener("click", () => {
      if (!history.length) return;
      future.push(snapshot());
      commit(history.pop(), false);
    });
    redoBtn.addEventListener("click", () => {
      if (!future.length) return;
      history.push(snapshot());
      commit(future.pop(), false);
    });
    document.getElementById("resetBtn").addEventListener("click", () => commit(palettes[2]));
    seqMode.addEventListener("click", () => setMode("sequential"));
    divMode.addEventListener("click", () => setMode("diverging"));
    document.getElementById("zoomOut").addEventListener("click", () => setZoom(zoom - .1));
    document.getElementById("zoomIn").addEventListener("click", () => setZoom(zoom + .1));
    document.getElementById("fitBtn").addEventListener("click", fitWindow);
    document.getElementById("pdfBtn").addEventListener("click", () => window.print());
    document.getElementById("svgBtn").addEventListener("click", exportSvg);
    window.addEventListener("resize", () => { if (zoom < 1) fitWindow(); });

    indexFigureTargets();
    renderPresets();
    try {
      const saved = JSON.parse(localStorage.getItem("fig2zPaletteState"));
      if (saved && Array.isArray(saved.colors) && saved.colors.length === 5) state = saved;
    } catch (_) {}
    commit(state, false);
    requestAnimationFrame(fitWindow);
  </script>
</body>
</html>
'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("svg", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    svg = args.svg.read_text(encoding="utf-8")
    if "<svg" not in svg or "#8b93c9" not in svg.lower():
        raise RuntimeError("The source SVG is missing the expected figure or target colors")

    html_template = bytes(HTML, "ascii").decode("unicode_escape")
    html = html_template.replace("<!--FIGURE_SVG-->", svg).replace("__PALETTES__", PALETTES_JSON)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    print(f"output={args.output}")
    print(f"bytes={args.output.stat().st_size}")
    print("default_palette=03")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
