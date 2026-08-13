from __future__ import annotations

import argparse
import html
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from build_fig2z_palette_editor import PALETTES_JSON


HTML_TEMPLATE = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>\u56fe\u5f62\u540c\u8272\u66ff\u6362\u5668</title>
  <style>
    :root {
      font-family: Arial, "Microsoft YaHei", sans-serif;
      color: #202629;
      background: #e7ebed;
      letter-spacing: 0;
    }
    * { box-sizing: border-box; }
    html, body { width: 100%; height: 100%; margin: 0; overflow: hidden; }
    button, input, select { font: inherit; letter-spacing: 0; }
    button { color: inherit; }
    .app { height: 100%; display: grid; grid-template-columns: minmax(0, 1fr) 430px; }
    .region-a { min-width: 0; min-height: 0; display: grid; grid-template-rows: 58px 42px 46px 42px minmax(0, 1fr); background: #e4e8ea; }
    .region-b { min-width: 0; min-height: 0; display: grid; grid-template-rows: 58px 286px minmax(0, 1fr); background: #fafbfb; }
    .region-b .region-head { border-bottom: 0; background: #f1f5f4; }
    .region-head { display: flex; align-items: center; gap: 9px; padding: 0 14px; background: #fff; border-bottom: 1px solid #cbd2d5; }
    .region-letter { width: 30px; height: 30px; display: grid; place-items: center; background: #2f8580; color: #fff; font-weight: 700; font-size: 15px; }
    .region-title { min-width: 0; }
    .region-a .region-title { max-width: 132px; }
    .region-title h1, .region-title h2 { margin: 0; font-size: 15px; line-height: 1.2; }
    .region-title p { margin: 3px 0 0; color: #677176; font-size: 10px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .pdf-pages { display: inline-flex; align-items: center; gap: 3px; flex: 0 0 auto; }
    .pdf-pages[hidden] { display: none; }
    .pdf-page-label { min-width: 43px; text-align: center; color: #5d686d; font-size: 9px; }
    .pdf-page-btn { width: 26px; min-width: 26px; height: 28px; padding: 0; border: 1px solid #c8d0d3; background: #fff; cursor: pointer; font-size: 14px; }
    .pdf-page-btn:disabled { color: #afb6b9; cursor: default; }
    .spacer { flex: 1; }
    .icon-btn, .command-btn {
      height: 32px; border: 1px solid #c8d0d3; background: #fff; cursor: pointer;
      display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0 10px; font-size: 11px;
    }
    .icon-btn { min-width: 32px; padding: 0 8px; font-size: 16px; }
    .icon-btn:hover:not(:disabled), .command-btn:hover:not(:disabled) { background: #edf3f2; }
    .icon-btn:disabled, .command-btn:disabled { color: #aeb5b8; cursor: default; }
    .primary { background: #2f8580; border-color: #2f8580; color: #fff; font-weight: 700; }
    .primary:hover:not(:disabled) { background: #286f6b; }
    .layout-toolbar, .text-toolbar, .stroke-toolbar {
      min-width: 0; display: flex; align-items: center; gap: 7px; padding: 6px 14px;
      overflow-x: auto; overflow-y: hidden; white-space: nowrap; background: #f7f9f9; border-bottom: 1px solid #cbd2d5;
    }
    .layout-toolbar { height: 42px; padding-top: 5px; padding-bottom: 5px; background: #eef3f2; }
    .stroke-toolbar { height: 42px; padding-top: 5px; padding-bottom: 5px; background: #f4f7f7; }
    .layout-toolbar::-webkit-scrollbar, .text-toolbar::-webkit-scrollbar, .stroke-toolbar::-webkit-scrollbar { height: 4px; }
    .layout-tool-btn {
      width: 30px; min-width: 30px; height: 28px; padding: 0; border: 1px solid #c2cbce; background: #fff;
      display: inline-grid; place-items: center; cursor: pointer; font: 600 14px/1 Arial, sans-serif;
    }
    .layout-tool-btn.wide { width: auto; min-width: 66px; padding: 0 9px; gap: 5px; display: inline-flex; font-size: 10px; }
    .layout-tool-btn:hover:not(:disabled) { background: #e2ecea; }
    .layout-tool-btn[aria-pressed="true"] { background: #2f8580; border-color: #2f8580; color: #fff; }
    .layout-toolbar :disabled { color: #aeb5b8; cursor: default; }
    .layout-selection-label { width: 116px; overflow: hidden; color: #536065; font-size: 10px; text-overflow: ellipsis; }
    .layout-divider { width: 1px; height: 22px; flex: 0 0 1px; background: #c7d0d2; }
    .layout-align-select { width: 86px; flex: 0 0 86px; }
    .text-tool-title { display: inline-flex; align-items: center; gap: 7px; min-width: 0; }
    .text-tool-icon { width: 28px; height: 28px; display: grid; place-items: center; background: #e2ecea; color: #205f5b; font: 700 16px/1 Arial, sans-serif; }
    .text-selection-label { width: 118px; overflow: hidden; color: #5c676c; font-size: 10px; text-overflow: ellipsis; }
    .font-family-select { width: 168px; flex: 0 0 168px; }
    .font-size-input { width: 68px; height: 28px; flex: 0 0 68px; padding: 0 5px; border: 1px solid #c8d0d3; background: #fff; color: #30383c; font-size: 10px; }
    .text-format-btn { width: 30px; min-width: 30px; height: 28px; padding: 0; border: 1px solid #c8d0d3; background: #fff; cursor: pointer; font: 700 13px/1 Arial, sans-serif; }
    .text-format-btn.italic { font-style: italic; }
    .text-format-btn.move { font-size: 16px; font-weight: 400; }
    .text-format-btn[aria-pressed="true"] { background: #dcefea; border-color: #82aaa6; color: #1f625b; }
    .text-format-btn:hover:not(:disabled) { background: #edf3f2; }
    .text-toolbar :disabled { color: #aeb5b8; cursor: default; }
    .text-scope-select { width: 92px; flex: 0 0 92px; }
    .stroke-tool-title { display: inline-flex; align-items: center; gap: 7px; min-width: 0; }
    .stroke-tool-icon { width: 28px; height: 28px; display: grid; place-items: center; background: #e5ecef; color: #315f75; font: 700 18px/1 Arial, sans-serif; }
    .stroke-selection-label { width: 118px; overflow: hidden; color: #5c676c; font-size: 10px; text-overflow: ellipsis; }
    .stroke-mode-btn { width: auto; min-width: 72px; padding: 0 8px; display: inline-flex; align-items: center; justify-content: center; gap: 5px; font-size: 10px; }
    .stroke-width-input { width: 72px; height: 28px; flex: 0 0 72px; padding: 0 5px; border: 1px solid #c8d0d3; background: #fff; color: #30383c; font-size: 10px; }
    .stroke-step-btn, .stroke-reset-btn { width: 30px; min-width: 30px; height: 28px; padding: 0; border: 1px solid #c8d0d3; background: #fff; cursor: pointer; font: 600 15px/1 Arial, sans-serif; }
    .stroke-step-btn:hover:not(:disabled), .stroke-reset-btn:hover:not(:disabled) { background: #edf3f2; }
    .stroke-mode-btn[aria-pressed="true"] { background: #315f75; border-color: #315f75; color: #fff; }
    .stroke-toolbar :disabled { color: #aeb5b8; cursor: default; }
    .stroke-scope-select { width: 102px; flex: 0 0 102px; }
    .canvas-wrap { min-width: 0; min-height: 0; overflow: auto; padding: 22px; }
    .canvas { width: max-content; min-width: 100%; min-height: 100%; display: block; }
    .zoom-stage { position: relative; margin: 0 auto; }
    .figure-shell { position: absolute; inset: 0 auto auto 0; transform-origin: top left; background: #fff; box-shadow: 0 3px 16px rgba(25,35,40,.16); }
    .figure-host { display: block; width: 1000px; background: #fff; }
    .object-overlay { position: absolute; z-index: 3; border: 1.5px solid #2f8580; transform-origin: center; pointer-events: none; }
    .object-overlay[hidden] { display: none; }
    .object-overlay.multi { border-style: dashed; }
    .object-handle { position: absolute; width: 11px; height: 11px; padding: 0; border: 2px solid #2f8580; border-radius: 50%; background: #fff; pointer-events: auto; }
    .object-handle[data-handle="nw"] { left: 0; top: 0; transform: translate(-50%, -50%); cursor: nwse-resize; }
    .object-handle[data-handle="n"] { left: 50%; top: 0; transform: translate(-50%, -50%); cursor: ns-resize; }
    .object-handle[data-handle="ne"] { right: 0; top: 0; transform: translate(50%, -50%); cursor: nesw-resize; }
    .object-handle[data-handle="e"] { right: 0; top: 50%; transform: translate(50%, -50%); cursor: ew-resize; }
    .object-handle[data-handle="se"] { right: 0; bottom: 0; transform: translate(50%, 50%); cursor: nwse-resize; }
    .object-handle[data-handle="s"] { left: 50%; bottom: 0; transform: translate(-50%, 50%); cursor: ns-resize; }
    .object-handle[data-handle="sw"] { left: 0; bottom: 0; transform: translate(-50%, 50%); cursor: nesw-resize; }
    .object-handle[data-handle="w"] { left: 0; top: 50%; transform: translate(-50%, -50%); cursor: ew-resize; }
    .object-rotate { position: absolute; left: 50%; top: -28px; width: 18px; height: 18px; padding: 0; transform: translateX(-50%); border: 1px solid #2f8580; border-radius: 50%; background: #fff; color: #1f625b; pointer-events: auto; cursor: grab; font: 700 12px/16px Arial, sans-serif; }
    .object-overlay.multi .object-handle, .object-overlay.multi .object-rotate { display: none; }
    .drop-mask { position: absolute; z-index: 5; inset: 0; display: none; place-items: center; border: 2px solid #2f8580; background: rgba(232,246,243,.91); color: #1f625b; font-weight: 700; font-size: 16px; pointer-events: none; }
    .figure-shell.dragging .drop-mask { display: grid; }
    .figure-shell.busy .drop-mask { display: grid; border-color: #6598b7; background: rgba(234,242,247,.94); color: #356d91; }
    .source-panel { padding: 10px 14px 12px; border-bottom: 0; min-height: 0; }
    .subsection-label { display: block; margin: 0 0 8px; font-size: 10px; font-weight: 700; color: #49545A; }
    .subsection-label.inline { margin: 0; white-space: nowrap; }
    .source-toolbar {
      display: grid; grid-template-columns: minmax(0, 1fr) auto auto; grid-template-areas: "selected mode scope" "search filter filter";
      align-items: center; gap: 6px 8px; margin-bottom: 8px;
    }
    .source-toolbar .spacer { display: none; }
    .compact-select, .source-search { height: 28px; border: 1px solid #c8d0d3; background: #fff; color: #30383c; font-size: 10px; }
    .compact-select { padding: 0 5px; }
    .source-search { grid-area: search; width: 92px; padding: 0 7px; text-transform: uppercase; }
    .selected-source { grid-area: selected; display: flex; align-items: center; gap: 8px; min-width: 0; overflow: hidden; }
    .selected-dot { width: 31px; height: 31px; border-radius: 50%; border: 0; box-shadow: 0 1px 4px rgba(20,30,35,.18); flex: 0 0 auto; }
    .selected-meta { min-width: 0; display: flex; flex-direction: column; }
    .selected-hex { overflow: hidden; text-overflow: ellipsis; font-size: 12px; font-weight: 700; white-space: nowrap; }
    .selected-count { overflow: hidden; text-overflow: ellipsis; font-size: 9px; color: #697378; margin-top: 2px; white-space: nowrap; }
    #replaceMode { grid-area: mode; }
    #colorScope, #gradientScope { grid-area: scope; width: 88px; }
    .filter { grid-area: filter; justify-self: end; display: inline-flex; border: 1px solid #c8d0d3; background: white; }
    .filter button { border: 0; background: transparent; padding: 6px 9px; font-size: 10px; cursor: pointer; }
    .filter button[aria-pressed="true"] { background: #dcefea; color: #1f625b; font-weight: 700; }
    .source-list { height: 112px; overflow: auto; display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 7px; align-content: start; padding-right: 3px; }
    .source-pages { display: flex; align-items: center; justify-content: center; gap: 7px; height: 28px; margin-top: 5px; }
    .page-label { min-width: 74px; text-align: center; font-size: 9px; color: #687277; }
    .page-btn { width: 27px; height: 25px; border: 0; background: #e8eeee; cursor: pointer; }
    .page-btn:disabled { color: #adb4b7; cursor: default; }
    .source-swatch { min-width: 0; border: 0; background: transparent; padding: 3px 2px 4px; cursor: pointer; }
    .source-swatch:hover { background: #eef3f3; }
    .source-swatch.active { background: #e4f1ef; }
    .source-dot { display: block; width: 31px; height: 31px; margin: 0 auto 4px; border-radius: 50%; border: 0; box-shadow: 0 1px 4px rgba(20,30,35,.16); }
    .source-code { display: block; overflow: hidden; text-align: center; text-overflow: ellipsis; font-size: 8px; color: #4e595e; white-space: nowrap; }
    .source-swatch.gradient .source-dot { box-shadow: 0 1px 4px rgba(20,30,35,.22), inset 0 0 0 1px rgba(255,255,255,.38); }
    .palette-panel { min-height: 0; display: grid; grid-template-rows: 52px minmax(0, 1fr); }
    .palette-tools { display: flex; align-items: center; gap: 8px; padding: 9px 14px; border-bottom: 0; }
    .custom-target { display: flex; align-items: center; gap: 6px; }
    .custom-picker { width: 30px; height: 30px; padding: 0; border: 0; border-radius: 50%; overflow: hidden; cursor: pointer; }
    .custom-picker::-webkit-color-swatch-wrapper { padding: 0; }
    .custom-picker::-webkit-color-swatch { border: 0; border-radius: 50%; }
    .status { min-width: 0; flex: 1; text-align: right; font-size: 9px; color: #697378; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .palette-list { min-height: 0; overflow: auto; padding: 7px 10px 18px; }
    .palette-row { display: grid; grid-template-columns: 106px 1fr; gap: 8px; align-items: center; padding: 8px 5px; }
    .palette-name { font-size: 11px; font-weight: 700; }
    .target-swatches { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 4px; }
    .target-swatch { min-width: 0; border: 0; background: transparent; padding: 2px; cursor: pointer; }
    .target-swatch:hover { background: #eef2f3; }
    .target-dot { display: block; width: 30px; height: 30px; margin: 0 auto 4px; border-radius: 50%; border: 0; box-shadow: 0 1px 4px rgba(20,30,35,.16); }
    .target-code { display: block; font-size: 7.5px; color: #667176; text-align: center; white-space: nowrap; }
    .target-swatch.gradient .target-dot { box-shadow: 0 1px 4px rgba(20,30,35,.22), inset 0 0 0 1px rgba(255,255,255,.38); }
    .file-input { display: none; }
    .export-mode { display: inline-flex; align-items: center; gap: 5px; font-size: 10px; color: #5c676c; }
    .format-select { width: 58px; }
    .toast { position: fixed; left: 24px; bottom: 24px; background: #263238; color: white; padding: 10px 14px; font-size: 11px; opacity: 0; transform: translateY(8px); pointer-events: none; transition: .18s ease; }
    .toast.show { opacity: 1; transform: translateY(0); }
    .pdf-import-dialog { width: min(380px, calc(100vw - 32px)); padding: 0; border: 1px solid #aeb9bd; background: #fff; color: #202629; box-shadow: 0 12px 36px rgba(25,35,40,.24); }
    .pdf-import-dialog::backdrop { background: rgba(28,36,40,.38); }
    .pdf-dialog-head { padding: 16px 18px 12px; border-bottom: 1px solid #d8dfe1; }
    .pdf-dialog-head h2 { margin: 0; font-size: 15px; }
    .pdf-dialog-body { padding: 16px 18px 18px; }
    .pdf-mode-group { display: grid; grid-template-columns: 1fr 1fr; border: 1px solid #bfc9cc; }
    .pdf-mode-option { min-width: 0; height: 42px; border: 0; background: #fff; cursor: pointer; font-size: 11px; }
    .pdf-mode-option + .pdf-mode-option { border-left: 1px solid #bfc9cc; }
    .pdf-mode-option[aria-pressed="true"] { background: #dcefea; color: #1f625b; font-weight: 700; }
    .pdf-dialog-actions { display: flex; justify-content: flex-end; gap: 8px; padding: 0 18px 16px; }
    @media (max-width: 1400px) {
      .region-a .region-head { gap: 6px; padding-left: 10px; padding-right: 10px; }
      .region-a .command-btn span, .region-a .mode-label { display: none; }
    }
    @media (max-width: 1080px) {
      .app { grid-template-columns: minmax(0, 1fr) 360px; }
      .source-list { grid-template-columns: repeat(5, minmax(0, 1fr)); }
      .command-btn span { display: none; }
      .figure-host { width: 820px; }
    }
  </style>
</head>
<body>
  <div class="app">
    <section class="region-a">
      <header class="region-head">
        <div class="region-letter">A</div>
        <div class="region-title"><h1>\u56fe\u533a</h1><p id="fileName">fig2z.svg</p></div>
        <div class="pdf-pages" id="pdfPages" hidden>
          <button class="pdf-page-btn" id="pdfPrev" title="\u4e0a\u4e00\u9875" aria-label="PDF \u4e0a\u4e00\u9875">&#8249;</button>
          <span class="pdf-page-label" id="pdfPageLabel">1 / 1</span>
          <button class="pdf-page-btn" id="pdfNext" title="\u4e0b\u4e00\u9875" aria-label="PDF \u4e0b\u4e00\u9875">&#8250;</button>
        </div>
        <div class="spacer"></div>
        <button class="icon-btn" id="undoBtn" title="\u64a4\u9500" aria-label="\u64a4\u9500">&#8630;</button>
        <button class="icon-btn" id="redoBtn" title="\u91cd\u505a" aria-label="\u91cd\u505a">&#8631;</button>
        <button class="icon-btn" id="zoomOut" title="\u7f29\u5c0f" aria-label="\u7f29\u5c0f">&#8722;</button>
        <button class="icon-btn" id="zoomIn" title="\u653e\u5927" aria-label="\u653e\u5927">&#43;</button>
        <button class="icon-btn" id="fitBtn" title="\u9002\u5408\u7a97\u53e3" aria-label="\u9002\u5408\u7a97\u53e3">&#9633;</button>
        <label class="command-btn" for="figureInput" title="\u5bfc\u5165 SVG\u3001PDF \u6216 Figurechange \u9879\u76ee"><b>+</b><span>\u5bfc\u5165</span></label>
        <input class="file-input" id="figureInput" type="file" accept=".svg,.pdf,.fcproj,image/svg+xml,application/pdf,application/json">
        <select class="compact-select format-select" id="exportFormat" aria-label="\u5bfc\u51fa\u683c\u5f0f" title="PDF \u4ec5\u5bfc\u51fa\u5f53\u524d\u9875">
          <option value="svg">SVG</option>
          <option value="pdf">PDF</option>
          <option value="project">\u9879\u76ee</option>
        </select>
        <button class="command-btn" id="exportFigure" title="\u5bfc\u51fa\u5f53\u524d\u56fe\u6216 PDF \u9875"><b>&#8595;</b><span>\u5bfc\u51fa</span></button>
        <label class="export-mode"><span class="mode-label">AI \u5c3a\u5bf8</span>
          <select class="compact-select" id="boardSizeMode">
            <option value="fit">\u9002\u914d A \u533a</option>
            <option value="expand">\u6269\u5c55 A \u533a</option>
            <option value="original">\u4fdd\u6301\u539f\u5c3a\u5bf8</option>
          </select>
        </label>
        <button class="command-btn primary" id="exportBoard"><b>AI</b><span>\u5bfc\u51fa\u8272\u677f\u677f</span></button>
      </header>
      <div class="layout-toolbar" id="layoutToolbar" aria-label="\u81ea\u7531\u62fc\u56fe\u5de5\u5177">
        <button class="layout-tool-btn wide" id="layoutMode" type="button" aria-label="\u62fc\u56fe\u9009\u62e9\u6a21\u5f0f" title="\u62fc\u56fe\u9009\u62e9\u6a21\u5f0f" aria-pressed="false"><b>&#8598;</b><span>\u62fc\u56fe</span></button>
        <label class="layout-tool-btn wide" for="objectInput" title="\u5c06 SVG \u6216 PDF \u9875\u4f5c\u4e3a\u65b0\u56fe\u5c42\u6dfb\u52a0"><b>+</b><span>\u6dfb\u52a0\u56fe</span></label>
        <input class="file-input" id="objectInput" type="file" multiple accept=".svg,.pdf,image/svg+xml,application/pdf">
        <span class="layout-selection-label" id="objectSelectionLabel">\u672a\u9009\u62e9\u56fe\u5c42</span>
        <span class="layout-divider" aria-hidden="true"></span>
        <button class="layout-tool-btn" id="duplicateObject" type="button" aria-label="\u590d\u5236\u56fe\u5c42" title="\u590d\u5236\u56fe\u5c42 (Ctrl/Cmd+D)" disabled>&#10697;</button>
        <button class="layout-tool-btn" id="deleteObject" type="button" aria-label="\u5220\u9664\u56fe\u5c42" title="\u5220\u9664\u56fe\u5c42 (Delete)" disabled>&#215;</button>
        <button class="layout-tool-btn" id="rotateLeft" type="button" aria-label="\u5411\u5de6\u65cb\u8f6c" title="\u5411\u5de6\u65cb\u8f6c 90\u00b0" disabled>&#8634;</button>
        <button class="layout-tool-btn" id="rotateRight" type="button" aria-label="\u5411\u53f3\u65cb\u8f6c" title="\u5411\u53f3\u65cb\u8f6c 90\u00b0" disabled>&#8635;</button>
        <span class="layout-divider" aria-hidden="true"></span>
        <button class="layout-tool-btn" id="sendBack" type="button" aria-label="\u7f6e\u4e8e\u5e95\u5c42" title="\u7f6e\u4e8e\u5e95\u5c42" disabled>&#8659;</button>
        <button class="layout-tool-btn" id="stepBack" type="button" aria-label="\u4e0b\u79fb\u4e00\u5c42" title="\u4e0b\u79fb\u4e00\u5c42" disabled>&#8595;</button>
        <button class="layout-tool-btn" id="stepFront" type="button" aria-label="\u4e0a\u79fb\u4e00\u5c42" title="\u4e0a\u79fb\u4e00\u5c42" disabled>&#8593;</button>
        <button class="layout-tool-btn" id="bringFront" type="button" aria-label="\u7f6e\u4e8e\u9876\u5c42" title="\u7f6e\u4e8e\u9876\u5c42" disabled>&#8657;</button>
        <span class="layout-divider" aria-hidden="true"></span>
        <select class="compact-select layout-align-select" id="alignMode" aria-label="\u5bf9\u9f50\u65b9\u5f0f" disabled>
          <option value="left">\u5de6\u5bf9\u9f50</option><option value="hcenter">\u6c34\u5e73\u5c45\u4e2d</option><option value="right">\u53f3\u5bf9\u9f50</option>
          <option value="top">\u9876\u90e8\u5bf9\u9f50</option><option value="vcenter">\u5782\u76f4\u5c45\u4e2d</option><option value="bottom">\u5e95\u90e8\u5bf9\u9f50</option>
        </select>
        <button class="layout-tool-btn" id="applyAlign" type="button" aria-label="\u5e94\u7528\u5bf9\u9f50" title="\u5e94\u7528\u5bf9\u9f50" disabled>&#8646;</button>
        <button class="layout-tool-btn" id="distributeHorizontal" type="button" aria-label="\u6c34\u5e73\u7b49\u8ddd\u5206\u5e03" title="\u6c34\u5e73\u7b49\u8ddd\u5206\u5e03" disabled>&#8596;</button>
        <button class="layout-tool-btn" id="distributeVertical" type="button" aria-label="\u5782\u76f4\u7b49\u8ddd\u5206\u5e03" title="\u5782\u76f4\u7b49\u8ddd\u5206\u5e03" disabled>&#8597;</button>
        <span class="layout-divider" aria-hidden="true"></span>
        <button class="layout-tool-btn wide" id="fitArtwork" type="button" aria-label="\u753b\u5e03\u9002\u5e94\u5168\u90e8\u56fe\u5c42" title="\u753b\u5e03\u9002\u5e94\u5168\u90e8\u56fe\u5c42"><b>&#9635;</b><span>\u753b\u5e03</span></button>
      </div>
      <div class="text-toolbar" id="textToolbar" aria-label="\u6587\u5b57\u683c\u5f0f">
        <span class="text-tool-title"><span class="text-tool-icon" aria-hidden="true">T</span><span class="text-selection-label" id="selectedTextLabel">\u672a\u9009\u62e9\u6587\u5b57</span></span>
        <select class="compact-select font-family-select" id="fontFamily" aria-label="\u5b57\u4f53" disabled>
          <option value="original">\u539f\u5b57\u4f53</option>
          <option value="Arial">Arial</option>
          <option value="Times New Roman">Times New Roman</option>
          <option value="Helvetica">Helvetica</option>
          <option value="Calibri">Calibri</option>
          <option value="Arial Narrow">Arial Narrow</option>
          <option value="Microsoft YaHei">Microsoft YaHei</option>
          <option value="SimSun">SimSun</option>
        </select>
        <input class="font-size-input" id="fontSize" type="number" min="0.1" max="1000" step="0.5" inputmode="decimal" aria-label="\u5b57\u53f7" title="\u5b57\u53f7\uff08SVG \u7528\u6237\u5355\u4f4d\uff09" disabled>
        <button class="text-format-btn" id="fontBold" type="button" aria-label="\u7c97\u4f53" title="\u7c97\u4f53" aria-pressed="false" disabled>B</button>
        <button class="text-format-btn italic" id="fontItalic" type="button" aria-label="\u659c\u4f53" title="\u659c\u4f53" aria-pressed="false" disabled>I</button>
        <button class="text-format-btn move" id="textMove" type="button" aria-label="\u62d6\u52a8\u6587\u5b57" title="\u62d6\u52a8\u6587\u5b57\u4f4d\u7f6e\uff08Shift \u9501\u5b9a\u5355\u8f74\uff09" aria-pressed="false" disabled>&#10021;</button>
        <select class="compact-select text-scope-select" id="textScope" aria-label="\u6587\u5b57\u4fee\u6539\u8303\u56f4" disabled>
          <option value="current">\u5f53\u524d\u6587\u5b57</option>
          <option value="same-font">\u540c\u5b57\u4f53\u6587\u5b57</option>
          <option value="all">\u5168\u90e8\u6587\u5b57</option>
        </select>
        <button class="text-format-btn" id="fontReset" type="button" aria-label="\u6062\u590d\u539f\u6587\u5b57\u683c\u5f0f" title="\u6062\u590d\u5f53\u524d\u8303\u56f4\u7684\u539f\u6587\u5b57\u683c\u5f0f" disabled>&#8634;</button>
      </div>
      <div class="stroke-toolbar" id="strokeToolbar" aria-label="\u7ebf\u6761\u7c97\u7ec6">
        <span class="stroke-tool-title"><span class="stroke-tool-icon" aria-hidden="true">&#9585;</span><span class="stroke-selection-label" id="selectedStrokeLabel">\u672a\u9009\u62e9\u7ebf\u6761</span></span>
        <button class="text-format-btn stroke-mode-btn" id="strokeMode" type="button" aria-label="\u7ebf\u6761\u9009\u62e9\u6a21\u5f0f" title="\u5f00\u542f\u540e\u70b9\u51fb A \u533a\u77e2\u91cf\u7ebf\u6761" aria-pressed="false"><b>&#9585;</b><span>\u7ebf\u6761</span></button>
        <button class="stroke-step-btn" id="strokeWidthDown" type="button" aria-label="\u51cf\u5c0f\u7ebf\u5bbd" title="\u51cf\u5c0f\u7ebf\u5bbd" disabled>&#8722;</button>
        <input class="stroke-width-input" id="strokeWidth" type="number" min="0" max="1000" step="0.1" inputmode="decimal" aria-label="\u7ebf\u5bbd" title="\u7ebf\u5bbd\uff08SVG \u7528\u6237\u5355\u4f4d\uff09" disabled>
        <button class="stroke-step-btn" id="strokeWidthUp" type="button" aria-label="\u589e\u52a0\u7ebf\u5bbd" title="\u589e\u52a0\u7ebf\u5bbd" disabled>&#43;</button>
        <select class="compact-select stroke-scope-select" id="strokeScope" aria-label="\u7ebf\u5bbd\u4fee\u6539\u8303\u56f4" disabled>
          <option value="current">\u5f53\u524d\u7ebf\u6761</option>
          <option value="group">\u540c\u7ebf\u6761\u7ec4</option>
          <option value="layer">\u5f53\u524d\u56fe\u5c42</option>
          <option value="all">\u5168\u90e8\u7ebf\u6761</option>
        </select>
        <button class="stroke-reset-btn" id="strokeReset" type="button" aria-label="\u6062\u590d\u539f\u7ebf\u5bbd" title="\u6062\u590d\u5f53\u524d\u8303\u56f4\u7684\u539f\u7ebf\u5bbd" disabled>&#8634;</button>
      </div>
      <div class="canvas-wrap" id="canvasWrap">
        <div class="canvas">
          <div class="zoom-stage" id="zoomStage">
            <div class="figure-shell" id="figureShell">
              <div class="figure-host" id="figureHost"></div>
              <div class="object-overlay" id="objectOverlay" hidden aria-hidden="true">
                <button class="object-rotate" type="button" data-object-action="rotate" aria-label="\u81ea\u7531\u65cb\u8f6c" title="\u62d6\u52a8\u65cb\u8f6c\uff0cShift \u5438\u9644 15\u00b0">&#8635;</button>
                <button class="object-handle" type="button" data-handle="nw" aria-label="\u5de6\u4e0a\u7f29\u653e"></button><button class="object-handle" type="button" data-handle="n" aria-label="\u9876\u90e8\u7f29\u653e"></button>
                <button class="object-handle" type="button" data-handle="ne" aria-label="\u53f3\u4e0a\u7f29\u653e"></button><button class="object-handle" type="button" data-handle="e" aria-label="\u53f3\u4fa7\u7f29\u653e"></button>
                <button class="object-handle" type="button" data-handle="se" aria-label="\u53f3\u4e0b\u7f29\u653e"></button><button class="object-handle" type="button" data-handle="s" aria-label="\u5e95\u90e8\u7f29\u653e"></button>
                <button class="object-handle" type="button" data-handle="sw" aria-label="\u5de6\u4e0b\u7f29\u653e"></button><button class="object-handle" type="button" data-handle="w" aria-label="\u5de6\u4fa7\u7f29\u653e"></button>
              </div>
              <div class="drop-mask" id="dropMask">\u677e\u5f00\u4ee5\u5bfc\u5165 SVG / PDF</div>
            </div>
          </div>
        </div>
      </div>
    </section>
    <aside class="region-b">
      <header class="region-head">
        <div class="region-letter">B</div>
        <div class="region-title"><h2>\u540c\u8272\u6620\u5c04\u4e0e\u8272\u677f</h2><p>\u70b9\u56fe\u4e2d\u5bf9\u8c61\u6216\u6e90\u8272\uff0c\u518d\u70b9\u76ee\u6807\u8272\u5757</p></div>
      </header>
      <section class="source-panel">
        <span class="subsection-label">B1&nbsp;&nbsp;A \u56fe\u6e90\u989c\u8272\u4e0e\u6e10\u53d8</span>
        <div class="source-toolbar">
          <div class="selected-source">
            <span class="selected-dot" id="selectedDot"></span>
            <span class="selected-meta"><span class="selected-hex" id="selectedHex">\u672a\u9009\u62e9</span><span class="selected-count" id="selectedCount"></span></span>
          </div>
          <div class="spacer"></div>
          <select class="compact-select" id="replaceMode" aria-label="\u66ff\u6362\u5c5e\u6027">
            <option value="fill">\u4ec5\u586b\u5145</option>
            <option value="stroke">\u4ec5\u63cf\u8fb9</option>
            <option value="stop">\u6e10\u53d8\u8272\u6807</option>
            <option value="gradient">\u6574\u6761\u6e10\u53d8</option>
            <option value="both">\u5168\u90e8\u540c\u8272</option>
          </select>
          <select class="compact-select" id="gradientScope" aria-label="\u6e10\u53d8\u66ff\u6362\u8303\u56f4" hidden>
            <option value="current">\u5f53\u524d\u5bf9\u8c61</option>
            <option value="all">\u5168\u90e8\u5f15\u7528</option>
          </select>
          <select class="compact-select" id="colorScope" aria-label="\u989c\u8272\u66ff\u6362\u8303\u56f4" title="\u5c40\u90e8\u66ff\u6362\u4f1a\u81ea\u52a8\u5206\u51fa\u65b0\u989c\u8272\u7ec4">
            <option value="object">\u5355\u5bf9\u8c61</option>
            <option value="group" selected>\u5f53\u524d\u7ec4</option>
            <option value="layer">\u5f53\u524d\u56fe\u5c42</option>
            <option value="same-color">\u5168\u56fe\u540c\u8272</option>
          </select>
          <input class="source-search" id="sourceSearch" placeholder="#HEX" aria-label="\u641c\u7d22\u6e90\u989c\u8272">
          <div class="filter" aria-label="\u6e90\u989c\u8272\u8fc7\u6ee4">
            <button id="colorFilter" aria-pressed="false">\u5f69\u8272</button>
            <button id="allFilter" aria-pressed="true">\u5168\u90e8</button>
          </div>
        </div>
        <div class="source-list" id="sourceList"></div>
        <div class="source-pages">
          <button class="page-btn" id="sourcePrev" aria-label="\u4e0a\u4e00\u9875">&#8249;</button>
          <span class="page-label" id="sourcePage"></span>
          <button class="page-btn" id="sourceNext" aria-label="\u4e0b\u4e00\u9875">&#8250;</button>
        </div>
      </section>
      <section class="palette-panel">
        <div class="palette-tools">
          <strong class="subsection-label inline">B2&nbsp;&nbsp;\u76ee\u6807\u989c\u8272\u5e93</strong>
          <div class="custom-target">
            <input class="custom-picker" id="customPicker" type="color" value="#45AB9F" aria-label="\u81ea\u5b9a\u4e49\u76ee\u6807\u989c\u8272">
            <button class="command-btn" id="applyCustom">\u5e94\u7528\u81ea\u5b9a\u4e49\u8272</button>
          </div>
          <span class="status" id="status"></span>
        </div>
        <div class="palette-list" id="paletteList"></div>
      </section>
    </aside>
  </div>
  <div class="toast" id="toast"></div>
  <dialog class="pdf-import-dialog" id="pdfImportDialog" aria-labelledby="pdfImportTitle">
    <div class="pdf-dialog-head"><h2 id="pdfImportTitle">PDF \u5bfc\u5165</h2></div>
    <div class="pdf-dialog-body">
      <div class="pdf-mode-group" role="group" aria-label="PDF \u6587\u5b57\u5bfc\u5165\u6a21\u5f0f">
        <button class="pdf-mode-option" type="button" data-pdf-import-mode="embedded-fonts" aria-pressed="true">\u5d4c\u5165\u539f\u5b57\u4f53</button>
        <button class="pdf-mode-option" type="button" data-pdf-import-mode="system-fonts" aria-pressed="false">\u7cfb\u7edf\u5b57\u4f53\u517c\u5bb9</button>
      </div>
    </div>
    <div class="pdf-dialog-actions">
      <button class="command-btn" id="pdfImportCancel" type="button">\u53d6\u6d88</button>
      <button class="command-btn primary" id="pdfImportConfirm" type="button">\u5bfc\u5165</button>
    </div>
  </dialog>
  <script>
    const palettes = __PALETTES__;
    const initialSvgText = __INITIAL_SVG_JSON__;
    const initialFileName = __INITIAL_FILE_NAME_JSON__;
    const figureHost = document.getElementById("figureHost");
    const figureRoot = figureHost.attachShadow({ mode: "open" });
    const figureStyle = document.createElement("style");
    figureStyle.textContent = `:host{display:block}svg[data-figurechange-root="true"]{display:block!important;width:100%!important;height:100%!important;max-width:none!important;background:#fff}text[data-figurechange-text-selected="true"],tspan[data-figurechange-text-selected="true"]{outline:1px solid #2f8580;outline-offset:2px;cursor:text}[data-figurechange-color-highlight="true"]{filter:drop-shadow(0 0 2px #ffffff) drop-shadow(0 0 3px #2f8580);opacity:.82}[data-figurechange-stroke-selected="true"]{filter:drop-shadow(0 0 1px #ffffff) drop-shadow(0 0 2px #315f75);opacity:.88}:host(.text-move-mode),:host(.layout-mode){touch-action:none}:host(.text-move-mode) text,:host(.text-move-mode) tspan{cursor:grab!important;pointer-events:all;user-select:none}:host(.text-dragging) text,:host(.text-dragging) tspan{cursor:grabbing!important}:host(.layout-mode) [data-figurechange-object]{cursor:move!important;pointer-events:all}:host(.object-dragging) [data-figurechange-object]{cursor:grabbing!important}:host(.stroke-edit-mode) path,:host(.stroke-edit-mode) rect,:host(.stroke-edit-mode) circle,:host(.stroke-edit-mode) ellipse,:host(.stroke-edit-mode) polygon,:host(.stroke-edit-mode) polyline,:host(.stroke-edit-mode) line,:host(.stroke-edit-mode) use{cursor:crosshair!important;pointer-events:all}`;
    figureRoot.append(figureStyle);
    const shell = document.getElementById("figureShell");
    const zoomStage = document.getElementById("zoomStage");
    const wrap = document.getElementById("canvasWrap");
    const sourceList = document.getElementById("sourceList");
    const paletteList = document.getElementById("paletteList");
    const selectedDot = document.getElementById("selectedDot");
    const selectedHex = document.getElementById("selectedHex");
    const selectedCount = document.getElementById("selectedCount");
    const status = document.getElementById("status");
    const undoBtn = document.getElementById("undoBtn");
    const redoBtn = document.getElementById("redoBtn");
    const toast = document.getElementById("toast");
    const replaceModeControl = document.getElementById("replaceMode");
    const gradientScopeControl = document.getElementById("gradientScope");
    const colorScopeControl = document.getElementById("colorScope");
    const sourceSearch = document.getElementById("sourceSearch");
    const sourcePrev = document.getElementById("sourcePrev");
    const sourceNext = document.getElementById("sourceNext");
    const sourcePageLabel = document.getElementById("sourcePage");
    const boardSizeMode = document.getElementById("boardSizeMode");
    const exportFormat = document.getElementById("exportFormat");
    const pdfPages = document.getElementById("pdfPages");
    const pdfPrev = document.getElementById("pdfPrev");
    const pdfNext = document.getElementById("pdfNext");
    const pdfPageLabel = document.getElementById("pdfPageLabel");
    const pdfImportDialog = document.getElementById("pdfImportDialog");
    const pdfImportConfirm = document.getElementById("pdfImportConfirm");
    const pdfImportCancel = document.getElementById("pdfImportCancel");
    const pdfImportModeButtons = [...document.querySelectorAll("[data-pdf-import-mode]")];
    const dropMask = document.getElementById("dropMask");
    const selectedTextLabel = document.getElementById("selectedTextLabel");
    const fontFamilyControl = document.getElementById("fontFamily");
    const fontSizeControl = document.getElementById("fontSize");
    const fontBoldButton = document.getElementById("fontBold");
    const fontItalicButton = document.getElementById("fontItalic");
    const textMoveButton = document.getElementById("textMove");
    const textScopeControl = document.getElementById("textScope");
    const fontResetButton = document.getElementById("fontReset");
    const selectedStrokeLabel = document.getElementById("selectedStrokeLabel");
    const strokeModeButton = document.getElementById("strokeMode");
    const strokeWidthControl = document.getElementById("strokeWidth");
    const strokeWidthDownButton = document.getElementById("strokeWidthDown");
    const strokeWidthUpButton = document.getElementById("strokeWidthUp");
    const strokeScopeControl = document.getElementById("strokeScope");
    const strokeResetButton = document.getElementById("strokeReset");
    const layoutModeButton = document.getElementById("layoutMode");
    const objectInput = document.getElementById("objectInput");
    const objectSelectionLabel = document.getElementById("objectSelectionLabel");
    const objectOverlay = document.getElementById("objectOverlay");
    const duplicateObjectButton = document.getElementById("duplicateObject");
    const deleteObjectButton = document.getElementById("deleteObject");
    const rotateLeftButton = document.getElementById("rotateLeft");
    const rotateRightButton = document.getElementById("rotateRight");
    const sendBackButton = document.getElementById("sendBack");
    const stepBackButton = document.getElementById("stepBack");
    const stepFrontButton = document.getElementById("stepFront");
    const bringFrontButton = document.getElementById("bringFront");
    const alignModeControl = document.getElementById("alignMode");
    const applyAlignButton = document.getElementById("applyAlign");
    const distributeHorizontalButton = document.getElementById("distributeHorizontal");
    const distributeVerticalButton = document.getElementById("distributeVertical");
    const fitArtworkButton = document.getElementById("fitArtwork");
    const colorCanvas = document.createElement("canvas").getContext("2d");
    const SOURCE_PAGE_SIZE = 180;
    const LARGE_FILE_BYTES = 40 * 1024 * 1024;
    const LARGE_ELEMENT_COUNT = 50000;
    const FIGURECHANGE_VERSION = "2.9.0";
    const PDF_SERVICE_PORT_START = 8768;
    const PDF_SERVICE_PORT_END = 8787;
    let PDF_API_BASE = "";
    let API_TOKEN = new URLSearchParams(location.search).get("token") || "";
    let pdfServicePromise = null;
    let pdfServiceHealth = null;
    let sourceColors = new Map();
    let sourceColorGroups = new Map();
    let sourceGradients = new Map();
    let sourcePaintServers = new Map();
    let selectedSource = null;
    let selectedColorGroupId = null;
    let selectedColorTarget = null;
    let selectedColorProperty = null;
    let selectedGradientId = null;
    let selectedGradientTarget = null;
    let selectedGradientProperty = null;
    let showAll = true;
    let sourcePageIndex = 0;
    let sourceQuery = "";
    let replaceMode = "fill";
    let colorScope = "group";
    let gradientScope = "all";
    let history = [];
    let future = [];
    let zoom = 1;
    let currentFileName = "fig2z.svg";
    let pdfDocumentId = null;
    let pdfPageCount = 0;
    let pdfPageNumber = 0;
    let pdfFileName = "";
    let pdfPageStates = new Map();
    let pdfDirtyPages = new Set();
    let pdfImportMode = "embedded-fonts";
    let pendingPdfFile = null;
    let busy = false;
    let selectedTextElement = null;
    let textScope = "current";
    let textMoveMode = false;
    let textDragState = null;
    let suppressFigureClick = false;
    let fontSizeApplyTimer = null;
    let layoutMode = false;
    let selectedObjects = [];
    let objectPointerState = null;
    let objectSerial = 0;
    let colorGroupSerial = 0;
    let strokeGroupSerial = 0;
    let strokeWidthGroups = new Map();
    let selectedStrokeElement = null;
    let selectedStrokeGroupId = null;
    let strokeScope = "current";
    let strokeEditMode = false;
    const originalTextStyles = new WeakMap();
    const originalTextGeometry = new WeakMap();
    const originalStrokeStyles = new WeakMap();

    function activeSvg() { return figureRoot.querySelector("svg"); }

    function setActiveSvg(svg) {
      svg.querySelectorAll('svg[data-figurechange-root="true"]').forEach(element => element.removeAttribute("data-figurechange-root"));
      svg.setAttribute("data-figurechange-root", "true");
      figureRoot.replaceChildren(figureStyle, svg);
      if (objectOverlay) objectOverlay.hidden = true;
    }

    function dropPrompt() {
      return layoutMode ? "\u677e\u5f00\u4ee5\u6dfb\u52a0 SVG / PDF \u56fe\u5c42" : "\u677e\u5f00\u4ee5\u5bfc\u5165 SVG / PDF";
    }

    function setBusy(value, message = "\u6b63\u5728\u5904\u7406\u2026") {
      busy = value;
      shell.classList.toggle("busy", value);
      dropMask.textContent = value ? message : dropPrompt();
      document.getElementById("figureInput").disabled = value;
      document.getElementById("exportFigure").disabled = value;
      pdfImportConfirm.disabled = value;
      pdfPrev.disabled = value || pdfPageNumber <= 1;
      pdfNext.disabled = value || pdfPageNumber >= pdfPageCount;
      updateTextControls();
      updateStrokeControls();
      updateLayoutControls();
    }

    function fileStem(name = currentFileName) {
      return String(name || "figure").replace(/\.(?:svg|pdf)$/i, "");
    }

    function exportStem() {
      const stem = fileStem(pdfDocumentId ? pdfFileName : currentFileName);
      return pdfDocumentId ? `${stem}_page_${pdfPageNumber}` : stem;
    }

    function updateFileMeta() {
      document.getElementById("fileName").textContent = pdfDocumentId
        ? `${pdfFileName}  ${pdfPageNumber}/${pdfPageCount}`
        : currentFileName;
      pdfPages.hidden = !pdfDocumentId || pdfPageCount <= 1;
      pdfPageLabel.textContent = `${pdfPageNumber || 1} / ${pdfPageCount || 1}`;
      pdfPrev.disabled = busy || pdfPageNumber <= 1;
      pdfNext.disabled = busy || pdfPageNumber >= pdfPageCount;
    }

    function serializeActiveSvg() {
      const clone = cleanClone();
      return `<?xml version="1.0" encoding="UTF-8"?>\n${new XMLSerializer().serializeToString(clone)}`;
    }

    function storeCurrentPdfPage() {
      if (pdfDocumentId && pdfPageNumber && pdfDirtyPages.has(pdfPageNumber) && activeSvg()) {
        pdfPageStates.set(pdfPageNumber, {
          svg: activeSvg(),
          history,
          future,
          selectedSource,
          selectedColorGroupId,
          selectedColorTarget,
          selectedColorProperty,
          selectedGradientId,
          selectedGradientTarget,
          selectedGradientProperty,
           selectedTextElement,
           textScope,
           selectedStrokeElement,
           selectedStrokeGroupId,
           strokeScope,
           strokeEditMode,
           selectedObjects: [...selectedObjects],
           layoutMode,
          sourcePageIndex,
          sourceQuery,
          showAll,
          replaceMode,
          colorScope,
          gradientScope,
          zoom
        });
      }
    }

    function markPdfPageDirty() {
      if (pdfDocumentId && pdfPageNumber) pdfDirtyPages.add(pdfPageNumber);
    }

    function resetPdfState(releaseServerDocument = true) {
      const oldDocumentId = pdfDocumentId;
      pdfDocumentId = null;
      pdfPageCount = 0;
      pdfPageNumber = 0;
      pdfFileName = "";
      pdfPageStates = new Map();
      pdfDirtyPages = new Set();
      pdfPages.hidden = true;
      if (releaseServerDocument && oldDocumentId) {
        fetch(`${PDF_API_BASE}/api/pdf/document?id=${encodeURIComponent(oldDocumentId)}`, {
          method: "DELETE",
          headers: apiHeaders(),
          keepalive: true
        }).catch(() => {});
      }
    }

    function apiHeaders(headers = {}) {
      return API_TOKEN ? { ...headers, "X-Figurechange-Token": API_TOKEN } : headers;
    }

    async function discoverPdfService() {
      if (location.protocol !== "file:") {
        const response = await fetch("/api/health", { cache: "no-store" });
        if (!response.ok) throw new Error("PDF service health check failed");
        const health = await response.json();
        if (health.service !== "figure-palette-mapper-pdf-v2" || health.version !== FIGURECHANGE_VERSION) {
          throw new Error("Figurechange version mismatch");
        }
        API_TOKEN = health.token || API_TOKEN;
        pdfServiceHealth = health;
        return;
      }

      for (const host of ["localhost", "127.0.0.1"]) {
        for (let port = PDF_SERVICE_PORT_START; port <= PDF_SERVICE_PORT_END; port += 1) {
          const base = `http://${host}:${port}`;
          try {
            const response = await fetch(`${base}/api/health`, { cache: "no-store", mode: "cors" });
            if (!response.ok) continue;
            const health = await response.json();
            if (
              health.service === "figure-palette-mapper-pdf-v2"
              && health.version === FIGURECHANGE_VERSION
              && health.token
            ) {
              PDF_API_BASE = base;
              API_TOKEN = health.token;
              pdfServiceHealth = health;
              return;
            }
          } catch (_) {}
        }
      }
      throw new Error("未找到当前版本的 Figurechange PDF 服务，请双击“启动Figurechange”后重试");
    }

    async function ensurePdfService() {
      if (API_TOKEN && pdfServiceHealth && (location.protocol !== "file:" || PDF_API_BASE)) return;
      if (!pdfServicePromise) {
        pdfServicePromise = discoverPdfService().catch(error => {
          pdfServicePromise = null;
          throw error;
        });
      }
      await pdfServicePromise;
    }

    async function responseError(response, fallback) {
      try {
        const payload = await response.json();
        return payload.message || fallback;
      } catch (_) {
        return fallback;
      }
    }

    function selectPdfImportMode(mode) {
      pdfImportMode = mode === "system-fonts" ? "system-fonts" : "embedded-fonts";
      pdfImportModeButtons.forEach(button => {
        button.setAttribute("aria-pressed", String(button.dataset.pdfImportMode === pdfImportMode));
      });
      try { localStorage.setItem("figurechange-pdf-import-mode", pdfImportMode); } catch (_) {}
    }

    function requestPdfImport(file) {
      pendingPdfFile = file;
      if (typeof pdfImportDialog.showModal === "function") {
        pdfImportDialog.showModal();
      } else {
        openPdfFile(file, pdfImportMode);
        pendingPdfFile = null;
      }
    }

    function normalizeColor(value) {
      if (!value || value === "none" || value === "transparent" || value.startsWith("url(")) return null;
      colorCanvas.fillStyle = "#000000";
      colorCanvas.fillStyle = value;
      let normalized = colorCanvas.fillStyle;
      if (normalized.startsWith("#")) {
        if (normalized.length === 4) normalized = "#" + normalized.slice(1).split("").map(x => x + x).join("");
        return normalized.toUpperCase();
      }
      const match = normalized.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?/);
      if (!match) return null;
      const rgb = "#" + [match[1], match[2], match[3]].map(x => Number(x).toString(16).padStart(2, "0")).join("").toUpperCase();
      const alpha = match[4] === undefined ? 1 : Math.max(0, Math.min(1, Number(match[4])));
      if (alpha <= 0) return null;
      return alpha < 1 ? rgb + Math.round(alpha * 255).toString(16).padStart(2, "0").toUpperCase() : rgb;
    }

    function targetWithSourceAlpha(target, source) {
      return source && source.length === 9 ? target.slice(0, 7) + source.slice(7) : target.slice(0, 7);
    }

    function paintServerId(value) {
      const match = String(value || "").match(/url\(\s*["']?[^)]*#([^)'"\s]+)["']?\s*\)/i);
      if (!match) return null;
      try { return decodeURIComponent(match[1]); } catch (_) { return match[1]; }
    }

    function gradientHrefId(element) {
      const value = element.getAttribute("href") || element.getAttribute("xlink:href") || element.getAttributeNS("http://www.w3.org/1999/xlink", "href");
      return String(value || "").trim().startsWith("#") ? String(value).trim().slice(1) : null;
    }

    function parseStopOffset(value, fallback) {
      const text = String(value ?? "").trim();
      if (!text) return fallback;
      const number = Number.parseFloat(text);
      if (!Number.isFinite(number)) return fallback;
      return Math.max(0, Math.min(1, text.endsWith("%") ? number / 100 : number));
    }

    function stopInfo(element, index, count) {
      const style = getComputedStyle(element);
      const color = normalizeColor(style.stopColor || element.getAttribute("stop-color")) || "#000000";
      const opacityValue = style.stopOpacity || element.getAttribute("stop-opacity") || "1";
      const opacityNumber = Number.parseFloat(opacityValue);
      const opacity = Math.max(0, Math.min(1, Number.isFinite(opacityNumber) ? opacityNumber : 1));
      return {
        element,
        color,
        opacity,
        offset: parseStopOffset(element.getAttribute("offset"), count <= 1 ? 0 : index / (count - 1))
      };
    }

    function colorWithOpacity(color, opacity) {
      const baseAlpha = color.length === 9 ? parseInt(color.slice(7), 16) / 255 : 1;
      const alpha = Math.round(Math.max(0, Math.min(1, baseAlpha * opacity)) * 255).toString(16).padStart(2, "0").toUpperCase();
      return color.slice(0, 7) + alpha;
    }

    function gradientPreviewCss(type, stops) {
      const marks = stops.map(stop => `${colorWithOpacity(stop.color, stop.opacity)} ${(stop.offset * 100).toFixed(2)}%`).join(", ");
      if (!marks) return "#FFFFFF";
      return type === "radialGradient" ? `radial-gradient(circle, ${marks})` : `linear-gradient(90deg, ${marks})`;
    }

    function buildGradientIndex(svg) {
      const definitions = new Map();
      svg.querySelectorAll("linearGradient[id], radialGradient[id]").forEach(element => definitions.set(element.id, element));
      const identifiedElements = new Map();
      svg.querySelectorAll("[id]").forEach(element => identifiedElements.set(element.id, element));
      sourcePaintServers = new Map();

      const resolveStops = (element, seen = new Set()) => {
        if (!element || seen.has(element)) return [];
        seen.add(element);
        const direct = [...element.children].filter(child => child.localName === "stop");
        if (direct.length) return direct;
        return resolveStops(definitions.get(gradientHrefId(element)), seen);
      };

      const index = new Map();
      definitions.forEach((element, id) => {
        if (element.dataset.figurechangeGradientRole === "mask") return;
        const stopElements = resolveStops(element);
        const stops = stopElements.map((stop, stopIndex) => stopInfo(stop, stopIndex, stopElements.length));
        const linkGroup = element.dataset.figurechangeGradientLinkGroup || "";
        const linkRoot = element.ownerSVGElement || svg;
        const linked = linkGroup
          ? [...linkRoot.querySelectorAll("[data-figurechange-gradient-link-group]")].filter(node => {
              if (node.dataset.figurechangeGradientLinkGroup !== linkGroup) return false;
              return Number.isFinite(Number.parseFloat(node.dataset.figurechangeGradientOffset));
            }).map(node => ({
              element: node,
              offset: Math.max(0, Math.min(1, Number.parseFloat(node.dataset.figurechangeGradientOffset))),
              original: normalizeColor(node.dataset.figurechangeGradientOriginal)
            }))
          : [];
        index.set(id, {
          id,
          element,
          type: element.localName,
          stops,
          linked,
          users: [],
          css: gradientPreviewCss(element.localName, stops)
        });
      });

      svg.querySelectorAll("path, rect, circle, ellipse, polygon, polyline, line, text, tspan, use, g").forEach(element => {
        const style = getComputedStyle(element);
        ["fill", "stroke"].forEach(property => {
          const id = paintServerId(style[property]);
          if (id && index.has(id)) index.get(id).users.push({ element, property });
        });
      });

      const collectNestedGradients = (element, seen = new Set(), found = new Set()) => {
        if (!element || seen.has(element)) return found;
        seen.add(element);
        [element, ...element.querySelectorAll("*")].forEach(node => {
          const style = getComputedStyle(node);
          [style.fill, style.stroke, node.getAttribute("fill"), node.getAttribute("stroke")].forEach(value => {
            const id = paintServerId(value);
            if (id && index.has(id)) found.add(id);
            else if (id && identifiedElements.has(id)) collectNestedGradients(identifiedElements.get(id), seen, found);
          });
          const hrefId = gradientHrefId(node);
          if (hrefId && identifiedElements.has(hrefId)) collectNestedGradients(identifiedElements.get(hrefId), seen, found);
        });
        return found;
      };
      svg.querySelectorAll("pattern[id]").forEach(pattern => {
        const nested = collectNestedGradients(pattern);
        if (nested.size === 1) sourcePaintServers.set(pattern.id, [...nested][0]);
      });

      return new Map([...index].filter(([_id, gradient]) => gradient.users.length && gradient.stops.length));
    }

    function parseSvgLength(value) {
      const match = String(value || "").trim().match(/^([-+]?\d*\.?\d+)\s*(px|pt|pc|in|cm|mm|q)?$/i);
      if (!match) return null;
      const number = Number(match[1]);
      const factors = { px: 1, pt: 96 / 72, pc: 16, in: 96, cm: 96 / 2.54, mm: 96 / 25.4, q: 96 / 101.6 };
      return number * factors[(match[2] || "px").toLowerCase()];
    }

    function svgGeometry(svg) {
      const values = (svg.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
      const validViewBox = values.length === 4 && values.every(Number.isFinite) && values[2] > 0 && values[3] > 0;
      const width = parseSvgLength(svg.getAttribute("width"));
      const height = parseSvgLength(svg.getAttribute("height"));
      const naturalWidth = width || (validViewBox ? values[2] : 1000);
      const naturalHeight = height || (validViewBox ? values[3] : 700);
      return {
        viewBox: validViewBox ? values : [0, 0, naturalWidth, naturalHeight],
        naturalWidth,
        naturalHeight,
        aspect: validViewBox ? values[2] / values[3] : naturalWidth / naturalHeight
      };
    }

    function objectNumber(element, name, fallback) {
      const value = Number(element.getAttribute(name));
      return Number.isFinite(value) ? value : fallback;
    }

    function objectState(element) {
      return {
        x: objectNumber(element, "data-fc-x", 0),
        y: objectNumber(element, "data-fc-y", 0),
        width: Math.max(.001, objectNumber(element, "data-fc-width", 1)),
        height: Math.max(.001, objectNumber(element, "data-fc-height", 1)),
        scaleX: Math.max(.001, objectNumber(element, "data-fc-scale-x", 1)),
        scaleY: Math.max(.001, objectNumber(element, "data-fc-scale-y", 1)),
        rotation: objectNumber(element, "data-fc-rotation", 0)
      };
    }

    function objectTransform(state) {
      return `translate(${formatSvgNumber(state.x)} ${formatSvgNumber(state.y)}) rotate(${formatSvgNumber(state.rotation)}) scale(${formatSvgNumber(state.scaleX)} ${formatSvgNumber(state.scaleY)}) translate(${formatSvgNumber(-state.width / 2)} ${formatSvgNumber(-state.height / 2)})`;
    }

    function objectStateValues(state) {
      return {
        "data-fc-x": formatSvgNumber(state.x),
        "data-fc-y": formatSvgNumber(state.y),
        "data-fc-width": formatSvgNumber(state.width),
        "data-fc-height": formatSvgNumber(state.height),
        "data-fc-scale-x": formatSvgNumber(state.scaleX),
        "data-fc-scale-y": formatSvgNumber(state.scaleY),
        "data-fc-rotation": formatSvgNumber(state.rotation),
        transform: objectTransform(state)
      };
    }

    function writeObjectState(element, state) {
      Object.entries(objectStateValues(state)).forEach(([name, value]) => element.setAttribute(name, value));
    }

    function objectStateChanges(element, nextState) {
      return Object.entries(objectStateValues(nextState)).map(([name, value]) => attributeChange(element, name, value)).filter(Boolean);
    }

    function objectBounds(element, overrideState = null) {
      const state = overrideState || objectState(element);
      const halfWidth = state.width * state.scaleX / 2;
      const halfHeight = state.height * state.scaleY / 2;
      const angle = state.rotation * Math.PI / 180;
      const cosine = Math.cos(angle);
      const sine = Math.sin(angle);
      const points = [
        [-halfWidth, -halfHeight], [halfWidth, -halfHeight],
        [halfWidth, halfHeight], [-halfWidth, halfHeight]
      ].map(([x, y]) => ({ x: state.x + x * cosine - y * sine, y: state.y + x * sine + y * cosine }));
      const xs = points.map(point => point.x);
      const ys = points.map(point => point.y);
      return { minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys), points };
    }

    function compositionObjects() {
      const svg = activeSvg();
      return svg ? [...svg.children].filter(element => element.hasAttribute && element.hasAttribute("data-figurechange-object")) : [];
    }

    function unionObjectBounds(objects) {
      const bounds = objects.map(object => objectBounds(object));
      if (!bounds.length) return null;
      return {
        minX: Math.min(...bounds.map(item => item.minX)),
        maxX: Math.max(...bounds.map(item => item.maxX)),
        minY: Math.min(...bounds.map(item => item.minY)),
        maxY: Math.max(...bounds.map(item => item.maxY))
      };
    }

    function setSelectedObjects(objects) {
      selectedObjects.forEach(object => object.removeAttribute("data-figurechange-object-selected"));
      selectedObjects = [...new Set(objects || [])].filter(object => object && object.isConnected && object.hasAttribute("data-figurechange-object"));
      selectedObjects.forEach(object => object.setAttribute("data-figurechange-object-selected", "true"));
      if (selectedObjects.length) setSelectedText(null);
      updateLayoutControls();
      requestAnimationFrame(updateObjectOverlay);
    }

    function updateLayoutControls() {
      const count = selectedObjects.filter(object => object.isConnected).length;
      if (count !== selectedObjects.length) selectedObjects = selectedObjects.filter(object => object.isConnected);
      objectSelectionLabel.textContent = count
        ? (count === 1 ? (selectedObjects[0].getAttribute("data-fc-name") || "1 \u4e2a\u56fe\u5c42") : `\u5df2\u9009 ${count} \u4e2a\u56fe\u5c42`)
        : "\u672a\u9009\u62e9\u56fe\u5c42";
      layoutModeButton.setAttribute("aria-pressed", String(layoutMode));
      const hasSelection = count > 0 && !busy;
      [duplicateObjectButton, deleteObjectButton, rotateLeftButton, rotateRightButton, sendBackButton, stepBackButton, stepFrontButton, bringFrontButton].forEach(button => { button.disabled = !hasSelection; });
      alignModeControl.disabled = count < 2 || busy;
      applyAlignButton.disabled = count < 2 || busy;
      distributeHorizontalButton.disabled = count < 3 || busy;
      distributeVerticalButton.disabled = count < 3 || busy;
      fitArtworkButton.disabled = !compositionObjects().length || busy;
      objectInput.disabled = busy;
    }

    function unbindFigureInteractions(svg) {
      if (!svg) return;
      svg.removeEventListener("click", selectFromFigure);
      svg.removeEventListener("pointerdown", beginTextDrag);
      svg.removeEventListener("pointermove", continueTextDrag);
      svg.removeEventListener("pointerup", finishTextDrag);
      svg.removeEventListener("pointercancel", cancelTextDrag);
      svg.removeEventListener("pointerdown", beginObjectPointer);
      svg.removeEventListener("pointermove", continueObjectPointer);
      svg.removeEventListener("pointerup", finishObjectPointer);
      svg.removeEventListener("pointercancel", cancelObjectPointer);
    }

    function ensureCompositionRoot() {
      const current = activeSvg();
      if (!current || current.getAttribute("data-figurechange-canvas") === "true") return current;
      const geometry = svgGeometry(current);
      const [viewX, viewY, viewWidth, viewHeight] = geometry.viewBox;
      const hasArtwork = [...current.children].some(child => !["defs", "style", "metadata", "title", "desc"].includes(child.localName));
      if (!hasArtwork) {
        current.setAttribute("data-figurechange-canvas", "true");
        return current;
      }
      unbindFigureInteractions(current);
      const canvas = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      canvas.setAttribute("xmlns", "http://www.w3.org/2000/svg");
      canvas.setAttribute("width", current.getAttribute("width") || formatSvgNumber(geometry.naturalWidth));
      canvas.setAttribute("height", current.getAttribute("height") || formatSvgNumber(geometry.naturalHeight));
      canvas.setAttribute("viewBox", geometry.viewBox.map(formatSvgNumber).join(" "));
      canvas.setAttribute("data-figurechange-canvas", "true");
      const wrapper = document.createElementNS("http://www.w3.org/2000/svg", "g");
      wrapper.setAttribute("data-figurechange-object", "true");
      wrapper.setAttribute("data-fc-name", currentFileName || "figure.svg");
      current.setAttribute("x", "0");
      current.removeAttribute("data-figurechange-root");
      current.setAttribute("y", "0");
      current.setAttribute("width", formatSvgNumber(viewWidth));
      current.setAttribute("height", formatSvgNumber(viewHeight));
      current.setAttribute("preserveAspectRatio", "xMidYMid meet");
      wrapper.appendChild(current);
      writeObjectState(wrapper, { x: viewX + viewWidth / 2, y: viewY + viewHeight / 2, width: viewWidth, height: viewHeight, scaleX: 1, scaleY: 1, rotation: 0 });
      canvas.appendChild(wrapper);
      setActiveSvg(canvas);
      bindFigureInteractions(canvas);
      return canvas;
    }

    function setLayoutMode(enabled) {
      if (!enabled) cancelObjectPointer();
      layoutMode = Boolean(enabled);
      if (layoutMode) {
        setTextMoveMode(false);
        setStrokeEditMode(false);
        ensureCompositionRoot();
        if (!selectedObjects.length && compositionObjects().length === 1) setSelectedObjects([compositionObjects()[0]]);
      }
      figureHost.classList.toggle("layout-mode", layoutMode);
      if (!layoutMode) setSelectedObjects([]);
      if (!busy) dropMask.textContent = dropPrompt();
      updateLayoutControls();
      updateObjectOverlay();
    }

    function uniqueObjectPrefix() {
      objectSerial += 1;
      return `fc-${Date.now().toString(36)}-${objectSerial}-`;
    }

    function escapeRegExp(value) {
      return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }

    function remapSvgIds(root, prefix = uniqueObjectPrefix()) {
      const idMap = new Map();
      [root, ...root.querySelectorAll("[id]")].forEach(element => {
        const oldId = element.getAttribute("id");
        if (!oldId || idMap.has(oldId)) return;
        const cleanId = oldId.replace(/[^A-Za-z0-9_.-]/g, "-");
        idMap.set(oldId, `${prefix}${cleanId}`);
        element.setAttribute("id", idMap.get(oldId));
      });
      if (!idMap.size) return idMap;
      const replaceReferences = value => {
        let result = String(value || "");
        idMap.forEach((newId, oldId) => {
          const escaped = escapeRegExp(oldId);
          result = result.replace(new RegExp(`url\\(\\s*(["']?)#${escaped}\\1\\s*\\)`, "g"), `url(#${newId})`);
          if (result === `#${oldId}`) result = `#${newId}`;
        });
        return result;
      };
      [root, ...root.querySelectorAll("*")].forEach(element => {
        [...element.attributes].forEach(attribute => {
          if (attribute.name === "id") return;
          const nextValue = replaceReferences(attribute.value);
          if (nextValue !== attribute.value) element.setAttribute(attribute.name, nextValue);
        });
        if (element.localName === "style" && element.textContent) {
          let css = replaceReferences(element.textContent);
          idMap.forEach((newId, oldId) => {
            const escaped = escapeRegExp(oldId);
            css = css.replace(new RegExp(`(^|[}\\s,])#${escaped}(?=\\s*[{.:\\[])`, "gm"), `$1#${newId}`);
          });
          element.textContent = css;
        }
      });
      return idMap;
    }

    function remapColorGroupIds(root) {
      const groupMap = new Map();
      const lineGroupMap = new Map();
      [root, ...root.querySelectorAll("*")].forEach(element => {
        Object.values(COLOR_GROUP_ATTRIBUTES).forEach(attribute => {
          const oldGroup = element.getAttribute(attribute);
          if (!oldGroup) return;
          if (!groupMap.has(oldGroup)) groupMap.set(oldGroup, nextColorGroupId());
          element.setAttribute(attribute, groupMap.get(oldGroup));
        });
        const oldLineGroup = element.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE);
        if (oldLineGroup) {
          if (!lineGroupMap.has(oldLineGroup)) lineGroupMap.set(oldLineGroup, nextStrokeGroupId());
          element.setAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE, lineGroupMap.get(oldLineGroup));
        }
      });
      return groupMap;
    }

    function createCompositionObject(importedSvg, name) {
      const canvas = ensureCompositionRoot();
      const canvasGeometry = svgGeometry(canvas);
      const geometry = svgGeometry(importedSvg);
      const [, , width, height] = geometry.viewBox;
      remapSvgIds(importedSvg);
      remapColorGroupIds(importedSvg);
      importedSvg.setAttribute("x", "0");
      importedSvg.setAttribute("y", "0");
      importedSvg.setAttribute("width", formatSvgNumber(width));
      importedSvg.setAttribute("height", formatSvgNumber(height));
      importedSvg.setAttribute("preserveAspectRatio", importedSvg.getAttribute("preserveAspectRatio") || "xMidYMid meet");
      const wrapper = document.createElementNS("http://www.w3.org/2000/svg", "g");
      wrapper.setAttribute("data-figurechange-object", "true");
      wrapper.setAttribute("data-fc-name", name || "figure.svg");
      wrapper.appendChild(importedSvg);
      const [viewX, viewY, canvasWidth, canvasHeight] = canvasGeometry.viewBox;
      const fitScale = Math.min(1, canvasWidth * .72 / width, canvasHeight * .72 / height);
      const offset = Math.min(36, compositionObjects().length * 12);
      writeObjectState(wrapper, {
        x: viewX + canvasWidth / 2 + offset,
        y: viewY + canvasHeight / 2 + offset,
        width,
        height,
        scaleX: fitScale,
        scaleY: fitScale,
        rotation: 0
      });
      return wrapper;
    }

    function addSvgObject(svg, name) {
      const canvas = ensureCompositionRoot();
      const object = createCompositionObject(svg, name);
      setLayoutMode(true);
      const before = captureSelection();
      const after = { ...before, objects: [object], layoutMode: true };
      commitChanges([insertionChange(object, canvas)], before, after, `\u5df2\u6dfb\u52a0 ${name || "SVG"}`);
      return object;
    }

    function updateObjectOverlay() {
      const svg = activeSvg();
      const objects = selectedObjects.filter(object => object.isConnected);
      if (!layoutMode || !svg || !objects.length) {
        objectOverlay.hidden = true;
        return;
      }
      const matrix = svg.getScreenCTM && svg.getScreenCTM();
      if (!matrix) { objectOverlay.hidden = true; return; }
      const shellRect = shell.getBoundingClientRect();
      objectOverlay.hidden = false;
      objectOverlay.classList.toggle("multi", objects.length > 1);
      if (objects.length === 1) {
        const state = objectState(objects[0]);
        const center = new DOMPoint(state.x, state.y).matrixTransform(matrix);
        const xScale = Math.hypot(matrix.a, matrix.b);
        const yScale = Math.hypot(matrix.c, matrix.d);
        const rootAngle = Math.atan2(matrix.b, matrix.a) * 180 / Math.PI;
        objectOverlay.style.left = `${(center.x - shellRect.left) / zoom}px`;
        objectOverlay.style.top = `${(center.y - shellRect.top) / zoom}px`;
        objectOverlay.style.width = `${Math.max(2, state.width * state.scaleX * xScale / zoom)}px`;
        objectOverlay.style.height = `${Math.max(2, state.height * state.scaleY * yScale / zoom)}px`;
        objectOverlay.style.transform = `translate(-50%, -50%) rotate(${state.rotation + rootAngle}deg)`;
        return;
      }
      const bounds = unionObjectBounds(objects);
      const topLeft = new DOMPoint(bounds.minX, bounds.minY).matrixTransform(matrix);
      const bottomRight = new DOMPoint(bounds.maxX, bounds.maxY).matrixTransform(matrix);
      objectOverlay.style.left = `${(Math.min(topLeft.x, bottomRight.x) - shellRect.left) / zoom}px`;
      objectOverlay.style.top = `${(Math.min(topLeft.y, bottomRight.y) - shellRect.top) / zoom}px`;
      objectOverlay.style.width = `${Math.max(2, Math.abs(bottomRight.x - topLeft.x) / zoom)}px`;
      objectOverlay.style.height = `${Math.max(2, Math.abs(bottomRight.y - topLeft.y) / zoom)}px`;
      objectOverlay.style.transform = "none";
    }

    function releaseObjectPointer(state) {
      const captureElement = state && (state.captureElement || state.svg);
      if (!captureElement || typeof captureElement.releasePointerCapture !== "function") return;
      try {
        if (captureElement.hasPointerCapture(state.pointerId)) captureElement.releasePointerCapture(state.pointerId);
      } catch (_) {}
    }

    function topLevelObjectFromTarget(target, svg) {
      let element = target instanceof Element ? target : null;
      while (element && element.parentElement && element.parentElement !== svg) element = element.parentElement;
      return element && element.parentElement === svg && element.hasAttribute("data-figurechange-object") ? element : null;
    }

    function beginObjectPointer(event) {
      if (!layoutMode || busy || event.button !== 0 || event.isPrimary === false || objectPointerState) return;
      const svg = event.currentTarget;
      const object = topLevelObjectFromTarget(event.target, svg);
      const additive = event.shiftKey || event.ctrlKey || event.metaKey;
      if (!object || object.parentElement !== svg) {
        if (!additive) setSelectedObjects([]);
        return;
      }
      if (additive) {
        setSelectedObjects(selectedObjects.includes(object) ? selectedObjects.filter(item => item !== object) : [...selectedObjects, object]);
      } else if (!selectedObjects.includes(object)) {
        setSelectedObjects([object]);
      }
      if (!selectedObjects.includes(object)) { event.preventDefault(); return; }
      const startPoint = pointerPointInParent(svg, event);
      if (!startPoint) return;
      objectPointerState = {
        type: "move",
        svg,
        captureElement: svg,
        pointerId: event.pointerId,
        startPoint,
        startClientX: event.clientX,
        startClientY: event.clientY,
        originals: selectedObjects.map(element => ({ element, state: objectState(element) })),
        before: captureSelection(),
        moved: false
      };
      figureHost.classList.add("object-dragging");
      try { svg.setPointerCapture(event.pointerId); } catch (_) {}
      event.preventDefault();
    }

    function beginObjectHandle(event) {
      if (!layoutMode || busy || selectedObjects.length !== 1 || objectPointerState || event.button !== 0) return;
      const svg = activeSvg();
      const point = pointerPointInParent(svg, event);
      if (!point) return;
      const element = selectedObjects[0];
      const state = objectState(element);
      const type = event.target.hasAttribute("data-handle") ? "resize" : "rotate";
      const angle = state.rotation * Math.PI / 180;
      const dx = point.x - state.x;
      const dy = point.y - state.y;
      objectPointerState = {
        type,
        handle: event.target.getAttribute("data-handle"),
        svg,
        captureElement: event.target,
        pointerId: event.pointerId,
        startPoint: point,
        startClientX: event.clientX,
        startClientY: event.clientY,
        startLocalX: dx * Math.cos(angle) + dy * Math.sin(angle),
        startLocalY: -dx * Math.sin(angle) + dy * Math.cos(angle),
        startAngle: Math.atan2(dy, dx) * 180 / Math.PI,
        originals: [{ element, state }],
        before: captureSelection(),
        moved: false
      };
      figureHost.classList.add("object-dragging");
      try { event.target.setPointerCapture(event.pointerId); } catch (_) {}
      event.stopPropagation();
      event.preventDefault();
    }

    function continueObjectPointer(event) {
      const pointer = objectPointerState;
      if (!pointer || event.pointerId !== pointer.pointerId) return;
      const point = pointerPointInParent(pointer.svg, event);
      if (!point) return;
      const distance = Math.hypot(event.clientX - pointer.startClientX, event.clientY - pointer.startClientY);
      if (!pointer.moved && distance < 2) return;
      pointer.moved = true;
      if (pointer.type === "move") {
        let dx = point.x - pointer.startPoint.x;
        let dy = point.y - pointer.startPoint.y;
        if (event.shiftKey) {
          if (Math.abs(dx) >= Math.abs(dy)) dy = 0;
          else dx = 0;
        }
        pointer.originals.forEach(item => writeObjectState(item.element, { ...item.state, x: item.state.x + dx, y: item.state.y + dy }));
      } else if (pointer.type === "rotate") {
        const item = pointer.originals[0];
        const angle = Math.atan2(point.y - item.state.y, point.x - item.state.x) * 180 / Math.PI;
        let rotation = item.state.rotation + angle - pointer.startAngle;
        if (event.shiftKey) rotation = Math.round(rotation / 15) * 15;
        writeObjectState(item.element, { ...item.state, rotation });
      } else {
        const item = pointer.originals[0];
        const angle = item.state.rotation * Math.PI / 180;
        const dx = point.x - item.state.x;
        const dy = point.y - item.state.y;
        const localX = dx * Math.cos(angle) + dy * Math.sin(angle);
        const localY = -dx * Math.sin(angle) + dy * Math.cos(angle);
        const horizontal = /[ew]/.test(pointer.handle || "");
        const vertical = /[ns]/.test(pointer.handle || "");
        let scaleX = item.state.scaleX;
        let scaleY = item.state.scaleY;
        if (horizontal && vertical && !event.shiftKey) {
          const ratioX = Math.abs(pointer.startLocalX) > 1e-8 ? Math.abs(localX / pointer.startLocalX) : 1;
          const ratioY = Math.abs(pointer.startLocalY) > 1e-8 ? Math.abs(localY / pointer.startLocalY) : 1;
          const ratio = Math.max(.02, Math.max(ratioX, ratioY));
          scaleX = item.state.scaleX * ratio;
          scaleY = item.state.scaleY * ratio;
        } else {
          if (horizontal) scaleX = item.state.scaleX * Math.max(.02, Math.abs(localX / (pointer.startLocalX || 1)));
          if (vertical) scaleY = item.state.scaleY * Math.max(.02, Math.abs(localY / (pointer.startLocalY || 1)));
        }
        writeObjectState(item.element, { ...item.state, scaleX: Math.min(1000, scaleX), scaleY: Math.min(1000, scaleY) });
      }
      updateObjectOverlay();
      event.preventDefault();
    }

    function finishObjectPointer(event) {
      const pointer = objectPointerState;
      if (!pointer || event.pointerId !== pointer.pointerId) return;
      if (pointer.moved) continueObjectPointer(event);
      objectPointerState = null;
      figureHost.classList.remove("object-dragging");
      releaseObjectPointer(pointer);
      if (!pointer.moved) return;
      const liveStates = pointer.originals.map(item => ({ element: item.element, state: objectState(item.element) }));
      pointer.originals.forEach(item => writeObjectState(item.element, item.state));
      const changes = liveStates.flatMap(item => objectStateChanges(item.element, item.state));
      suppressFigureClick = true;
      setTimeout(() => { suppressFigureClick = false; }, 0);
      commitChanges(changes, pointer.before, { ...pointer.before, objects: [...selectedObjects], layoutMode: true }, pointer.type === "move" ? "\u56fe\u5c42\u5df2\u79fb\u52a8" : (pointer.type === "rotate" ? "\u56fe\u5c42\u5df2\u65cb\u8f6c" : "\u56fe\u5c42\u5df2\u7f29\u653e"));
      event.preventDefault();
    }

    function cancelObjectPointer() {
      const pointer = objectPointerState;
      if (!pointer) return;
      objectPointerState = null;
      pointer.originals.forEach(item => { if (item.element.isConnected) writeObjectState(item.element, item.state); });
      figureHost.classList.remove("object-dragging");
      releaseObjectPointer(pointer);
      updateObjectOverlay();
    }

    function commitObjectUpdates(updates, message) {
      const before = captureSelection();
      const changes = updates.flatMap(({ element, state }) => objectStateChanges(element, state));
      if (!changes.length) { showToast("\u56fe\u5c42\u4f4d\u7f6e\u672a\u53d8\u5316"); return false; }
      return commitChanges(changes, before, { ...before, objects: [...selectedObjects], layoutMode: true }, message);
    }

    function rotateSelected(delta) {
      commitObjectUpdates(selectedObjects.map(element => {
        const state = objectState(element);
        return { element, state: { ...state, rotation: state.rotation + delta } };
      }), delta < 0 ? "\u56fe\u5c42\u5df2\u5411\u5de6\u65cb\u8f6c" : "\u56fe\u5c42\u5df2\u5411\u53f3\u65cb\u8f6c");
    }

    function duplicateSelectedObjects() {
      if (!selectedObjects.length) return;
      const canvas = ensureCompositionRoot();
      const clones = selectedObjects.map(element => {
        const clone = element.cloneNode(true);
        clone.removeAttribute("data-figurechange-object-selected");
        remapSvgIds(clone);
        remapColorGroupIds(clone);
        const state = objectState(clone);
        writeObjectState(clone, { ...state, x: state.x + 12, y: state.y + 12 });
        clone.setAttribute("data-fc-name", `${element.getAttribute("data-fc-name") || "figure"} \u526f\u672c`);
        return clone;
      });
      const before = captureSelection();
      commitChanges(clones.map(clone => insertionChange(clone, canvas)), before, { ...before, objects: clones, layoutMode: true }, `\u5df2\u590d\u5236 ${clones.length} \u4e2a\u56fe\u5c42`);
    }

    function deleteSelectedObjects() {
      if (!selectedObjects.length) return;
      const deleting = [...selectedObjects];
      const before = captureSelection();
      const changes = deleting.map(element => removalChange(element));
      commitChanges(changes, before, { ...before, objects: [], layoutMode: true }, `\u5df2\u5220\u9664 ${deleting.length} \u4e2a\u56fe\u5c42`);
    }

    function reorderSelectedObjects(action) {
      const canvas = ensureCompositionRoot();
      const oldOrder = compositionObjects();
      const selected = new Set(selectedObjects);
      let newOrder = [...oldOrder];
      if (action === "front") newOrder = [...oldOrder.filter(item => !selected.has(item)), ...oldOrder.filter(item => selected.has(item))];
      else if (action === "back") newOrder = [...oldOrder.filter(item => selected.has(item)), ...oldOrder.filter(item => !selected.has(item))];
      else if (action === "forward") {
        for (let index = newOrder.length - 2; index >= 0; index -= 1) {
          if (selected.has(newOrder[index]) && !selected.has(newOrder[index + 1])) [newOrder[index], newOrder[index + 1]] = [newOrder[index + 1], newOrder[index]];
        }
      } else {
        for (let index = 1; index < newOrder.length; index += 1) {
          if (selected.has(newOrder[index]) && !selected.has(newOrder[index - 1])) [newOrder[index], newOrder[index - 1]] = [newOrder[index - 1], newOrder[index]];
        }
      }
      if (oldOrder.every((item, index) => item === newOrder[index])) { showToast("\u56fe\u5c42\u987a\u5e8f\u672a\u53d8\u5316"); return; }
      const before = captureSelection();
      commitChanges([{ kind: "order", parent: canvas, oldOrder, newOrder }], before, { ...before, objects: [...selectedObjects], layoutMode: true }, "\u56fe\u5c42\u987a\u5e8f\u5df2\u8c03\u6574");
    }

    function alignSelectedObjects(mode) {
      if (selectedObjects.length < 2) return;
      const union = unionObjectBounds(selectedObjects);
      const updates = selectedObjects.map(element => {
        const state = objectState(element);
        const bounds = objectBounds(element, state);
        let dx = 0, dy = 0;
        if (mode === "left") dx = union.minX - bounds.minX;
        else if (mode === "hcenter") dx = (union.minX + union.maxX - bounds.minX - bounds.maxX) / 2;
        else if (mode === "right") dx = union.maxX - bounds.maxX;
        else if (mode === "top") dy = union.minY - bounds.minY;
        else if (mode === "vcenter") dy = (union.minY + union.maxY - bounds.minY - bounds.maxY) / 2;
        else if (mode === "bottom") dy = union.maxY - bounds.maxY;
        return { element, state: { ...state, x: state.x + dx, y: state.y + dy } };
      });
      commitObjectUpdates(updates, "\u56fe\u5c42\u5df2\u5bf9\u9f50");
    }

    function distributeSelectedObjects(axis) {
      if (selectedObjects.length < 3) return;
      const entries = selectedObjects.map(element => {
        const state = objectState(element);
        const bounds = objectBounds(element, state);
        return { element, state, center: axis === "x" ? (bounds.minX + bounds.maxX) / 2 : (bounds.minY + bounds.maxY) / 2 };
      }).sort((left, right) => left.center - right.center);
      const step = (entries.at(-1).center - entries[0].center) / (entries.length - 1);
      const updates = entries.map((entry, index) => {
        const delta = entries[0].center + step * index - entry.center;
        return { element: entry.element, state: { ...entry.state, x: entry.state.x + (axis === "x" ? delta : 0), y: entry.state.y + (axis === "y" ? delta : 0) } };
      });
      commitObjectUpdates(updates, axis === "x" ? "\u56fe\u5c42\u5df2\u6c34\u5e73\u7b49\u8ddd\u5206\u5e03" : "\u56fe\u5c42\u5df2\u5782\u76f4\u7b49\u8ddd\u5206\u5e03");
    }

    function fitCanvasToArtwork() {
      const svg = ensureCompositionRoot();
      const bounds = unionObjectBounds(compositionObjects());
      if (!bounds) { showToast("\u753b\u5e03\u4e2d\u8fd8\u6ca1\u6709\u56fe\u5c42"); return; }
      const width = Math.max(.001, bounds.maxX - bounds.minX);
      const height = Math.max(.001, bounds.maxY - bounds.minY);
      const margin = Math.max(10, Math.max(width, height) * .04);
      const viewBox = [bounds.minX - margin, bounds.minY - margin, width + margin * 2, height + margin * 2];
      const before = captureSelection();
      const changes = [
        attributeChange(svg, "viewBox", viewBox.map(formatSvgNumber).join(" ")),
        attributeChange(svg, "width", formatSvgNumber(viewBox[2])),
        attributeChange(svg, "height", formatSvgNumber(viewBox[3]))
      ].filter(Boolean);
      commitChanges(changes, before, { ...before, objects: [...selectedObjects], layoutMode: true }, "\u753b\u5e03\u5df2\u9002\u5e94\u5168\u90e8\u56fe\u5c42");
      fitWindow();
    }

    function nudgeSelectedObjects(dx, dy) {
      if (!selectedObjects.length) return;
      commitObjectUpdates(selectedObjects.map(element => {
        const state = objectState(element);
        return { element, state: { ...state, x: state.x + dx, y: state.y + dy } };
      }), "\u56fe\u5c42\u5df2\u5fae\u8c03");
    }

    function colorStats(hex) {
      const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
      const max = Math.max(...rgb), min = Math.min(...rgb);
      const saturation = max === 0 ? 0 : (max - min) / max;
      const luminance = .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2];
      return { saturation, luminance };
    }

    const COLOR_GROUP_ATTRIBUTES = {
      fill: "data-figurechange-fill-group",
      stroke: "data-figurechange-stroke-group",
      stop: "data-figurechange-stop-group"
    };
    const COLOR_ELEMENT_SELECTOR = "path, rect, circle, ellipse, polygon, polyline, line, text, tspan, use, stop";
    const STROKE_WIDTH_GROUP_ATTRIBUTE = "data-figurechange-line-group";
    const STROKE_ELEMENT_SELECTOR = "path, rect, circle, ellipse, polygon, polyline, line, use";

    function recordColor(map, hex, type, element) {
      if (!hex) return;
      if (!map.has(hex)) map.set(hex, { hex, fill: [], stroke: [], stop: [], count: 0 });
      map.get(hex)[type].push(element);
      map.get(hex).count += 1;
    }

    function paintColor(element, type) {
      const style = getComputedStyle(element);
      if (type === "stop") return normalizeColor(style.stopColor || element.getAttribute("stop-color"));
      return normalizeColor(style[type]);
    }

    function paintTypes(element) {
      return element.localName === "stop" ? ["stop"] : ["fill", "stroke"];
    }

    function nextColorGroupId(used = null) {
      const occupied = used || new Set(sourceColorGroups.keys());
      let id;
      do {
        colorGroupSerial += 1;
        id = `C${String(colorGroupSerial).padStart(3, "0")}`;
      } while (occupied.has(id));
      occupied.add(id);
      return id;
    }

    function colorIdentityScope(element, svg) {
      return element.closest('[data-figurechange-object]') || svg;
    }

    function ensureColorGroupIdentities(svg) {
      const elements = [...svg.querySelectorAll(COLOR_ELEMENT_SELECTOR)].filter(element => !element.closest('[data-figurechange-gradient-role="mask"]'));
      const used = new Set();
      const scopeIds = new WeakMap();
      const keyToGroup = new Map();
      let scopeSerial = 0;
      const scopeKey = element => {
        const scope = colorIdentityScope(element, svg);
        if (!scopeIds.has(scope)) scopeIds.set(scope, `S${++scopeSerial}`);
        return scopeIds.get(scope);
      };
      elements.forEach(element => paintTypes(element).forEach(type => {
        const groupId = element.getAttribute(COLOR_GROUP_ATTRIBUTES[type]);
        const hex = paintColor(element, type);
        if (!groupId || !hex) return;
        used.add(groupId);
        const numeric = /^C(\d+)$/.exec(groupId);
        if (numeric) colorGroupSerial = Math.max(colorGroupSerial, Number(numeric[1]));
        const key = `${scopeKey(element)}|${hex}`;
        if (!keyToGroup.has(key)) keyToGroup.set(key, groupId);
        else if (keyToGroup.get(key) !== groupId) keyToGroup.set(key, null);
      }));
      elements.forEach(element => paintTypes(element).forEach(type => {
        const attribute = COLOR_GROUP_ATTRIBUTES[type];
        if (element.hasAttribute(attribute)) return;
        const hex = paintColor(element, type);
        if (!hex) return;
        const key = `${scopeKey(element)}|${hex}`;
        let groupId = keyToGroup.get(key);
        if (!groupId) {
          groupId = nextColorGroupId(used);
          keyToGroup.set(key, groupId);
        }
        element.setAttribute(attribute, groupId);
      }));
    }

    function effectiveStrokeWidth(element) {
      const value = Number.parseFloat(getComputedStyle(element).strokeWidth || element.getAttribute("stroke-width"));
      return Number.isFinite(value) && value >= 0 ? value : null;
    }

    function hasEditableStroke(element) {
      if (!element || !element.isConnected || element.closest("defs, clipPath, mask, pattern, marker")) return false;
      if (element.closest('[data-figurechange-gradient-role="mask"]')) return false;
      const computed = getComputedStyle(element);
      const stroke = String(computed.stroke || "").trim().toLowerCase();
      const opacity = Number.parseFloat(computed.strokeOpacity);
      return Boolean(stroke && stroke !== "none" && stroke !== "transparent")
        && (!Number.isFinite(opacity) || opacity > 0)
        && effectiveStrokeWidth(element) !== null;
    }

    function editableStrokeElements(svg = activeSvg()) {
      return svg ? [...svg.querySelectorAll(STROKE_ELEMENT_SELECTOR)].filter(hasEditableStroke) : [];
    }

    function nextStrokeGroupId(used = null) {
      const occupied = used || new Set(strokeWidthGroups.keys());
      let id;
      do {
        strokeGroupSerial += 1;
        id = `L${String(strokeGroupSerial).padStart(3, "0")}`;
      } while (occupied.has(id));
      occupied.add(id);
      return id;
    }

    function strokeIdentityScope(element, svg) {
      return element.closest('[data-figurechange-object]') || colorLayerForTarget(element) || svg;
    }

    function strokeStyleSignature(element) {
      const computed = getComputedStyle(element);
      const width = effectiveStrokeWidth(element);
      return [
        width === null ? "" : formatSvgNumber(width),
        String(computed.stroke || "").trim().toLowerCase(),
        String(computed.strokeLinecap || "").trim().toLowerCase(),
        String(computed.strokeLinejoin || "").trim().toLowerCase(),
        String(computed.strokeDasharray || "").trim().toLowerCase(),
        String(computed.vectorEffect || "").trim().toLowerCase(),
        String(computed.strokeOpacity || "").trim().toLowerCase()
      ].join("|");
    }

    function ensureStrokeGroupIdentities(svg) {
      const elements = editableStrokeElements(svg);
      const used = new Set();
      const scopeIds = new WeakMap();
      const keyToGroup = new Map();
      let scopeSerial = 0;
      const scopeKey = element => {
        const scope = strokeIdentityScope(element, svg);
        if (!scopeIds.has(scope)) scopeIds.set(scope, `S${++scopeSerial}`);
        return scopeIds.get(scope);
      };
      elements.forEach(element => {
        const groupId = element.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE);
        if (!groupId) return;
        used.add(groupId);
        const numeric = /^L(\d+)$/.exec(groupId);
        if (numeric) strokeGroupSerial = Math.max(strokeGroupSerial, Number(numeric[1]));
        const key = `${scopeKey(element)}|${strokeStyleSignature(element)}`;
        if (!keyToGroup.has(key)) keyToGroup.set(key, groupId);
        else if (keyToGroup.get(key) !== groupId) keyToGroup.set(key, null);
      });
      elements.forEach(element => {
        if (element.hasAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE)) return;
        const key = `${scopeKey(element)}|${strokeStyleSignature(element)}`;
        let groupId = keyToGroup.get(key);
        if (!groupId) {
          groupId = nextStrokeGroupId(used);
          keyToGroup.set(key, groupId);
        }
        element.setAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE, groupId);
      });
      return elements;
    }

    function scanStrokeWidths(svg = activeSvg()) {
      if (!svg) {
        strokeWidthGroups = new Map();
        updateStrokeControls();
        return;
      }
      const elements = ensureStrokeGroupIdentities(svg);
      const groups = new Map();
      elements.forEach(element => {
        const groupId = element.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE);
        if (!groupId) return;
        if (!groups.has(groupId)) groups.set(groupId, { id: groupId, elements: [], widths: new Set() });
        const item = groups.get(groupId);
        item.elements.push(element);
        const width = effectiveStrokeWidth(element);
        if (width !== null) item.widths.add(formatSvgNumber(width));
      });
      strokeWidthGroups = groups;
      if (selectedStrokeElement && (!selectedStrokeElement.isConnected || !hasEditableStroke(selectedStrokeElement))) {
        setSelectedStroke(null);
      } else if (selectedStrokeElement) {
        selectedStrokeGroupId = selectedStrokeElement.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE);
      }
      updateStrokeControls();
    }

    function recordColorGroup(groupId, hex, type, element) {
      if (!groupId || !hex) return;
      if (!sourceColorGroups.has(groupId)) {
        sourceColorGroups.set(groupId, { id: groupId, fill: [], stroke: [], stop: [], count: 0, hexCounts: new Map(), colors: [], hex: hex, css: hex });
      }
      const item = sourceColorGroups.get(groupId);
      item[type].push(element);
      item.count += 1;
      item.hexCounts.set(hex, (item.hexCounts.get(hex) || 0) + 1);
    }

    function finalizeColorGroups() {
      sourceColorGroups.forEach(item => {
        item.colors = [...item.hexCounts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(entry => entry[0]);
        item.hex = item.colors[0] || "#000000";
        item.css = item.colors.length > 1 ? `linear-gradient(90deg, ${item.colors.join(", ")})` : item.hex;
      });
    }

    function colorGroupsWithHex(hex) {
      return [...sourceColorGroups.values()].filter(item => item.colors.includes(hex));
    }

    function colorLayerForTarget(target) {
      const svg = activeSvg();
      if (!target || !target.isConnected || !svg || !svg.contains(target)) return null;
      const object = target.closest('[data-figurechange-object]');
      if (object) return object;
      let layer = target;
      while (layer.parentElement && layer.parentElement !== svg) layer = layer.parentElement;
      return layer === svg ? null : layer;
    }

    function highlightColorGroup(groupId, enabled) {
      activeSvg().querySelectorAll('[data-figurechange-color-highlight="true"]').forEach(element => element.removeAttribute("data-figurechange-color-highlight"));
      if (!enabled || !sourceColorGroups.has(groupId)) return;
      const item = sourceColorGroups.get(groupId);
      const highlighted = new Set([...item.fill, ...item.stroke]);
      item.stop.forEach(stop => {
        const gradient = sourceGradients.get(stop.closest("linearGradient, radialGradient")?.id || "");
        if (gradient) gradient.users.forEach(user => highlighted.add(user.element));
      });
      highlighted.forEach(element => { if (element && element.isConnected) element.setAttribute("data-figurechange-color-highlight", "true"); });
    }

    function selectColorGroup(groupId, target = null, property = null, sourceHex = null) {
      const item = sourceColorGroups.get(groupId);
      if (!item) return;
      selectedColorGroupId = groupId;
      selectedColorTarget = target && target.isConnected ? target : null;
      selectedColorProperty = selectedColorTarget ? property : null;
      selectedSource = sourceHex && item.colors.includes(sourceHex) ? sourceHex : item.hex;
      selectedGradientId = null;
      selectedGradientTarget = null;
      selectedGradientProperty = null;
      if (item.stop.length && !item.fill.length && !item.stroke.length) replaceMode = "stop";
      else if (item.fill.length && !item.stroke.length && !item.stop.length) replaceMode = "fill";
      else if (item.stroke.length && !item.fill.length && !item.stop.length) replaceMode = "stroke";
      else if (replaceMode === "gradient") replaceMode = "both";
      if (!selectedColorTarget && ["object", "layer"].includes(colorScope)) colorScope = "group";
      replaceModeControl.value = replaceMode;
      colorScopeControl.value = colorScope;
      renderSources();
      updateSelected();
    }

    function scanColors(preserveSelection = true) {
      const svg = activeSvg();
      svg.querySelectorAll('[data-figurechange-color-highlight="true"]').forEach(element => element.removeAttribute("data-figurechange-color-highlight"));
      const oldSelection = selectedSource;
      const oldGroupId = selectedColorGroupId;
      const oldGradientId = selectedGradientId;
      ensureColorGroupIdentities(svg);
      sourceColors = new Map();
      sourceColorGroups = new Map();
      sourceGradients = buildGradientIndex(svg);
      svg.querySelectorAll(COLOR_ELEMENT_SELECTOR).forEach(element => {
        if (element.closest('[data-figurechange-gradient-role="mask"]')) return;
        paintTypes(element).forEach(type => {
          const hex = paintColor(element, type);
          recordColor(sourceColors, hex, type, element);
          recordColorGroup(element.getAttribute(COLOR_GROUP_ATTRIBUTES[type]), hex, type, element);
        });
      });
      finalizeColorGroups();
      const sorted = [...sourceColorGroups.values()].sort((a, b) => b.count - a.count);
      if (preserveSelection && oldGradientId && sourceGradients.has(oldGradientId)) {
        selectedGradientId = oldGradientId;
        selectedSource = null;
        selectedColorGroupId = null;
      } else if (preserveSelection && oldGroupId && sourceColorGroups.has(oldGroupId)) {
        selectedColorGroupId = oldGroupId;
        const item = sourceColorGroups.get(oldGroupId);
        selectedSource = oldSelection && item.colors.includes(oldSelection) ? oldSelection : item.hex;
        selectedGradientId = null;
      } else {
        selectedGradientId = null;
        selectedGradientTarget = null;
        selectedGradientProperty = null;
        const fallback = (preserveSelection && oldSelection ? colorGroupsWithHex(oldSelection)[0] : null) || sorted.find(item => {
          const stat = colorStats(item.hex);
          return stat.saturation > .12 && stat.luminance > .08 && stat.luminance < .95;
        }) || sorted[0] || null;
        selectedColorGroupId = fallback?.id || null;
        selectedSource = fallback?.hex || null;
        selectedColorTarget = null;
        selectedColorProperty = null;
      }
      if (selectedColorTarget && (!selectedColorTarget.isConnected || !sourceColorGroups.has(selectedColorGroupId))) {
        selectedColorTarget = null;
        selectedColorProperty = null;
      }
      renderSources();
      updateSelected();
      scanStrokeWidths(svg);
      status.textContent = `A \u56fe\uff1a${sourceColorGroups.size} \u4e2a\u989c\u8272\u7ec4 / ${sourceColors.size} \u79cd\u663e\u793a\u8272 / ${sourceGradients.size} \u6761\u6e10\u53d8 / ${strokeWidthGroups.size} \u4e2a\u7ebf\u6761\u7ec4`;
    }

    function visibleSources() {
      const gradients = [...sourceGradients.values()].filter(item => {
        if (!sourceQuery) return true;
        const query = sourceQuery.replace(/^#/, "").toLowerCase();
        return item.id.toLowerCase().includes(query) || item.stops.some(stop => stop.color.includes(sourceQuery));
      }).sort((a, b) => b.users.length - a.users.length).map(item => ({ kind: "gradient", ...item }));
      const colors = [...sourceColorGroups.values()].filter(item => {
        if (sourceQuery && !item.id.toUpperCase().includes(sourceQuery) && !item.colors.some(hex => hex.includes(sourceQuery))) return false;
        if (showAll) return true;
        return item.colors.some(hex => {
          const stat = colorStats(hex);
          return stat.saturation > .10 && stat.luminance > .06 && stat.luminance < .96;
        });
      }).sort((a, b) => b.count - a.count || a.id.localeCompare(b.id)).map(item => ({ kind: "color-group", ...item }));
      return [...gradients, ...colors];
    }

    function renderSources() {
      sourceList.innerHTML = "";
      const available = visibleSources();
      const pageCount = Math.max(1, Math.ceil(available.length / SOURCE_PAGE_SIZE));
      sourcePageIndex = Math.max(0, Math.min(sourcePageIndex, pageCount - 1));
      const pageItems = available.slice(sourcePageIndex * SOURCE_PAGE_SIZE, (sourcePageIndex + 1) * SOURCE_PAGE_SIZE);
      pageItems.forEach(item => {
        const button = document.createElement("button");
        const active = item.kind === "gradient" ? item.id === selectedGradientId : item.id === selectedColorGroupId;
        button.className = `source-swatch ${item.kind}` + (active ? " active" : "");
        const dot = document.createElement("span");
        dot.className = "source-dot";
        dot.style.background = item.kind === "gradient" ? item.css : item.css;
        const code = document.createElement("span");
        code.className = "source-code";
        code.textContent = item.kind === "gradient" ? `G:${item.id}` : `${item.hex} \u00b7 ${item.id}`;
        button.append(dot, code);
        if (item.kind === "gradient") {
          const linkedNote = item.linked.length ? ` | ${item.linked.length} \u4e2a\u5173\u8054\u8272\u5757` : "";
          button.title = `${item.id} | ${item.stops.length} \u4e2a\u8272\u6807 | ${item.users.length} \u4e2a\u5f15\u7528${linkedNote}`;
          button.addEventListener("click", () => selectGradient(item.id, null, null));
        } else {
          const sameAppearance = colorGroupsWithHex(item.hex).length;
          const mixedNote = item.colors.length > 1 ? ` | ${item.colors.length} \u79cd\u5f53\u524d\u989c\u8272` : "";
          const sameNote = sameAppearance > 1 ? ` | \u8be5\u663e\u793a\u8272\u5171 ${sameAppearance} \u7ec4` : "";
          button.title = `${item.id} | ${item.hex} | ${item.count} \u4e2a\u5c5e\u6027${mixedNote}${sameNote}`;
          button.addEventListener("click", () => selectColorGroup(item.id));
          button.addEventListener("mouseenter", () => highlightColorGroup(item.id, true));
          button.addEventListener("mouseleave", () => highlightColorGroup(item.id, false));
        }
        sourceList.appendChild(button);
      });
      sourcePageLabel.textContent = `${sourcePageIndex + 1} / ${pageCount}  (${available.length})`;
      sourcePrev.disabled = sourcePageIndex === 0;
      sourceNext.disabled = sourcePageIndex >= pageCount - 1;
    }

    function updateSelected() {
      const gradient = selectedGradientId ? sourceGradients.get(selectedGradientId) : null;
      if (gradient) {
        selectedDot.style.background = gradient.css;
        selectedHex.textContent = `G:${gradient.id}`;
        const linkedNote = gradient.linked.length ? ` / ${gradient.linked.length} \u5173\u8054\u8272\u5757` : "";
        selectedCount.textContent = `${gradient.stops.length} \u8272\u6807 / ${gradient.users.length} \u5f15\u7528${linkedNote} / ${gradient.type === "radialGradient" ? "\u5f84\u5411" : "\u7ebf\u6027"}`;
        colorScopeControl.hidden = true;
        gradientScopeControl.hidden = false;
        gradientScopeControl.querySelector('[value="current"]').disabled = !selectedGradientTarget;
        if (!selectedGradientTarget) gradientScope = "all";
        gradientScopeControl.value = gradientScope;
        return;
      }
      const item = selectedColorGroupId ? sourceColorGroups.get(selectedColorGroupId) : null;
      selectedDot.style.background = item?.css || selectedSource || "#FFFFFF";
      selectedHex.textContent = item ? `${item.hex} \u00b7 ${item.id}` : "\u672a\u9009\u62e9";
      const sameAppearance = item ? colorGroupsWithHex(item.hex).length : 0;
      const sameNote = sameAppearance > 1 ? ` / \u540c\u8272\u5916\u89c2 ${sameAppearance} \u7ec4` : "";
      selectedCount.textContent = item ? `${item.fill.length} \u586b\u5145 / ${item.stroke.length} \u63cf\u8fb9 / ${item.stop.length} \u8272\u6807${sameNote}` : "";
      gradientScopeControl.hidden = true;
      colorScopeControl.hidden = false;
      const targetAvailable = Boolean(selectedColorTarget && selectedColorTarget.isConnected);
      colorScopeControl.querySelector('[value="object"]').disabled = !targetAvailable;
      colorScopeControl.querySelector('[value="layer"]').disabled = !targetAvailable || !colorLayerForTarget(selectedColorTarget);
      if (!targetAvailable && ["object", "layer"].includes(colorScope)) colorScope = "group";
      colorScopeControl.value = colorScope;
    }

    const FONT_FAMILY_ALIASES = new Map([
      ["arialmt", "Arial"],
      ["arialregular", "Arial"],
      ["arialbold", "Arial"],
      ["arialboldmt", "Arial"],
      ["arialitalic", "Arial"],
      ["arialitalicmt", "Arial"],
      ["arialoblique", "Arial"],
      ["arialbolditalic", "Arial"],
      ["arialbolditalicmt", "Arial"],
      ["arialboldoblique", "Arial"],
      ["arialnarrow", "Arial Narrow"],
      ["arialnarrowmt", "Arial Narrow"],
      ["arialnarrowbold", "Arial Narrow"],
      ["arialnarrowboldmt", "Arial Narrow"],
      ["arialnarrowitalic", "Arial Narrow"],
      ["arialnarrowitalicmt", "Arial Narrow"],
      ["arialnarrowbolditalic", "Arial Narrow"],
      ["arialnarrowbolditalicmt", "Arial Narrow"],
      ["timesnewromanpsmt", "Times New Roman"],
      ["timesnewromanpsboldmt", "Times New Roman"],
      ["timesnewromanpsitalicmt", "Times New Roman"],
      ["timesnewromanpsbolditalicmt", "Times New Roman"],
      ["helvetica", "Helvetica"],
      ["helveticabold", "Helvetica"],
      ["helveticaoblique", "Helvetica"],
      ["helveticaboldoblique", "Helvetica"]
    ]);

    function rawFontFamily(value) {
      return String(value || "")
        .split(",")[0]
        .trim()
        .replace(/^['"]|['"]$/g, "")
        .replace(/^[A-Z]{6}\+/, "");
    }

    function normalizeFontFamily(value) {
      const family = rawFontFamily(value);
      const key = family.toLowerCase().replace(/[^a-z0-9]/g, "");
      return FONT_FAMILY_ALIASES.get(key) || family;
    }

    function rememberOriginalTextStyle(element, property) {
      let styles = originalTextStyles.get(element);
      if (!styles) {
        styles = new Map();
        originalTextStyles.set(element, styles);
      }
      if (!styles.has(property)) {
        styles.set(property, {
          value: element.style.getPropertyValue(property),
          priority: element.style.getPropertyPriority(property),
          computed: getComputedStyle(element).getPropertyValue(property)
        });
      }
      return styles.get(property);
    }

    const TEXT_GEOMETRY_ATTRIBUTES = ["x", "y", "dx", "dy", "textLength", "letter-spacing", "word-spacing"];

    function rememberOriginalTextGeometry(element) {
      if (!originalTextGeometry.has(element)) {
        originalTextGeometry.set(element, new Map(TEXT_GEOMETRY_ATTRIBUTES.map(name => [
          name,
          element.hasAttribute(name) ? element.getAttribute(name) : null
        ])));
      }
      return originalTextGeometry.get(element);
    }

    function parseSvgNumberList(value) {
      const normalized = String(value || "").trim();
      if (!normalized) return null;
      const tokens = normalized.split(/[\s,]+/);
      if (tokens.some(token => !/^[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?$/i.test(token))) return null;
      const numbers = tokens.map(Number);
      return numbers.every(Number.isFinite) ? numbers : null;
    }

    function formatSvgNumber(value) {
      const normalized = Math.abs(value) < 1e-8 ? 0 : value;
      return normalized.toFixed(8).replace(/(\.\d*?[1-9])0+$|\.0+$/, "$1");
    }

    function attributeChange(element, name, newValue) {
      const oldValue = element.hasAttribute(name) ? element.getAttribute(name) : null;
      if (oldValue === newValue) return null;
      return { kind: "attribute", element, name, oldValue, newValue };
    }

    function textGeometryItems(elements) {
      return [...new Set(elements)].map(element => {
        rememberOriginalTextGeometry(element);
        const oldSize = Number.parseFloat(getComputedStyle(element).fontSize);
        if (!Number.isFinite(oldSize) || oldSize <= 0) return null;
        const values = Object.fromEntries(TEXT_GEOMETRY_ATTRIBUTES.map(name => [name, parseSvgNumberList(element.getAttribute(name))]));
        if (!Object.values(values).some(Boolean)) return null;
        return {
          element,
          root: element.localName === "text" ? element : (element.closest("text") || element),
          oldSize,
          ...values
        };
      }).filter(Boolean);
    }

    function fontSizeGeometryChanges(elements, targetSize) {
      if (!Number.isFinite(targetSize) || targetSize <= 0) return [];
      const items = textGeometryItems(elements);
      const changes = [];
      const byRoot = new Map();
      items.filter(item => item.x && item.x.length).forEach(item => {
        if (!byRoot.has(item.root)) byRoot.set(item.root, []);
        byRoot.get(item.root).push(item);
      });

      const flushRun = run => {
        if (!run || !run.items.length || Math.abs(run.baseSize - targetSize) < 1e-9) return;
        const ratio = targetSize / run.baseSize;
        run.items.forEach(item => {
          const scaled = item.x.map(value => run.anchorX + (value - run.anchorX) * ratio);
          const change = attributeChange(item.element, "x", scaled.map(formatSvgNumber).join(" "));
          if (change) changes.push(change);
        });
      };

      byRoot.forEach(rootItems => {
        let run = null;
        rootItems.forEach(item => {
          const firstX = item.x[0];
          const lastX = item.x[item.x.length - 1];
          const baseline = item.y && item.y.length ? item.y[0] : null;
          if (run) {
            const previous = run.items[run.items.length - 1];
            const previousLastX = previous.x[previous.x.length - 1];
            const scale = Math.max(run.baseSize, item.oldSize, 1e-6);
            const baselineMatches = baseline === null || run.baseline === null || Math.abs(baseline - run.baseline) <= Math.max(0.02, scale * 0.18);
            const sizeMatches = Math.abs(item.oldSize - run.baseSize) <= Math.max(0.02, scale * 0.08);
            const gap = firstX - previousLastX;
            const continues = baselineMatches && sizeMatches && gap >= -scale * 0.1 && gap <= scale * 1.35;
            if (!continues) { flushRun(run); run = null; }
          }
          if (!run) run = { items: [], anchorX: firstX, baseline, baseSize: item.oldSize };
          run.items.push(item);
          run.lastX = lastX;
        });
        flushRun(run);
      });

      items.forEach(item => {
        const ratio = targetSize / item.oldSize;
        if (Math.abs(ratio - 1) < 1e-9) return;
        if (item.y && item.y.length > 1) {
          const anchor = item.y[0];
          const value = item.y.map(number => anchor + (number - anchor) * ratio).map(formatSvgNumber).join(" ");
          const change = attributeChange(item.element, "y", value);
          if (change) changes.push(change);
        }
        ["dx", "dy", "textLength", "letter-spacing", "word-spacing"].forEach(name => {
          const numbers = item[name];
          if (!numbers || !numbers.length) return;
          const value = numbers.map(number => number * ratio).map(formatSvgNumber).join(" ");
          const change = attributeChange(item.element, name, value);
          if (change) changes.push(change);
        });
      });
      return changes;
    }

    function restoreTextGeometryChanges(elements) {
      const changes = [];
      [...new Set(elements)].forEach(element => {
        const original = originalTextGeometry.get(element);
        if (!original) return;
        original.forEach((value, name) => {
          const change = attributeChange(element, name, value);
          if (change) changes.push(change);
        });
      });
      return changes;
    }

    function selectedTextNodes() {
      if (!selectedTextElement || !selectedTextElement.isConnected) return [];
      if (selectedTextElement.localName === "text") {
        return [selectedTextElement, ...selectedTextElement.querySelectorAll("tspan")];
      }
      return [selectedTextElement];
    }

    function effectiveFontFamily(element) {
      return normalizeFontFamily(getComputedStyle(element).fontFamily).toLowerCase();
    }

    function scopedTextNodes() {
      if (!selectedTextElement || !selectedTextElement.isConnected) return [];
      if (textScope === "current") return selectedTextNodes();
      const candidates = [...activeSvg().querySelectorAll("text, tspan")];
      if (textScope === "all") return candidates;
      const selectedFamily = effectiveFontFamily(selectedTextElement);
      return candidates.filter(element => effectiveFontFamily(element) === selectedFamily);
    }

    function isBoldWeight(value) {
      const normalized = String(value || "").toLowerCase();
      const numeric = Number.parseInt(normalized, 10);
      return normalized === "bold" || normalized === "bolder" || (Number.isFinite(numeric) && numeric >= 600);
    }

    function knownFontValue(family) {
      const normalized = normalizeFontFamily(family).toLowerCase();
      const option = [...fontFamilyControl.options].find(item => item.value !== "original" && item.value.toLowerCase() === normalized);
      return option ? option.value : "original";
    }

    function updateTextControls() {
      const available = Boolean(selectedTextElement && selectedTextElement.isConnected);
      const hasText = Boolean(activeSvg() && activeSvg().querySelector("text"));
      [fontFamilyControl, fontSizeControl, fontBoldButton, fontItalicButton, textScopeControl, fontResetButton]
        .forEach(control => { control.disabled = busy || !available; });
      textMoveButton.disabled = busy || !hasText;
      textMoveButton.setAttribute("aria-pressed", String(textMoveMode));
      if (!available) {
        selectedTextLabel.textContent = "\u672a\u9009\u62e9\u6587\u5b57";
        fontFamilyControl.querySelector('[value="original"]').textContent = "\u539f\u5b57\u4f53";
        fontFamilyControl.value = "original";
        fontSizeControl.value = "";
        fontBoldButton.setAttribute("aria-pressed", "false");
        fontItalicButton.setAttribute("aria-pressed", "false");
        return;
      }

      ["font-family", "font-size", "font-weight", "font-style"].forEach(property => rememberOriginalTextStyle(selectedTextElement, property));
      const computed = getComputedStyle(selectedTextElement);
      const originalFamily = normalizeFontFamily(rememberOriginalTextStyle(selectedTextElement, "font-family").computed);
      const currentFamily = normalizeFontFamily(computed.fontFamily);
      const labelText = String(selectedTextElement.textContent || "").replace(/\s+/g, " ").trim();
      selectedTextLabel.textContent = labelText || "\u7a7a\u6587\u5b57\u5bf9\u8c61";
      selectedTextLabel.title = labelText;
      fontFamilyControl.querySelector('[value="original"]').textContent = originalFamily ? `\u539f\u5b57\u4f53 (${originalFamily})` : "\u539f\u5b57\u4f53";
      fontFamilyControl.value = knownFontValue(currentFamily);
      const size = Number.parseFloat(computed.fontSize);
      fontSizeControl.value = Number.isFinite(size) ? String(Math.round(size * 100) / 100) : "";
      fontBoldButton.setAttribute("aria-pressed", String(isBoldWeight(computed.fontWeight)));
      fontItalicButton.setAttribute("aria-pressed", String(computed.fontStyle === "italic" || computed.fontStyle === "oblique"));
      textScopeControl.value = textScope;
    }

    function setSelectedText(element) {
      if (selectedTextElement && selectedTextElement !== element) selectedTextElement.removeAttribute("data-figurechange-text-selected");
      selectedTextElement = element && element.isConnected ? element : null;
      if (selectedTextElement) selectedTextElement.setAttribute("data-figurechange-text-selected", "true");
      updateTextControls();
    }

    function restoreAttributeValue(element, name, value) {
      if (value === null) element.removeAttribute(name);
      else element.setAttribute(name, value);
    }

    function setTextMoveMode(enabled) {
      if (!enabled) cancelTextDrag();
      if (enabled && layoutMode) setLayoutMode(false);
      if (enabled && strokeEditMode) setStrokeEditMode(false);
      textMoveMode = Boolean(enabled);
      figureHost.classList.toggle("text-move-mode", textMoveMode);
      textMoveButton.setAttribute("aria-pressed", String(textMoveMode));
      updateTextControls();
    }

    function pointerPointInParent(parent, event) {
      if (!parent || typeof parent.getScreenCTM !== "function") return null;
      try {
        const matrix = parent.getScreenCTM();
        return matrix ? new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()) : null;
      } catch (_) {
        return null;
      }
    }

    function translatedTextTransform(original, dx, dy) {
      const base = String(original || "").trim();
      const number = "[-+]?(?:\\d+\\.?\\d*|\\.\\d+)(?:e[-+]?\\d+)?";
      const leading = base.match(new RegExp(`^translate\\(\\s*(${number})(?:[\\s,]+(${number}))?\\s*\\)\\s*`, "i"));
      if (leading) {
        const tx = Number(leading[1]) + dx;
        const ty = Number(leading[2] || 0) + dy;
        const translation = `translate(${formatSvgNumber(tx)} ${formatSvgNumber(ty)})`;
        const remainder = base.slice(leading[0].length).trim();
        return remainder ? `${translation} ${remainder}` : translation;
      }
      const translation = `translate(${formatSvgNumber(dx)} ${formatSvgNumber(dy)})`;
      return base ? `${translation} ${base}` : translation;
    }

    function releaseTextPointer(state) {
      if (!state || !state.svg || typeof state.svg.releasePointerCapture !== "function") return;
      try {
        if (state.svg.hasPointerCapture(state.pointerId)) state.svg.releasePointerCapture(state.pointerId);
      } catch (_) {}
    }

    function beginTextDrag(event) {
      if (!textMoveMode || busy || event.button !== 0 || event.isPrimary === false) return;
      const fragment = event.target instanceof Element ? event.target.closest("tspan, text") : null;
      const element = fragment ? (fragment.closest("text") || fragment) : null;
      const svg = event.currentTarget;
      if (!element || !svg.contains(element)) return;
      const parent = element.parentElement;
      const startPoint = pointerPointInParent(parent, event);
      if (!startPoint) return;
      setSelectedText(element);
      textDragState = {
        svg,
        element,
        parent,
        pointerId: event.pointerId,
        startPoint,
        startClientX: event.clientX,
        startClientY: event.clientY,
        oldTransform: element.hasAttribute("transform") ? element.getAttribute("transform") : null,
        before: captureSelection(),
        moved: false,
        dx: 0,
        dy: 0
      };
      figureHost.classList.add("text-dragging");
      try { svg.setPointerCapture(event.pointerId); } catch (_) {}
      event.preventDefault();
    }

    function continueTextDrag(event) {
      const state = textDragState;
      if (!state || event.pointerId !== state.pointerId) return;
      const point = pointerPointInParent(state.parent, event);
      if (!point) return;
      const clientDistance = Math.hypot(event.clientX - state.startClientX, event.clientY - state.startClientY);
      if (!state.moved && clientDistance < 2) return;
      state.moved = true;
      let dx = point.x - state.startPoint.x;
      let dy = point.y - state.startPoint.y;
      if (event.shiftKey) {
        if (Math.abs(dx) >= Math.abs(dy)) dy = 0;
        else dx = 0;
      }
      state.dx = dx;
      state.dy = dy;
      state.element.setAttribute("transform", translatedTextTransform(state.oldTransform, dx, dy));
      event.preventDefault();
    }

    function finishTextDrag(event) {
      if (textDragState && event.pointerId === textDragState.pointerId) continueTextDrag(event);
      const state = textDragState;
      if (!state || event.pointerId !== state.pointerId) return;
      textDragState = null;
      figureHost.classList.remove("text-dragging");
      releaseTextPointer(state);
      if (!state.moved || !state.element.isConnected || Math.hypot(state.dx, state.dy) < 1e-8) {
        if (state.element.isConnected) restoreAttributeValue(state.element, "transform", state.oldTransform);
        return;
      }
      const newTransform = state.element.getAttribute("transform");
      restoreAttributeValue(state.element, "transform", state.oldTransform);
      suppressFigureClick = true;
      setTimeout(() => { suppressFigureClick = false; }, 0);
      const change = { kind: "attribute", element: state.element, name: "transform", oldValue: state.oldTransform, newValue: newTransform };
      const after = { ...state.before, textElement: state.element, textScope };
      commitChanges([change], state.before, after, "\u6587\u5b57\u4f4d\u7f6e\u5df2\u79fb\u52a8");
      event.preventDefault();
    }

    function cancelTextDrag() {
      const state = textDragState;
      if (!state) return;
      textDragState = null;
      figureHost.classList.remove("text-dragging");
      if (state.element && state.element.isConnected) restoreAttributeValue(state.element, "transform", state.oldTransform);
      releaseTextPointer(state);
    }

    function bindFigureInteractions(svg) {
      unbindFigureInteractions(svg);
      svg.addEventListener("click", selectFromFigure);
      svg.addEventListener("pointerdown", beginTextDrag);
      svg.addEventListener("pointermove", continueTextDrag);
      svg.addEventListener("pointerup", finishTextDrag);
      svg.addEventListener("pointercancel", cancelTextDrag);
      svg.addEventListener("pointerdown", beginObjectPointer);
      svg.addEventListener("pointermove", continueObjectPointer);
      svg.addEventListener("pointerup", finishObjectPointer);
      svg.addEventListener("pointercancel", cancelObjectPointer);
      svg.addEventListener("lostpointercapture", () => {
        if (textDragState && textDragState.svg === svg) cancelTextDrag();
        if (objectPointerState && objectPointerState.svg === svg && objectPointerState.captureElement === svg) cancelObjectPointer();
      });
    }

    function textStyleChanges(elements, property, value, restoreOriginal = false) {
      return [...new Set(elements)].map(element => {
        const original = rememberOriginalTextStyle(element, property);
        const newValue = restoreOriginal ? original.value : value;
        const newPriority = restoreOriginal ? original.priority : "important";
        const oldValue = element.style.getPropertyValue(property);
        const oldPriority = element.style.getPropertyPriority(property);
        if (oldValue === newValue && oldPriority === newPriority) return null;
        return { kind: "style", element, property, oldValue, oldPriority, newValue, newPriority };
      }).filter(Boolean);
    }

    function commitTextStyle(property, value, message, restoreOriginal = false) {
      const elements = scopedTextNodes();
      if (!elements.length) { showToast("\u8bf7\u5148\u70b9\u9009 A \u533a\u6587\u5b57"); return false; }
      const before = captureSelection();
      const geometryChanges = property === "font-size" && !restoreOriginal
        ? fontSizeGeometryChanges(elements, Number.parseFloat(value))
        : [];
      const changes = [...geometryChanges, ...textStyleChanges(elements, property, value, restoreOriginal)];
      if (!changes.length) { showToast("\u6587\u5b57\u683c\u5f0f\u672a\u53d8\u5316"); return false; }
      const committed = commitChanges(changes, before, { ...before, textElement: selectedTextElement, textScope }, message);
      updateTextControls();
      return committed;
    }

    function resetTextStyles() {
      const elements = scopedTextNodes();
      if (!elements.length) { showToast("\u8bf7\u5148\u70b9\u9009 A \u533a\u6587\u5b57"); return; }
      const before = captureSelection();
      const properties = ["font-family", "font-size", "font-weight", "font-style"];
      const changes = [
        ...restoreTextGeometryChanges(elements),
        ...properties.flatMap(property => textStyleChanges(elements, property, "", true))
      ];
      if (!changes.length) { showToast("\u5df2\u662f\u539f\u6587\u5b57\u683c\u5f0f"); return; }
      commitChanges(changes, before, { ...before, textElement: selectedTextElement, textScope }, "\u5df2\u6062\u590d\u539f\u6587\u5b57\u683c\u5f0f");
      updateTextControls();
    }

    function rememberOriginalStrokeStyle(element) {
      if (!originalStrokeStyles.has(element)) {
        originalStrokeStyles.set(element, {
          value: element.style.getPropertyValue("stroke-width"),
          priority: element.style.getPropertyPriority("stroke-width"),
          computed: effectiveStrokeWidth(element),
          groupId: element.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE)
        });
      }
      return originalStrokeStyles.get(element);
    }

    function scopedStrokeNodes() {
      if (!selectedStrokeElement || !selectedStrokeElement.isConnected) return [];
      if (strokeScope === "current") return [selectedStrokeElement];
      if (strokeScope === "group") {
        return [...(strokeWidthGroups.get(selectedStrokeGroupId)?.elements || [selectedStrokeElement])];
      }
      const candidates = [...new Set([...strokeWidthGroups.values()].flatMap(item => item.elements))];
      if (strokeScope === "all") return candidates;
      const layer = colorLayerForTarget(selectedStrokeElement);
      return layer ? candidates.filter(element => layer === element || layer.contains(element)) : [selectedStrokeElement];
    }

    function updateStrokeControls() {
      const hasStrokes = strokeWidthGroups.size > 0;
      const available = Boolean(strokeEditMode && selectedStrokeElement && selectedStrokeElement.isConnected && hasEditableStroke(selectedStrokeElement));
      strokeModeButton.disabled = busy || !hasStrokes;
      strokeModeButton.setAttribute("aria-pressed", String(strokeEditMode));
      [strokeWidthControl, strokeWidthDownButton, strokeWidthUpButton, strokeScopeControl, strokeResetButton]
        .forEach(control => { control.disabled = busy || !available; });
      if (!available) {
        selectedStrokeLabel.textContent = strokeEditMode ? "\u8bf7\u70b9\u9009\u77e2\u91cf\u7ebf\u6761" : "\u672a\u9009\u62e9\u7ebf\u6761";
        selectedStrokeLabel.title = "";
        strokeWidthControl.value = "";
        return;
      }
      rememberOriginalStrokeStyle(selectedStrokeElement);
      selectedStrokeGroupId = selectedStrokeElement.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE);
      const elementName = selectedStrokeElement.id ? `#${selectedStrokeElement.id}` : selectedStrokeElement.localName;
      selectedStrokeLabel.textContent = `${elementName} \u00b7 ${selectedStrokeGroupId || "\u672a\u5206\u7ec4"}`;
      selectedStrokeLabel.title = selectedStrokeLabel.textContent;
      const width = effectiveStrokeWidth(selectedStrokeElement);
      strokeWidthControl.value = width === null ? "" : String(Math.round(width * 1000) / 1000);
      const scopedWidths = new Set(scopedStrokeNodes().map(effectiveStrokeWidth).filter(value => value !== null).map(formatSvgNumber));
      strokeWidthControl.title = scopedWidths.size > 1
        ? `\u5f53\u524d\u8303\u56f4\u542b ${scopedWidths.size} \u79cd\u7ebf\u5bbd\uff1b\u8f93\u5165\u540e\u5c06\u7edf\u4e00\u8bbe\u7f6e`
        : "\u7ebf\u5bbd\uff08SVG \u7528\u6237\u5355\u4f4d\uff09";
      const layerOption = strokeScopeControl.querySelector('[value="layer"]');
      layerOption.disabled = !colorLayerForTarget(selectedStrokeElement);
      if (layerOption.disabled && strokeScope === "layer") strokeScope = "current";
      strokeScopeControl.value = strokeScope;
    }

    function setSelectedStroke(element) {
      if (selectedStrokeElement && selectedStrokeElement !== element) {
        selectedStrokeElement.removeAttribute("data-figurechange-stroke-selected");
      }
      selectedStrokeElement = element && element.isConnected && hasEditableStroke(element) ? element : null;
      selectedStrokeGroupId = selectedStrokeElement
        ? selectedStrokeElement.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE)
        : null;
      if (selectedStrokeElement) selectedStrokeElement.setAttribute("data-figurechange-stroke-selected", "true");
      updateStrokeControls();
    }

    function setStrokeEditMode(enabled) {
      strokeEditMode = Boolean(enabled);
      if (strokeEditMode) {
        setTextMoveMode(false);
        setSelectedText(null);
        if (layoutMode) setLayoutMode(false);
      } else {
        setSelectedStroke(null);
      }
      figureHost.classList.toggle("stroke-edit-mode", strokeEditMode);
      strokeModeButton.setAttribute("aria-pressed", String(strokeEditMode));
      updateStrokeControls();
    }

    function strokeStyleChanges(elements, width, restoreOriginal = false) {
      return [...new Set(elements)].map(element => {
        const original = rememberOriginalStrokeStyle(element);
        const newValue = restoreOriginal ? original.value : formatSvgNumber(width);
        const newPriority = restoreOriginal ? original.priority : "important";
        const oldValue = element.style.getPropertyValue("stroke-width");
        const oldPriority = element.style.getPropertyPriority("stroke-width");
        if (oldValue === newValue && oldPriority === newPriority) return null;
        return {
          kind: "style",
          element,
          property: "stroke-width",
          oldValue,
          oldPriority,
          newValue,
          newPriority
        };
      }).filter(Boolean);
    }

    function strokeGroupSplitChanges(elements) {
      if (!["current", "layer"].includes(strokeScope)) {
        return { changes: [], selectedGroupId: selectedStrokeGroupId };
      }
      const selected = new Set(elements);
      const byGroup = new Map();
      elements.forEach(element => {
        const groupId = element.getAttribute(STROKE_WIDTH_GROUP_ATTRIBUTE);
        if (!groupId) return;
        if (!byGroup.has(groupId)) byGroup.set(groupId, []);
        byGroup.get(groupId).push(element);
      });
      const changes = [];
      let afterSelectedGroupId = selectedStrokeGroupId;
      byGroup.forEach((groupElements, groupId) => {
        const fullGroup = strokeWidthGroups.get(groupId)?.elements || groupElements;
        if (!fullGroup.some(element => !selected.has(element))) return;
        const newGroupId = nextStrokeGroupId();
        groupElements.forEach(element => {
          const change = attributeChange(element, STROKE_WIDTH_GROUP_ATTRIBUTE, newGroupId);
          if (change) changes.push(change);
        });
        if (groupElements.includes(selectedStrokeElement)) afterSelectedGroupId = newGroupId;
      });
      return { changes, selectedGroupId: afterSelectedGroupId };
    }

    function commitStrokeWidth(width) {
      if (!Number.isFinite(width) || width < 0 || width > 1000) {
        showToast("\u7ebf\u5bbd\u9700\u5728 0\u20131000 \u4e4b\u95f4");
        updateStrokeControls();
        return false;
      }
      const elements = scopedStrokeNodes();
      if (!elements.length) {
        showToast("\u8bf7\u5148\u5f00\u542f\u7ebf\u6761\u6a21\u5f0f\u5e76\u70b9\u9009\u77e2\u91cf\u7ebf\u6761");
        return false;
      }
      elements.forEach(rememberOriginalStrokeStyle);
      const before = captureSelection();
      const split = strokeGroupSplitChanges(elements);
      const changes = [...strokeStyleChanges(elements, width), ...split.changes];
      if (!changes.length) {
        showToast("\u7ebf\u5bbd\u672a\u53d8\u5316");
        return false;
      }
      const after = {
        ...before,
        strokeElement: selectedStrokeElement,
        strokeGroupId: split.selectedGroupId,
        strokeScope,
        strokeEditMode: true
      };
      const scopeNames = { current: "\u5f53\u524d\u7ebf\u6761", group: "\u540c\u7ebf\u6761\u7ec4", layer: "\u5f53\u524d\u56fe\u5c42", all: "\u5168\u90e8\u7ebf\u6761" };
      return commitChanges(changes, before, after, `${scopeNames[strokeScope]}\uff1a${elements.length} \u4e2a\u5bf9\u8c61\u7ebf\u5bbd\u5df2\u8bbe\u4e3a ${formatSvgNumber(width)}`);
    }

    function resetStrokeWidths() {
      const elements = scopedStrokeNodes();
      if (!elements.length) {
        showToast("\u8bf7\u5148\u70b9\u9009\u77e2\u91cf\u7ebf\u6761");
        return;
      }
      const before = captureSelection();
      const changes = [...strokeStyleChanges(elements, 0, true)];
      let afterSelectedGroupId = selectedStrokeGroupId;
      elements.forEach(element => {
        const original = rememberOriginalStrokeStyle(element);
        const change = attributeChange(element, STROKE_WIDTH_GROUP_ATTRIBUTE, original.groupId);
        if (change) changes.push(change);
        if (element === selectedStrokeElement) afterSelectedGroupId = original.groupId;
      });
      if (!changes.length) {
        showToast("\u5df2\u662f\u539f\u7ebf\u5bbd");
        return;
      }
      commitChanges(changes, before, {
        ...before,
        strokeElement: selectedStrokeElement,
        strokeGroupId: afterSelectedGroupId,
        strokeScope,
        strokeEditMode: true
      }, `\u5df2\u6062\u590d ${elements.length} \u4e2a\u5bf9\u8c61\u7684\u539f\u7ebf\u5bbd`);
    }

    function selectStrokeFromFigure(event) {
      const target = event.target instanceof Element
        ? event.target.closest(STROKE_ELEMENT_SELECTOR)
        : null;
      if (!target || target === activeSvg() || !activeSvg().contains(target) || !hasEditableStroke(target)) {
        setSelectedStroke(null);
        showToast("\u8be5\u5bf9\u8c61\u6ca1\u6709\u53ef\u7f16\u8f91\u7684\u77e2\u91cf\u63cf\u8fb9");
        return;
      }
      setSelectedText(null);
      setSelectedStroke(target);
    }

    function selectGradient(id, target, property) {
      if (!sourceGradients.has(id)) return;
      selectedSource = null;
      selectedColorGroupId = null;
      selectedColorTarget = null;
      selectedColorProperty = null;
      selectedGradientId = id;
      selectedGradientTarget = target;
      selectedGradientProperty = property;
      gradientScope = target ? "current" : "all";
      replaceMode = "gradient";
      replaceModeControl.value = replaceMode;
      renderSources();
      updateSelected();
    }

    function captureSelection() {
      return {
        source: selectedSource,
        colorGroupId: selectedColorGroupId,
        colorTarget: selectedColorTarget,
        colorProperty: selectedColorProperty,
        gradientId: selectedGradientId,
        gradientTarget: selectedGradientTarget,
        gradientProperty: selectedGradientProperty,
        textElement: selectedTextElement,
        textScope,
        strokeElement: selectedStrokeElement,
        strokeGroupId: selectedStrokeGroupId,
        strokeScope,
        strokeEditMode,
        objects: [...selectedObjects],
        layoutMode,
        replaceMode,
        colorScope,
        gradientScope
      };
    }

    function restoreSelection(state) {
      if (!state) return;
      selectedGradientId = state.gradientId && sourceGradients.has(state.gradientId) ? state.gradientId : null;
      selectedGradientTarget = selectedGradientId ? state.gradientTarget : null;
      selectedGradientProperty = selectedGradientId ? state.gradientProperty : null;
      const fallbackGroup = !selectedGradientId && state.source ? colorGroupsWithHex(state.source)[0] : null;
      selectedColorGroupId = !selectedGradientId && state.colorGroupId && sourceColorGroups.has(state.colorGroupId)
        ? state.colorGroupId
        : (fallbackGroup?.id || null);
      const colorItem = selectedColorGroupId ? sourceColorGroups.get(selectedColorGroupId) : null;
      selectedSource = colorItem
        ? (state.source && colorItem.colors.includes(state.source) ? state.source : colorItem.hex)
        : null;
      selectedColorTarget = selectedColorGroupId && state.colorTarget && state.colorTarget.isConnected ? state.colorTarget : null;
      selectedColorProperty = selectedColorTarget ? state.colorProperty : null;
      textScope = state.textScope || "current";
      setSelectedText(state.textElement && state.textElement.isConnected ? state.textElement : null);
      strokeScope = state.strokeScope || "current";
      replaceMode = state.replaceMode || (selectedGradientId ? "gradient" : "fill");
      colorScope = state.colorScope || "group";
      if (!selectedColorTarget && ["object", "layer"].includes(colorScope)) colorScope = "group";
      gradientScope = selectedGradientTarget ? (state.gradientScope || "current") : "all";
      replaceModeControl.value = replaceMode;
      colorScopeControl.value = colorScope;
      gradientScopeControl.value = gradientScope;
      strokeScopeControl.value = strokeScope;
      setLayoutMode(Boolean(state.layoutMode));
      setSelectedObjects(state.layoutMode ? (state.objects || []) : []);
      setStrokeEditMode(Boolean(state.strokeEditMode) && !state.layoutMode);
      setSelectedStroke(strokeEditMode && state.strokeElement && state.strokeElement.isConnected ? state.strokeElement : null);
      renderSources();
      updateSelected();
    }

    function snapshotChange(elements, property, target) {
      return elements.map(element => ({
        kind: "style",
        element,
        property,
        oldValue: element.style.getPropertyValue(property),
        oldPriority: element.style.getPropertyPriority(property),
        newValue: target,
        newPriority: "important"
      }));
    }

    function insertionChange(element, parent, nextSibling = null) {
      return { kind: "insert", element, parent, nextSibling };
    }

    function removalChange(element) {
      return { kind: "remove", element, parent: element.parentNode, nextSibling: element.nextSibling };
    }

    function applyChange(change, forward) {
      if (change.kind === "insert") {
        if (forward) change.parent.insertBefore(change.element, change.nextSibling && change.nextSibling.parentNode === change.parent ? change.nextSibling : null);
        else change.element.remove();
        return;
      }
      if (change.kind === "remove") {
        if (forward) change.element.remove();
        else change.parent.insertBefore(change.element, change.nextSibling && change.nextSibling.parentNode === change.parent ? change.nextSibling : null);
        return;
      }
      if (change.kind === "order") {
        const order = forward ? change.newOrder : change.oldOrder;
        order.forEach(element => { if (element.parentNode === change.parent) change.parent.appendChild(element); });
        return;
      }
      if (change.kind === "attribute") {
        const value = forward ? change.newValue : change.oldValue;
        if (value === null) change.element.removeAttribute(change.name);
        else change.element.setAttribute(change.name, value);
        return;
      }
      const value = forward ? change.newValue : change.oldValue;
      const priority = forward ? change.newPriority : change.oldPriority;
      if (value) change.element.style.setProperty(change.property, value, priority);
      else change.element.style.removeProperty(change.property);
    }

    function applyChanges(changes, forward) {
      const ordered = forward ? changes : [...changes].reverse();
      ordered.forEach(change => applyChange(change, forward));
    }

    function commitChanges(changes, before, after, message) {
      if (!changes.length) return false;
      applyChanges(changes, true);
      history.push({ changes, before, after });
      if (history.length > 50) history.shift();
      future = [];
      markPdfPageDirty();
      scanColors(false);
      restoreSelection(after);
      updateHistoryButtons();
      showToast(message || `${changes.length} \u4e2a\u5c5e\u6027\u5df2\u66ff\u6362`);
      return true;
    }

    function replaceModeTypes() {
      if (replaceMode === "both") return ["fill", "stroke", "stop"];
      if (["fill", "stroke", "stop"].includes(replaceMode)) return [replaceMode];
      return [];
    }

    function itemOccurrences(item, types = replaceModeTypes()) {
      return types.flatMap(type => (item?.[type] || []).map(element => ({ element, type })));
    }

    function colorOccurrencesForScope() {
      const types = replaceModeTypes();
      if (!types.length) return [];
      if (colorScope === "same-color") return itemOccurrences(sourceColors.get(selectedSource), types);
      const item = sourceColorGroups.get(selectedColorGroupId);
      let occurrences = itemOccurrences(item, types);
      if (colorScope === "object") {
        occurrences = occurrences.filter(entry => entry.element === selectedColorTarget);
      } else if (colorScope === "layer") {
        const layer = colorLayerForTarget(selectedColorTarget);
        occurrences = layer ? occurrences.filter(entry => layer.contains(entry.element)) : [];
      }
      return occurrences;
    }

    function groupIdsForOccurrences(occurrences) {
      return new Set(occurrences.map(entry => entry.element.getAttribute(COLOR_GROUP_ATTRIBUTES[entry.type])).filter(Boolean));
    }

    function replaceSelected(target) {
      if (selectedGradientId) {
        showToast("\u6574\u6761\u6e10\u53d8\u8bf7\u70b9\u51fb\u6bcf\u5957\u8272\u677f\u6700\u5de6\u4fa7\u7684\u6e10\u53d8\u5706");
        return;
      }
      if (!selectedColorGroupId || !sourceColorGroups.has(selectedColorGroupId) || !selectedSource) {
        showToast("\u8bf7\u5148\u9009\u62e9\u6e90\u989c\u8272\u7ec4");
        return;
      }
      if (["object", "layer"].includes(colorScope) && (!selectedColorTarget || !selectedColorTarget.isConnected)) {
        showToast("\u8bf7\u5148\u5728 A \u533a\u70b9\u9009\u4e00\u4e2a\u5bf9\u8c61");
        return;
      }
      const occurrences = colorOccurrencesForScope();
      if (!occurrences.length) { showToast("\u5f53\u524d\u8303\u56f4\u6ca1\u6709\u8be5\u7c7b\u989c\u8272\u5c5e\u6027"); return; }
      const paintChanges = [];
      const replacementColors = new Set();
      occurrences.forEach(entry => {
        const current = paintColor(entry.element, entry.type) || selectedSource;
        const replacement = targetWithSourceAlpha(target, current);
        if (replacement === current) return;
        replacementColors.add(replacement);
        paintChanges.push(...snapshotChange([entry.element], entry.type === "stop" ? "stop-color" : entry.type, replacement));
      });
      if (!paintChanges.length) { showToast("\u5f53\u524d\u8303\u56f4\u5df2\u662f\u76ee\u6807\u989c\u8272"); return; }

      const before = captureSelection();
      const changes = [...paintChanges];
      let afterGroupId = selectedColorGroupId;
      if (["object", "layer"].includes(colorScope)) {
        const fullGroup = itemOccurrences(sourceColorGroups.get(selectedColorGroupId));
        if (occurrences.length < fullGroup.length) {
          afterGroupId = nextColorGroupId();
          occurrences.forEach(entry => {
            const change = attributeChange(entry.element, COLOR_GROUP_ATTRIBUTES[entry.type], afterGroupId);
            if (change) changes.push(change);
          });
        }
      }

      const affectedGroups = groupIdsForOccurrences(occurrences);
      const collisionGroups = new Set();
      sourceColorGroups.forEach(item => {
        if (affectedGroups.has(item.id)) return;
        if (item.colors.some(hex => replacementColors.has(hex))) collisionGroups.add(item.id);
      });
      const replacement = targetWithSourceAlpha(target, selectedSource).toUpperCase();
      const after = {
        ...before,
        source: replacement,
        colorGroupId: afterGroupId,
        colorTarget: selectedColorTarget,
        colorProperty: selectedColorProperty,
        colorScope,
        gradientId: null,
        gradientTarget: null,
        gradientProperty: null
      };
      const scopeNames = { object: "\u5355\u5bf9\u8c61", group: "\u5f53\u524d\u7ec4", layer: "\u5f53\u524d\u56fe\u5c42", "same-color": "\u5168\u56fe\u540c\u8272" };
      const splitNote = afterGroupId !== selectedColorGroupId ? `\uff0c\u5df2\u5206\u51fa ${afterGroupId}` : "";
      const collisionNote = collisionGroups.size ? `\uff1b\u4e0e ${collisionGroups.size} \u4e2a\u5176\u5b83\u7ec4\u540c\u8272\uff0c\u4f46\u4ecd\u4fdd\u6301\u72ec\u7acb` : "";
      commitChanges(changes, before, after, `${scopeNames[colorScope]}\uff1a${paintChanges.length} \u4e2a\u989c\u8272\u5c5e\u6027\u5df2\u66ff\u6362${splitNote}${collisionNote}`);
    }

    function undo() {
      const entry = history.pop();
      if (!entry) return;
      applyChanges(entry.changes, false);
      future.push(entry);
      markPdfPageDirty();
      scanColors(false);
      restoreSelection(entry.before);
      updateHistoryButtons();
      if (entry.changes.some(change => change.kind === "attribute" && change.element === activeSvg() && ["viewBox", "width", "height"].includes(change.name))) fitWindow();
      else requestAnimationFrame(updateObjectOverlay);
    }

    function redo() {
      const entry = future.pop();
      if (!entry) return;
      applyChanges(entry.changes, true);
      history.push(entry);
      markPdfPageDirty();
      scanColors(false);
      restoreSelection(entry.after);
      updateHistoryButtons();
      if (entry.changes.some(change => change.kind === "attribute" && change.element === activeSvg() && ["viewBox", "width", "height"].includes(change.name))) fitWindow();
      else requestAnimationFrame(updateObjectOverlay);
    }

    function updateHistoryButtons() {
      undoBtn.disabled = history.length === 0;
      redoBtn.disabled = future.length === 0;
    }

    function interpolateHex(left, right, amount) {
      const channels = [1, 3, 5].map(index => {
        const start = parseInt(left.slice(index, index + 2), 16);
        const end = parseInt(right.slice(index, index + 2), 16);
        return Math.round(start + (end - start) * amount).toString(16).padStart(2, "0");
      });
      return `#${channels.join("")}`.toUpperCase();
    }

    function paletteColorAt(colors, offset) {
      if (colors.length === 1) return colors[0];
      const position = Math.max(0, Math.min(1, offset)) * (colors.length - 1);
      const leftIndex = Math.min(colors.length - 2, Math.floor(position));
      return interpolateHex(colors[leftIndex], colors[leftIndex + 1], position - leftIndex);
    }

    function uniqueGradientId(svg) {
      let index = 1;
      while (figureRoot.getElementById(`figurechange-gradient-${index}`)) index += 1;
      return `figurechange-gradient-${index}`;
    }

    function materializeGradient(gradient) {
      const definitions = new Map();
      activeSvg().querySelectorAll("linearGradient[id], radialGradient[id]").forEach(element => definitions.set(element.id, element));
      const chain = [];
      const seen = new Set();
      let current = gradient.element;
      while (current && !seen.has(current)) {
        chain.unshift(current);
        seen.add(current);
        current = definitions.get(gradientHrefId(current));
      }

      const clone = gradient.element.cloneNode(true);
      const inheritedAttributes = ["gradientUnits", "gradientTransform", "spreadMethod", "x1", "y1", "x2", "y2", "cx", "cy", "r", "fx", "fy", "fr"];
      chain.forEach(element => inheritedAttributes.forEach(name => {
        if (element.hasAttribute(name)) clone.setAttribute(name, element.getAttribute(name));
      }));
      clone.removeAttribute("href");
      clone.removeAttribute("xlink:href");
      clone.removeAttributeNS("http://www.w3.org/1999/xlink", "href");
      clone.querySelectorAll("stop").forEach(stop => stop.remove());
      const clonedStops = gradient.stops.map(stop => {
        const cloneStop = stop.element.cloneNode(true);
        clone.appendChild(cloneStop);
        return { ...stop, element: cloneStop };
      });
      clone.id = uniqueGradientId(activeSvg());
      return { clone, stops: clonedStops };
    }

    function replaceGradientWithPalette(colors) {
      const gradient = selectedGradientId ? sourceGradients.get(selectedGradientId) : null;
      if (!gradient) { showToast("\u8bf7\u5148\u9009\u62e9\u6e10\u53d8\u5706"); return; }
      if (!Array.isArray(colors) || colors.length < 2) return;

      const before = captureSelection();
      const changes = [];
      let mappedStops = gradient.stops;
      let afterGradientId = gradient.id;

      if (gradientScope === "current") {
        if (!selectedGradientTarget || !selectedGradientProperty || !selectedGradientTarget.isConnected) {
          showToast("\u5f53\u524d\u6e10\u53d8\u4ece B1 \u9009\u4e2d\uff0c\u53ea\u80fd\u66ff\u6362\u5168\u90e8\u5f15\u7528");
          return;
        }
        const materialized = materializeGradient(gradient);
        changes.push(insertionChange(materialized.clone, gradient.element.parentNode, gradient.element.nextSibling));
        changes.push(...snapshotChange([selectedGradientTarget], selectedGradientProperty, `url(#${materialized.clone.id})`));
        mappedStops = materialized.stops;
        afterGradientId = materialized.clone.id;
      }

      mappedStops.forEach(stop => {
        const replacement = targetWithSourceAlpha(paletteColorAt(colors, stop.offset), stop.color);
        changes.push(...snapshotChange([stop.element], "stop-color", replacement));
      });
      gradient.linked.forEach(link => {
        const current = normalizeColor(getComputedStyle(link.element).fill) || link.original || "#000000";
        const replacement = targetWithSourceAlpha(paletteColorAt(colors, link.offset), current);
        changes.push(...snapshotChange([link.element], "fill", replacement));
      });
      const after = {
        ...before,
        source: null,
        gradientId: afterGradientId,
        gradientTarget: selectedGradientTarget,
        gradientProperty: selectedGradientProperty,
        replaceMode: "gradient",
        gradientScope
      };
      const linkedNote = gradient.linked.length ? `\uff0c\u8054\u52a8 ${gradient.linked.length} \u4e2a\u6570\u636e\u8272\u5757` : "";
      commitChanges(changes, before, after, `\u6e10\u53d8\u5df2\u6309 ${colors.length} \u7ea7\u8272\u677f\u91cd\u65b0\u6620\u5c04${linkedNote}`);
    }

    function renderPalettes() {
      palettes.forEach(palette => {
        const row = document.createElement("div");
        row.className = "palette-row";
        const gradientCss = `linear-gradient(90deg, ${palette.colors.join(", ")})`;
        const gradientTarget = `<button class="target-swatch gradient" data-gradient="${palette.code}" title="\u6574\u6761\u6e10\u53d8\u6620\u5c04\u4e3a ${palette.code}"><span class="target-dot" style="background:${gradientCss}"></span><span class="target-code">\u6574\u7ec4</span></button>`;
        const solidTargets = palette.colors.map(color => `<button class="target-swatch" data-color="${color}" title="\u66ff\u6362\u4e3a ${color}"><span class="target-dot" style="background:${color}"></span><span class="target-code">${color}</span></button>`).join("");
        const targets = gradientTarget + solidTargets;
        row.innerHTML = `<span class="palette-name">${palette.code} ${palette.name}</span><span class="target-swatches">${targets}</span>`;
        row.querySelectorAll(".target-swatch[data-color]").forEach(button => button.addEventListener("click", () => replaceSelected(button.dataset.color)));
        row.querySelector(".target-swatch.gradient").addEventListener("click", () => replaceGradientWithPalette(palette.colors));
        paletteList.appendChild(row);
      });
    }

    function selectFromFigure(event) {
      event.preventDefault();
      if (suppressFigureClick) {
        suppressFigureClick = false;
        return;
      }
      if (layoutMode) return;
      if (strokeEditMode) {
        selectStrokeFromFigure(event);
        return;
      }
      const textFragment = event.target instanceof Element ? event.target.closest("tspan, text") : null;
      const textTarget = textFragment ? (textFragment.closest("text") || textFragment) : null;
      setSelectedText(textTarget);
      const target = event.target instanceof Element
        ? event.target.closest("tspan, path, rect, circle, ellipse, polygon, polyline, line, text, use, image, g")
        : null;
      if (!target || target === activeSvg()) return;
      if (target.localName === "image") {
        showToast("\u8be5\u5bf9\u8c61\u662f\u5d4c\u5165\u4f4d\u56fe\uff0c\u5185\u90e8\u989c\u8272\u4e0d\u80fd\u5355\u72ec\u66ff\u6362", 4200);
        return;
      }
      const computed = getComputedStyle(target);
      const fillGradientId = paintServerId(computed.fill);
      const strokeGradientId = paintServerId(computed.stroke);
      if (fillGradientId && sourceGradients.has(fillGradientId)) {
        selectGradient(fillGradientId, target, "fill");
        return;
      }
      if (strokeGradientId && sourceGradients.has(strokeGradientId)) {
        selectGradient(strokeGradientId, target, "stroke");
        return;
      }
      const indirectGradientId = sourcePaintServers.get(fillGradientId) || sourcePaintServers.get(strokeGradientId);
      if (indirectGradientId && sourceGradients.has(indirectGradientId)) {
        selectGradient(indirectGradientId, null, null);
        showToast("\u8be5\u6e10\u53d8\u901a\u8fc7 PDF \u56fe\u6848\u5f15\u7528\uff0c\u5c06\u66ff\u6362\u5168\u90e8\u5f15\u7528", 3600);
        return;
      }
      const fill = normalizeColor(computed.fill);
      const stroke = normalizeColor(computed.stroke);
      const fillStat = fill ? colorStats(fill) : null;
      let candidate = null;
      let candidateType = null;
      if (fill && fillStat.luminance < .985) {
        candidate = fill;
        candidateType = "fill";
        replaceMode = "fill";
      } else if (stroke) {
        candidate = stroke;
        candidateType = "stroke";
        replaceMode = "stroke";
      } else {
        candidate = fill;
        candidateType = "fill";
        replaceMode = "fill";
      }
      if (candidate && sourceColors.has(candidate)) {
        const groupId = target.getAttribute(COLOR_GROUP_ATTRIBUTES[candidateType]);
        if (groupId && sourceColorGroups.has(groupId)) selectColorGroup(groupId, target, candidateType, candidate);
      }
    }

    function safeSvgResourceReference(value) {
      const normalized = String(value || "").trim().replace(/^["']|["']$/g, "").trim();
      const lowered = normalized.toLowerCase();
      return !normalized || normalized.startsWith("#") || lowered.startsWith("data:image/") || lowered.startsWith("data:font/") || lowered.startsWith("data:application/font");
    }

    function unsafeSvgResources(svg) {
      const unsafe = [];
      const inspectCss = value => {
        if (/@import\b/i.test(value)) unsafe.push("@import");
        const pattern = /url\(\s*(["']?)(.*?)\1\s*\)/gi;
        let match;
        while ((match = pattern.exec(value))) {
          if (!safeSvgResourceReference(match[2])) unsafe.push(match[2]);
        }
      };
      [svg, ...svg.querySelectorAll("*")].forEach(node => {
        if (node.localName === "style" && node.textContent) inspectCss(node.textContent);
        [...node.attributes].forEach(attribute => {
          const name = (attribute.localName || attribute.name).toLowerCase();
          if ((name === "href" || name === "src") && !safeSvgResourceReference(attribute.value)) unsafe.push(attribute.value);
          inspectCss(attribute.value);
        });
      });
      return [...new Set(unsafe)];
    }

    function sanitizeSvg(text) {
      const documentSvg = new DOMParser().parseFromString(text, "image/svg+xml");
      if (documentSvg.querySelector("parsererror") || documentSvg.documentElement.tagName.toLowerCase() !== "svg") throw new Error("invalid-svg");
      const svg = documentSvg.documentElement;
      svg.querySelectorAll("script, foreignObject").forEach(node => node.remove());
      [svg, ...svg.querySelectorAll("*")].forEach(node => {
        [...node.attributes].forEach(attribute => {
          if (/^on/i.test(attribute.name)) node.removeAttribute(attribute.name);
        });
      });
      const unsafeResources = unsafeSvgResources(svg);
      if (unsafeResources.length) {
        const error = new Error("external-svg-resource");
        error.externalCount = unsafeResources.length;
        throw error;
      }
      if (!svg.getAttribute("viewBox")) {
        const width = parseSvgLength(svg.getAttribute("width")) || 1000;
        const height = parseSvgLength(svg.getAttribute("height")) || 700;
        svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
      }
      return {
        svg: document.importNode(svg, true),
        elementCount: svg.querySelectorAll("*").length
      };
    }

    function loadSvgText(text, name, options = {}) {
      try {
        const result = sanitizeSvg(text);
        if (result.elementCount > LARGE_ELEMENT_COUNT && !window.confirm(`\u8be5 SVG \u5305\u542b ${result.elementCount} \u4e2a\u5bf9\u8c61\uff0c\u53ef\u80fd\u5361\u987f\u3002\u4ecd\u8981\u5bfc\u5165\u5417\uff1f`)) return false;
        if (!options.preservePdf) resetPdfState();
        cancelObjectPointer();
        layoutMode = false;
        strokeEditMode = false;
        figureHost.classList.remove("layout-mode", "object-dragging", "stroke-edit-mode");
        selectedObjects.forEach(object => object.removeAttribute("data-figurechange-object-selected"));
        selectedObjects = [];
        if (selectedStrokeElement) selectedStrokeElement.removeAttribute("data-figurechange-stroke-selected");
        selectedStrokeElement = null; selectedStrokeGroupId = null; strokeScope = "current"; strokeScopeControl.value = strokeScope;
        setActiveSvg(result.svg);
        currentFileName = name || "figure.svg";
        updateFileMeta();
        history = []; future = []; selectedSource = null;
        selectedColorGroupId = null; selectedColorTarget = null; selectedColorProperty = null;
        selectedGradientId = null; selectedGradientTarget = null; selectedGradientProperty = null;
        selectedTextElement = null; textScope = "current"; textScopeControl.value = textScope;
        sourcePageIndex = 0; sourceQuery = ""; sourceSearch.value = "";
        bindFigureInteractions(activeSvg());
        scanColors(false); updateHistoryButtons(); updateTextControls(); updateStrokeControls(); updateLayoutControls(); fitWindow();
        return true;
      } catch (error) {
        if (error.message === "external-svg-resource") {
          showToast(`SVG \u542b ${error.externalCount || 1} \u4e2a\u672a\u5d4c\u5165\u7684\u5916\u90e8\u8d44\u6e90\uff1b\u8bf7\u5148\u5d4c\u5165\u56fe\u7247\u3001\u5b57\u4f53\u6216\u7b26\u53f7`, 5600);
        } else {
          showToast("\u65e0\u6cd5\u8bfb\u53d6\u8be5 SVG \u6587\u4ef6");
        }
        return false;
      }
    }

    function cleanClone() {
      const clone = activeSvg().cloneNode(true);
      clone.querySelectorAll("script, foreignObject").forEach(node => node.remove());
      [clone, ...clone.querySelectorAll("*")].forEach(node => {
        node.removeAttribute("data-selected-source");
        node.removeAttribute("data-figurechange-text-selected");
        node.removeAttribute("data-figurechange-stroke-selected");
        node.removeAttribute("data-figurechange-object-selected");
        node.removeAttribute("data-figurechange-color-highlight");
        node.removeAttribute("data-figurechange-root");
        [...node.attributes].forEach(attribute => { if (/^on/i.test(attribute.name)) node.removeAttribute(attribute.name); });
      });
      clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
      return clone;
    }

    function downloadBlob(blob, name) {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }

    function downloadText(text, name, type = "image/svg+xml;charset=utf-8") {
      downloadBlob(new Blob([text], { type }), name);
    }

    function exportSvgFigure() {
      const xml = serializeActiveSvg();
      downloadText(xml, exportStem() + "_recolored.svg");
      showToast("SVG \u5df2\u5bfc\u51fa");
    }

    function exportProject() {
      const project = {
        schema: "figurechange-project",
        schemaVersion: 1,
        appVersion: FIGURECHANGE_VERSION,
        fileName: currentFileName,
        savedAt: new Date().toISOString(),
        svg: serializeActiveSvg(),
        settings: {
          colorScope,
          gradientScope,
          replaceMode,
          showAll,
          sourceQuery,
          boardSizeMode: boardSizeMode.value,
          pdfImportMode,
          strokeScope,
          zoom
        },
        selection: {
          colorGroupId: selectedColorGroupId,
          source: selectedSource,
          gradientId: selectedGradientId,
          strokeGroupId: selectedStrokeGroupId
        }
      };
      downloadText(JSON.stringify(project), exportStem() + ".fcproj", "application/vnd.figurechange+json;charset=utf-8");
      showToast("Figurechange \u9879\u76ee\u5df2\u5bfc\u51fa\uff0c\u989c\u8272\u7ec4\u4fe1\u606f\u5df2\u4fdd\u7559", 3600);
    }

    async function exportPdfFigure() {
      setBusy(true, "\u6b63\u5728\u751f\u6210 PDF\u2026");
      try {
        await ensurePdfService();
        const svgPayload = serializeActiveSvg();
        const requiresChromium = /<(?:[A-Za-z_][\w.-]*:)?(?:linearGradient|radialGradient)\b/i.test(svgPayload)
          || svgPayload.includes('data-figurechange-pdf-fonts="embedded"');
        if (requiresChromium && pdfServiceHealth && pdfServiceHealth.chromiumAvailable === false) {
          throw new Error("\u5f53\u524d\u56fe\u7684\u6e10\u53d8\u6216\u5d4c\u5165\u5b57\u4f53 PDF \u5bfc\u51fa\u9700\u8981 Chrome\u3001Edge\u3001Brave \u6216 Chromium");
        }
        const response = await fetch(`${PDF_API_BASE}/api/svg-to-pdf`, {
          method: "POST",
          headers: apiHeaders({ "Content-Type": "image/svg+xml; charset=utf-8" }),
          body: svgPayload
        });
        if (!response.ok) {
          const fallback = response.status === 404
            ? "PDF \u5bfc\u51fa\u9700\u901a\u8fc7\u672c\u5730\u542f\u52a8\u5668\u6253\u5f00\u7f16\u8f91\u5668"
            : "PDF \u5bfc\u51fa\u5931\u8d25";
          throw new Error(await responseError(response, fallback));
        }
        downloadBlob(await response.blob(), exportStem() + "_recolored.pdf");
        showToast("PDF \u5df2\u5bfc\u51fa");
      } catch (error) {
        const message = error && error.message;
        showToast(message || "PDF \u5bfc\u51fa\u5931\u8d25", 4600);
      } finally {
        setBusy(false);
        updateFileMeta();
      }
    }

    function exportCurrentFigure() {
      if (exportFormat.value === "pdf") exportPdfFigure();
      else if (exportFormat.value === "project") exportProject();
      else exportSvgFigure();
    }

    function escapeXml(value) {
      return value.replace(/[&<>"]/g, character => `&#${character.charCodeAt(0)};`);
    }

    function paletteBoardMarkup(x, top) {
      const rowHeight = 60;
      const definitions = [];
      const rows = palettes.map((palette, row) => {
        const y = top + row * rowHeight;
        const gradientId = `figurechange-target-gradient-${row}`;
        const gradientX = x + 108;
        definitions.push(`<linearGradient id="${gradientId}" gradientUnits="userSpaceOnUse" x1="${gradientX - 13}" y1="${y + 19}" x2="${gradientX + 13}" y2="${y + 19}">${palette.colors.map((color, index) => `<stop offset="${index * 25}%" stop-color="${color}"/>`).join("")}</linearGradient>`);
        const gradientCircle = `<circle cx="${gradientX}" cy="${y + 19}" r="13" fill="url(#${gradientId})"/><text x="${gradientX}" y="${y + 43}" text-anchor="middle" font-family="Arial" font-size="6.5" fill="#3F474B">GRAD</text>`;
        const circles = palette.colors.map((color, index) => {
          const cx = x + 108 + (index + 1) * 45;
          return `<circle cx="${cx}" cy="${y + 19}" r="14" fill="${color}"/><text x="${cx}" y="${y + 43}" text-anchor="middle" font-family="Arial" font-size="7" fill="#3F474B">${color}</text>`;
        }).join("");
        return `<text x="${x}" y="${y + 23}" font-family="Arial, Microsoft YaHei" font-size="11" font-weight="700" fill="#22292C">${palette.code} ${escapeXml(palette.name)}</text>${gradientCircle}${circles}`;
      }).join("");
      return `<defs>${definitions.join("")}</defs>${rows}`;
    }

    function sourceBoardLayout(x, top) {
      const entries = [
        ...[...sourceGradients.values()].sort((a, b) => b.users.length - a.users.length).map(item => ({ kind: "gradient", ...item })),
        ...[...sourceColorGroups.values()].sort((a, b) => b.count - a.count || a.id.localeCompare(b.id)).map(item => ({ kind: "color-group", ...item }))
      ];
      const columns = 10;
      const rowsPerPage = 48;
      const pageCapacity = columns * rowsPerPage;
      const columnWidth = 64;
      const rowHeight = 50;
      const pageCount = Math.max(1, Math.ceil(entries.length / pageCapacity));
      const gridColumns = Math.ceil(Math.sqrt(pageCount));
      const gridRows = Math.ceil(pageCount / gridColumns);
      const visibleRows = entries.length ? Math.min(rowsPerPage, Math.ceil(Math.min(entries.length, pageCapacity) / columns)) : 2;
      const panelWidth = columns * columnWidth + 20;
      const panelHeight = 48 + visibleRows * rowHeight + 14;
      const gap = 18;
      const gradientDefinitions = [];
      const pages = Array.from({ length: pageCount }, (_, pageIndex) => {
        const pageX = x + (pageIndex % gridColumns) * (panelWidth + gap);
        const pageY = top + Math.floor(pageIndex / gridColumns) * (panelHeight + gap);
        const pageEntries = entries.slice(pageIndex * pageCapacity, (pageIndex + 1) * pageCapacity);
        const marks = pageEntries.map((entry, index) => {
          const column = index % columns;
          const row = Math.floor(index / columns);
          const cx = pageX + 10 + column * columnWidth + columnWidth / 2;
          const y = pageY + 42 + row * rowHeight;
          if (entry.kind === "gradient") {
            const previewId = `figurechange-board-gradient-${pageIndex}-${index}`;
            const stops = entry.stops.map(stop => `<stop offset="${(stop.offset * 100).toFixed(3)}%" stop-color="${stop.color}" stop-opacity="${stop.opacity}"/>`).join("");
            const definition = entry.type === "radialGradient"
              ? `<radialGradient id="${previewId}" gradientUnits="userSpaceOnUse" cx="${cx}" cy="${y + 14}" r="12">${stops}</radialGradient>`
              : `<linearGradient id="${previewId}" gradientUnits="userSpaceOnUse" x1="${cx - 12}" y1="${y + 14}" x2="${cx + 12}" y2="${y + 14}">${stops}</linearGradient>`;
            gradientDefinitions.push(definition);
            const label = `G:${entry.id}`;
            return `<circle cx="${cx}" cy="${y + 14}" r="12" fill="url(#${previewId})"/><text x="${cx}" y="${y + 36}" text-anchor="middle" font-family="Arial" font-size="6.5" fill="#3F474B">${escapeXml(label.length > 11 ? label.slice(0, 8) + "..." : label)}</text>`;
          }
          return `<circle cx="${cx}" cy="${y + 14}" r="12" fill="${entry.hex}"/><text x="${cx}" y="${y + 36}" text-anchor="middle" font-family="Arial" font-size="5.8" fill="#3F474B">${entry.id} ${entry.hex}</text>`;
        }).join("");
        const empty = pageEntries.length ? "" : `<text x="${pageX + panelWidth / 2}" y="${pageY + 92}" text-anchor="middle" font-family="Arial" font-size="12" fill="#7A858A">NO SOURCE COLORS</text>`;
        return `<rect x="${pageX}" y="${pageY}" width="${panelWidth}" height="${panelHeight}" fill="#F6F8F8"/><text x="${pageX + 14}" y="${pageY + 28}" font-family="Arial" font-size="16" font-weight="700" fill="#202629">B1  SOURCE COLORS / GRADIENTS  ${pageIndex + 1}/${pageCount}</text>${marks}${empty}`;
      }).join("");
      return {
        markup: pages,
        defs: gradientDefinitions.join(""),
        width: gridColumns * panelWidth + Math.max(0, gridColumns - 1) * gap,
        height: gridRows * panelHeight + Math.max(0, gridRows - 1) * gap,
        pageCount
      };
    }

    function exportAiBoard() {
      const figure = cleanClone();
      const geometry = svgGeometry(activeSvg());
      const mode = boardSizeMode.value;
      let figureWidth = 820;
      let figureHeight = 748;
      let aFrameWidth = 850;
      let aFrameHeight = 790;

      if (mode === "expand") {
        const scale = Math.min(1, 1600 / geometry.naturalWidth, 1800 / geometry.naturalHeight);
        figureWidth = Math.max(1, geometry.naturalWidth * scale);
        figureHeight = Math.max(1, geometry.naturalHeight * scale);
        aFrameWidth = Math.max(850, figureWidth + 24);
        aFrameHeight = Math.max(790, figureHeight + 44);
      } else if (mode === "original") {
        figureWidth = Math.max(1, geometry.naturalWidth);
        figureHeight = Math.max(1, geometry.naturalHeight);
        if ((figureWidth > 10000 || figureHeight > 10000 || figureWidth * figureHeight > 50000000) && !window.confirm(`\u539f\u5c3a\u5bf8\u753b\u677f\u5c06\u8fbe ${Math.round(figureWidth)} \u00d7 ${Math.round(figureHeight)} px\uff0c\u53ef\u80fd\u5f88\u5927\u3002\u4ecd\u8981\u5bfc\u51fa\u5417\uff1f`)) return;
        aFrameWidth = figureWidth + 24;
        aFrameHeight = figureHeight + 44;
      }

      figure.style.removeProperty("width");
      figure.style.removeProperty("height");
      figure.style.removeProperty("max-width");
      figure.setAttribute("x", "0");
      figure.setAttribute("y", "0");
      figure.setAttribute("width", String(figureWidth));
      figure.setAttribute("height", String(figureHeight));
      figure.setAttribute("preserveAspectRatio", mode === "fit" ? "xMidYMid meet" : "xMinYMin meet");
      figure.setAttribute("overflow", mode === "original" ? "visible" : "hidden");

      const aX = 24;
      const aY = 60;
      const figureX = aX + 12;
      const figureY = aY + 22;
      const b1X = aX + aFrameWidth + 26;
      const sourceLayout = sourceBoardLayout(b1X, 60);
      const b2X = b1X + sourceLayout.width + 30;
      const boardWidth = b2X + 410;
      const boardHeight = Math.max(1305, aY + aFrameHeight + 24, 80 + sourceLayout.height);
      const board = `<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="${boardWidth}" height="${boardHeight}" viewBox="0 0 ${boardWidth} ${boardHeight}"><defs>${sourceLayout.defs}</defs><rect width="${boardWidth}" height="${boardHeight}" fill="#FFFFFF"/><text x="${aX + 12}" y="43" font-family="Arial" font-size="20" font-weight="700" fill="#202629">A  FIGURE</text><rect x="${aX}" y="${aY}" width="${aFrameWidth}" height="${aFrameHeight}" fill="#FFFFFF" stroke="#C7CED1"/><g transform="translate(${figureX},${figureY})">${new XMLSerializer().serializeToString(figure)}</g>${sourceLayout.markup}<text x="${b2X + 14}" y="43" font-family="Arial" font-size="20" font-weight="700" fill="#202629">B2  TARGET PALETTES</text><rect x="${b2X}" y="60" width="386" height="1225" fill="#FAFBFB"/>${paletteBoardMarkup(b2X + 18, 76)}</svg>`;
      downloadText(board, exportStem() + "_AI_palette_board.svg");
      showToast("Illustrator \u8272\u677f\u677f\u5df2\u5bfc\u51fa");
    }

    function setZoom(value) {
      zoom = Math.max(.35, Math.min(2.3, value));
      shell.style.transform = `scale(${zoom})`;
      zoomStage.style.width = `${Math.max(1, shell.offsetWidth * zoom)}px`;
      zoomStage.style.height = `${Math.max(1, shell.offsetHeight * zoom)}px`;
      requestAnimationFrame(updateObjectOverlay);
    }

    function fitWindow() {
      const geometry = svgGeometry(activeSvg());
      const maxWidth = Math.max(240, Math.min(1000, wrap.clientWidth - 48));
      const maxHeight = Math.max(240, wrap.clientHeight - 48);
      const previewScale = Math.min(maxWidth / geometry.naturalWidth, maxHeight / geometry.naturalHeight);
      figureHost.style.width = `${Math.max(1, geometry.naturalWidth * previewScale)}px`;
      figureHost.style.height = `${Math.max(1, geometry.naturalHeight * previewScale)}px`;
      setZoom(1);
      wrap.scrollTo({ top: 0, left: 0 });
      requestAnimationFrame(updateObjectOverlay);
    }

    function showToast(message, duration = 1800) {
      toast.textContent = message; toast.classList.add("show");
      clearTimeout(showToast.timer); showToast.timer = setTimeout(() => toast.classList.remove("show"), duration);
    }

    function readSvgFile(file) {
      if (file.size > LARGE_FILE_BYTES && !window.confirm(`\u8be5 SVG \u7ea6 ${(file.size / 1024 / 1024).toFixed(1)} MB\uff0c\u89e3\u6790\u53ef\u80fd\u5361\u987f\u3002\u4ecd\u8981\u5bfc\u5165\u5417\uff1f`)) return;
      const reader = new FileReader();
      reader.onload = () => loadSvgText(reader.result, file.name);
      reader.readAsText(file);
    }

    async function readProjectFile(file) {
      if (file.size > LARGE_FILE_BYTES && !window.confirm(`\u8be5\u9879\u76ee\u7ea6 ${(file.size / 1024 / 1024).toFixed(1)} MB\uff0c\u89e3\u6790\u53ef\u80fd\u5361\u987f\u3002\u4ecd\u8981\u5bfc\u5165\u5417\uff1f`)) return;
      setBusy(true, `\u6b63\u5728\u6253\u5f00 ${file.name}\u2026`);
      try {
        const project = JSON.parse(await file.text());
        if (project.schema !== "figurechange-project" || project.schemaVersion !== 1 || typeof project.svg !== "string") throw new Error("invalid-project");
        const loaded = loadSvgText(project.svg, project.fileName || file.name.replace(/\.fcproj$/i, ".svg"));
        if (!loaded) return;
        const settings = project.settings || {};
        if (["object", "group", "layer", "same-color"].includes(settings.colorScope)) colorScope = settings.colorScope;
        if (["current", "all"].includes(settings.gradientScope)) gradientScope = settings.gradientScope;
        if (["fill", "stroke", "stop", "gradient", "both"].includes(settings.replaceMode)) replaceMode = settings.replaceMode;
        showAll = settings.showAll !== false;
        sourceQuery = typeof settings.sourceQuery === "string" ? settings.sourceQuery : "";
        sourceSearch.value = sourceQuery;
        if (["fit", "expand", "original"].includes(settings.boardSizeMode)) boardSizeMode.value = settings.boardSizeMode;
        if (["embedded-fonts", "system-fonts"].includes(settings.pdfImportMode)) selectPdfImportMode(settings.pdfImportMode);
        if (["current", "group", "layer", "all"].includes(settings.strokeScope)) strokeScope = settings.strokeScope;
        replaceModeControl.value = replaceMode;
        colorScopeControl.value = colorScope;
        gradientScopeControl.value = gradientScope;
        document.getElementById("colorFilter").setAttribute("aria-pressed", String(!showAll));
        document.getElementById("allFilter").setAttribute("aria-pressed", String(showAll));
        const savedGroup = project.selection?.colorGroupId;
        const savedGradient = project.selection?.gradientId;
        if (savedGradient && sourceGradients.has(savedGradient)) selectGradient(savedGradient, null, null);
        else if (savedGroup && sourceColorGroups.has(savedGroup)) selectColorGroup(savedGroup, null, null, project.selection?.source || null);
        else { renderSources(); updateSelected(); }
        const savedStrokeGroup = project.selection?.strokeGroupId;
        if (savedStrokeGroup && strokeWidthGroups.has(savedStrokeGroup)) {
          const element = strokeWidthGroups.get(savedStrokeGroup).elements[0] || null;
          strokeScopeControl.value = strokeScope;
          setStrokeEditMode(Boolean(element));
          setSelectedStroke(element);
        }
        const savedZoom = Number(settings.zoom);
        if (Number.isFinite(savedZoom)) requestAnimationFrame(() => setZoom(savedZoom));
        showToast(`\u9879\u76ee\u5df2\u6253\u5f00\uff1a${sourceColorGroups.size} \u4e2a\u72ec\u7acb\u989c\u8272\u7ec4`, 3600);
      } catch (error) {
        if (error.message !== "invalid-project") console.error(error);
        showToast("\u65e0\u6cd5\u8bfb\u53d6\u8be5 Figurechange \u9879\u76ee", 4600);
      } finally {
        setBusy(false);
      }
    }

    async function addSvgFileAsObject(file) {
      if (file.size > LARGE_FILE_BYTES && !window.confirm(`\u8be5 SVG \u7ea6 ${(file.size / 1024 / 1024).toFixed(1)} MB\uff0c\u89e3\u6790\u53ef\u80fd\u5361\u987f\u3002\u4ecd\u8981\u6dfb\u52a0\u5417\uff1f`)) return false;
      setBusy(true, `\u6b63\u5728\u6dfb\u52a0 ${file.name}\u2026`);
      try {
        const text = await file.text();
        const result = sanitizeSvg(text);
        if (result.elementCount > LARGE_ELEMENT_COUNT && !window.confirm(`\u8be5 SVG \u5305\u542b ${result.elementCount} \u4e2a\u5bf9\u8c61\uff0c\u53ef\u80fd\u5361\u987f\u3002\u4ecd\u8981\u6dfb\u52a0\u5417\uff1f`)) return false;
        addSvgObject(result.svg, file.name);
        return true;
      } catch (error) {
        if (error.message === "external-svg-resource") showToast(`SVG \u542b ${error.externalCount || 1} \u4e2a\u672a\u5d4c\u5165\u7684\u5916\u90e8\u8d44\u6e90`, 5200);
        else showToast(`\u65e0\u6cd5\u6dfb\u52a0 ${file.name}`, 4200);
        return false;
      } finally {
        setBusy(false);
      }
    }

    async function addPdfFileAsObject(file) {
      if (file.size > LARGE_FILE_BYTES && !window.confirm(`\u8be5 PDF \u7ea6 ${(file.size / 1024 / 1024).toFixed(1)} MB\uff0c\u77e2\u91cf\u8f6c\u6362\u53ef\u80fd\u9700\u8981\u8f83\u957f\u65f6\u95f4\u3002\u4ecd\u8981\u6dfb\u52a0\u5417\uff1f`)) return false;
      let temporaryDocumentId = null;
      setBusy(true, `\u6b63\u5728\u6253\u5f00 ${file.name}\u2026`);
      try {
        await ensurePdfService();
        const openResponse = await fetch(`${PDF_API_BASE}/api/pdf/open?filename=${encodeURIComponent(file.name)}`, {
          method: "POST",
          headers: apiHeaders({ "Content-Type": "application/pdf" }),
          body: file
        });
        if (!openResponse.ok) throw new Error(await responseError(openResponse, "PDF \u6253\u5f00\u5931\u8d25"));
        const documentInfo = await openResponse.json();
        temporaryDocumentId = documentInfo.documentId;
        const pageCount = Math.max(1, Number(documentInfo.pageCount) || 1);
        let pageNumber = 1;
        if (pageCount > 1) {
          const answer = window.prompt(`\u8be5 PDF \u5171 ${pageCount} \u9875\uff0c\u8bf7\u8f93\u5165\u8981\u6dfb\u52a0\u7684\u9875\u7801\uff1a`, "1");
          if (answer === null) return false;
          pageNumber = Number.parseInt(answer, 10);
          if (!Number.isInteger(pageNumber) || pageNumber < 1 || pageNumber > pageCount) throw new Error(`\u9875\u7801\u9700\u5728 1\u2013${pageCount} \u4e4b\u95f4`);
        }
        setBusy(true, `\u6b63\u5728\u8f6c\u6362 PDF \u7b2c ${pageNumber} \u9875\u2026`);
        const pageResponse = await fetch(`${PDF_API_BASE}/api/pdf/page?id=${encodeURIComponent(temporaryDocumentId)}&page=${pageNumber}&mode=${encodeURIComponent(pdfImportMode)}`, { headers: apiHeaders() });
        if (!pageResponse.ok) throw new Error(await responseError(pageResponse, "PDF \u9875\u9762\u8f6c\u6362\u5931\u8d25"));
        const svgText = await pageResponse.text();
        const result = sanitizeSvg(svgText);
        if (result.elementCount > LARGE_ELEMENT_COUNT && !window.confirm(`\u8be5 PDF \u9875\u5305\u542b ${result.elementCount} \u4e2a\u5bf9\u8c61\uff0c\u53ef\u80fd\u5361\u987f\u3002\u4ecd\u8981\u6dfb\u52a0\u5417\uff1f`)) return false;
        addSvgObject(result.svg, `${fileStem(file.name)}_page_${pageNumber}.pdf`);
        const textElements = Number(pageResponse.headers.get("X-PDF-Text-Elements") || 0);
        showToast(textElements ? `\u5df2\u6dfb\u52a0 PDF \u7b2c ${pageNumber} \u9875\uff0c\u4fdd\u7559 ${textElements} \u4e2a\u53ef\u7f16\u8f91\u6587\u5b57` : `\u5df2\u6dfb\u52a0 PDF \u7b2c ${pageNumber} \u9875`, 4200);
        return true;
      } catch (error) {
        showToast(error.message || "PDF \u56fe\u5c42\u6dfb\u52a0\u5931\u8d25", 5200);
        return false;
      } finally {
        if (temporaryDocumentId) {
          fetch(`${PDF_API_BASE}/api/pdf/document?id=${encodeURIComponent(temporaryDocumentId)}`, { method: "DELETE", headers: apiHeaders() }).catch(() => {});
        }
        setBusy(false);
      }
    }

    async function readObjectFile(file) {
      const lowerName = file.name.toLowerCase();
      if (file.type === "application/pdf" || lowerName.endsWith(".pdf")) return addPdfFileAsObject(file);
      if (file.type === "image/svg+xml" || lowerName.endsWith(".svg")) return addSvgFileAsObject(file);
      showToast("\u8bf7\u9009\u62e9 SVG \u6216 PDF \u6587\u4ef6");
      return false;
    }

    function restorePdfPageState(state) {
      setActiveSvg(state.svg);
      currentFileName = pdfFileName;
      history = state.history;
      future = state.future;
      selectedSource = state.selectedSource;
      selectedColorGroupId = state.selectedColorGroupId || null;
      selectedColorTarget = state.selectedColorTarget || null;
      selectedColorProperty = state.selectedColorProperty || null;
      selectedGradientId = state.selectedGradientId || null;
      selectedGradientTarget = state.selectedGradientTarget || null;
      selectedGradientProperty = state.selectedGradientProperty || null;
      textScope = state.textScope || "current";
      setSelectedText(state.selectedTextElement || null);
      strokeScope = state.strokeScope || "current";
      const savedStrokeMode = Boolean(state.strokeEditMode);
      const savedStrokeElement = state.selectedStrokeElement && state.selectedStrokeElement.isConnected
        ? state.selectedStrokeElement
        : null;
      const savedLayoutMode = Boolean(state.layoutMode);
      const savedObjects = (state.selectedObjects || []).filter(object => object && object.isConnected);
      layoutMode = savedLayoutMode;
      selectedObjects = [];
      sourcePageIndex = state.sourcePageIndex;
      sourceQuery = state.sourceQuery;
      showAll = state.showAll;
      replaceMode = state.replaceMode;
      colorScope = state.colorScope || "group";
      gradientScope = state.gradientScope || (selectedGradientTarget ? "current" : "all");
      sourceSearch.value = sourceQuery;
      replaceModeControl.value = replaceMode;
      colorScopeControl.value = colorScope;
      gradientScopeControl.value = gradientScope;
      textScopeControl.value = textScope;
      strokeScopeControl.value = strokeScope;
      document.getElementById("colorFilter").setAttribute("aria-pressed", String(!showAll));
      document.getElementById("allFilter").setAttribute("aria-pressed", String(showAll));
      updateFileMeta();
      scanColors(true);
      updateHistoryButtons();
      updateTextControls();
      setStrokeEditMode(savedStrokeMode && !savedLayoutMode);
      setSelectedStroke(strokeEditMode ? savedStrokeElement : null);
      setLayoutMode(savedLayoutMode);
      setSelectedObjects(savedLayoutMode ? savedObjects : []);
      fitWindow();
      setZoom(state.zoom);
    }

    async function loadPdfPage(pageNumber) {
      if (busy || !pdfDocumentId || pageNumber < 1 || pageNumber > pdfPageCount || pageNumber === pdfPageNumber) return;
      const previousPage = pdfPageNumber;
      storeCurrentPdfPage();
      setBusy(true, `\u6b63\u5728\u8f6c\u6362 PDF \u7b2c ${pageNumber} \u9875\u2026`);
      try {
        const savedState = pdfPageStates.get(pageNumber);
        if (savedState) {
          pdfPageNumber = pageNumber;
          restorePdfPageState(savedState);
          return;
        }
        await ensurePdfService();
        let svgText;
        let embeddedImages = 0;
        let vectorizedGradients = 0;
        let vectorizedGradientMasks = 0;
        let vectorizedSegmentedGradients = 0;
        let linkedGradientElements = 0;
        let textElements = 0;
        let embeddedFonts = 0;
        let skippedFonts = 0;
        let normalizedFonts = 0;
        const response = await fetch(`${PDF_API_BASE}/api/pdf/page?id=${encodeURIComponent(pdfDocumentId)}&page=${pageNumber}&mode=${encodeURIComponent(pdfImportMode)}`, {
          headers: apiHeaders()
        });
        if (!response.ok) throw new Error(await responseError(response, "PDF \u9875\u9762\u8f6c\u6362\u5931\u8d25"));
        embeddedImages = Number(response.headers.get("X-PDF-Embedded-Images") || 0);
        vectorizedGradients = Number(response.headers.get("X-PDF-Vectorized-Gradients") || 0);
        vectorizedGradientMasks = Number(response.headers.get("X-PDF-Vectorized-Gradient-Masks") || 0);
        vectorizedSegmentedGradients = Number(response.headers.get("X-PDF-Vectorized-Segmented-Gradients") || 0);
        linkedGradientElements = Number(response.headers.get("X-PDF-Linked-Gradient-Elements") || 0);
        textElements = Number(response.headers.get("X-PDF-Text-Elements") || 0);
        embeddedFonts = Number(response.headers.get("X-PDF-Embedded-Fonts") || 0);
        skippedFonts = Number(response.headers.get("X-PDF-Skipped-Fonts") || 0);
        normalizedFonts = Number(response.headers.get("X-PDF-Normalized-Fonts") || 0);
        svgText = await response.text();
        pdfPageNumber = pageNumber;
        if (!loadSvgText(svgText, pdfFileName, { preservePdf: true })) {
          pdfPageNumber = previousPage;
          throw new Error("PDF \u9875\u9762\u672a\u52a0\u8f7d");
        }
        const notices = [];
        if (textElements) notices.push(`\u4fdd\u7559 ${textElements} \u4e2a\u53ef\u7f16\u8f91\u6587\u5b57\u5bf9\u8c61`);
        if (embeddedFonts) notices.push(`\u5d4c\u5165 ${embeddedFonts} \u4e2a\u539f\u5b57\u4f53`);
        if (skippedFonts) notices.push(`${skippedFonts} \u4e2a\u5b57\u4f53\u65e0\u6cd5\u5d4c\u5165`);
        if (normalizedFonts) notices.push(`\u517c\u5bb9 ${normalizedFonts} \u7c7b\u7cfb\u7edf\u5b57\u4f53`);
        if (vectorizedGradients) {
          const maskNote = vectorizedGradientMasks ? ` / ${vectorizedGradientMasks} \u6761\u900f\u660e\u906e\u7f69` : "";
          const segmentedNote = vectorizedSegmentedGradients ? ` / ${vectorizedSegmentedGradients} \u6761\u5206\u6bb5\u8272\u5e26` : "";
          const linkedNote = linkedGradientElements ? ` / \u5173\u8054 ${linkedGradientElements} \u4e2a\u6570\u636e\u8272\u5757` : "";
          notices.push(`\u8fd8\u539f ${vectorizedGradients} \u6761\u77e2\u91cf\u6e10\u53d8${segmentedNote}${linkedNote}${maskNote}`);
        }
        if (embeddedImages) notices.push(`${embeddedImages} \u4e2a\u5d4c\u5165\u4f4d\u56fe`);
        if (notices.length) showToast(notices.join("\uff1b"), 5600);
      } catch (error) {
        showToast(error.message || "PDF \u9875\u9762\u52a0\u8f7d\u5931\u8d25", 4600);
      } finally {
        setBusy(false);
        updateFileMeta();
      }
    }

    async function openPdfFile(file, importMode = pdfImportMode) {
      if (file.size > LARGE_FILE_BYTES && !window.confirm(`\u8be5 PDF \u7ea6 ${(file.size / 1024 / 1024).toFixed(1)} MB\uff0c\u77e2\u91cf\u8f6c\u6362\u53ef\u80fd\u9700\u8981\u8f83\u957f\u65f6\u95f4\u3002\u4ecd\u8981\u5bfc\u5165\u5417\uff1f`)) return;
      setBusy(true, "\u6b63\u5728\u6253\u5f00 PDF\u2026");
      try {
        await ensurePdfService();
        const response = await fetch(`${PDF_API_BASE}/api/pdf/open?filename=${encodeURIComponent(file.name)}`, {
          method: "POST",
          headers: apiHeaders({ "Content-Type": "application/pdf" }),
          body: file
        });
        if (!response.ok) {
          const fallback = response.status === 404
            ? "PDF \u5bfc\u5165\u9700\u901a\u8fc7\u684c\u9762\u542f\u52a8\u5668\u6253\u5f00\u7f16\u8f91\u5668"
            : "PDF \u6253\u5f00\u5931\u8d25";
          throw new Error(await responseError(response, fallback));
        }
        const result = await response.json();
        resetPdfState();
        selectPdfImportMode(importMode);
        pdfDocumentId = result.documentId;
        pdfPageCount = Number(result.pageCount);
        pdfFileName = result.fileName || file.name;
        currentFileName = pdfFileName;
        updateFileMeta();
      } catch (error) {
        const message = error && error.message;
        showToast(message || "PDF \u6253\u5f00\u5931\u8d25", 5200);
        setBusy(false);
        updateFileMeta();
        return;
      }
      setBusy(false);
      await loadPdfPage(1);
    }

    function readFigureFile(file) {
      const lowerName = file.name.toLowerCase();
      if (lowerName.endsWith(".fcproj")) readProjectFile(file);
      else if (file.type === "application/pdf" || lowerName.endsWith(".pdf")) requestPdfImport(file);
      else if (file.type === "image/svg+xml" || lowerName.endsWith(".svg")) readSvgFile(file);
      else showToast("\u8bf7\u9009\u62e9 SVG\u3001PDF \u6216 .fcproj \u6587\u4ef6");
    }

    try {
      selectPdfImportMode(localStorage.getItem("figurechange-pdf-import-mode") || "embedded-fonts");
    } catch (_) {
      selectPdfImportMode("embedded-fonts");
    }
    pdfImportModeButtons.forEach(button => {
      button.addEventListener("click", () => selectPdfImportMode(button.dataset.pdfImportMode));
    });
    pdfImportCancel.addEventListener("click", () => {
      pendingPdfFile = null;
      pdfImportDialog.close();
    });
    pdfImportConfirm.addEventListener("click", () => {
      const file = pendingPdfFile;
      pendingPdfFile = null;
      pdfImportDialog.close();
      if (file) openPdfFile(file, pdfImportMode);
    });
    pdfImportDialog.addEventListener("cancel", () => { pendingPdfFile = null; });

    layoutModeButton.addEventListener("click", () => setLayoutMode(!layoutMode));
    objectInput.addEventListener("change", async event => {
      const files = [...event.target.files];
      event.target.value = "";
      for (const file of files) await readObjectFile(file);
    });
    duplicateObjectButton.addEventListener("click", duplicateSelectedObjects);
    deleteObjectButton.addEventListener("click", deleteSelectedObjects);
    rotateLeftButton.addEventListener("click", () => rotateSelected(-90));
    rotateRightButton.addEventListener("click", () => rotateSelected(90));
    sendBackButton.addEventListener("click", () => reorderSelectedObjects("back"));
    stepBackButton.addEventListener("click", () => reorderSelectedObjects("backward"));
    stepFrontButton.addEventListener("click", () => reorderSelectedObjects("forward"));
    bringFrontButton.addEventListener("click", () => reorderSelectedObjects("front"));
    applyAlignButton.addEventListener("click", () => alignSelectedObjects(alignModeControl.value));
    distributeHorizontalButton.addEventListener("click", () => distributeSelectedObjects("x"));
    distributeVerticalButton.addEventListener("click", () => distributeSelectedObjects("y"));
    fitArtworkButton.addEventListener("click", fitCanvasToArtwork);
    objectOverlay.addEventListener("pointerdown", event => {
      if (event.target instanceof Element && event.target.closest("[data-handle], [data-object-action]")) beginObjectHandle(event);
    });
    objectOverlay.addEventListener("pointermove", continueObjectPointer);
    objectOverlay.addEventListener("pointerup", finishObjectPointer);
    objectOverlay.addEventListener("pointercancel", cancelObjectPointer);
    objectOverlay.addEventListener("lostpointercapture", () => {
      if (objectPointerState && objectPointerState.captureElement !== objectPointerState.svg) cancelObjectPointer();
    });

    document.getElementById("figureInput").addEventListener("change", event => {
      const file = event.target.files[0]; if (!file) return;
      readFigureFile(file);
      event.target.value = "";
    });
    document.getElementById("colorFilter").addEventListener("click", () => {
      showAll = false; sourcePageIndex = 0; document.getElementById("colorFilter").setAttribute("aria-pressed", "true"); document.getElementById("allFilter").setAttribute("aria-pressed", "false"); renderSources();
    });
    document.getElementById("allFilter").addEventListener("click", () => {
      showAll = true; sourcePageIndex = 0; document.getElementById("colorFilter").setAttribute("aria-pressed", "false"); document.getElementById("allFilter").setAttribute("aria-pressed", "true"); renderSources();
    });
    replaceModeControl.addEventListener("change", () => { replaceMode = replaceModeControl.value; });
    colorScopeControl.addEventListener("change", () => { colorScope = colorScopeControl.value; updateSelected(); });
    gradientScopeControl.addEventListener("change", () => { gradientScope = gradientScopeControl.value; });
    textScopeControl.addEventListener("change", () => { textScope = textScopeControl.value; updateTextControls(); });
    textMoveButton.addEventListener("click", () => setTextMoveMode(!textMoveMode));
    fontFamilyControl.addEventListener("change", () => {
      const family = fontFamilyControl.value;
      if (family === "original") commitTextStyle("font-family", "", "\u5df2\u6062\u590d\u539f\u5b57\u4f53", true);
      else commitTextStyle("font-family", family, `\u5b57\u4f53\u5df2\u66f4\u6539\u4e3a ${family}`);
    });
    function applyFontSizeInput() {
      const size = Number.parseFloat(fontSizeControl.value);
      if (!Number.isFinite(size) || size <= 0 || size > 1000) {
        showToast("\u5b57\u53f7\u9700\u5728 0.1\u20131000 \u4e4b\u95f4");
        updateTextControls();
        return;
      }
      commitTextStyle("font-size", `${size}px`, `\u5b57\u53f7\u4e0e\u5b57\u8ddd\u5df2\u540c\u6b65\u66f4\u6539\u4e3a ${size}`);
    }
    fontSizeControl.addEventListener("input", () => {
      clearTimeout(fontSizeApplyTimer);
      fontSizeApplyTimer = setTimeout(applyFontSizeInput, 320);
    });
    fontSizeControl.addEventListener("change", () => {
      clearTimeout(fontSizeApplyTimer);
      applyFontSizeInput();
    });
    fontSizeControl.addEventListener("keydown", event => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      clearTimeout(fontSizeApplyTimer);
      applyFontSizeInput();
    });
    fontBoldButton.addEventListener("click", () => {
      if (!selectedTextElement) return;
      const enabled = !isBoldWeight(getComputedStyle(selectedTextElement).fontWeight);
      commitTextStyle("font-weight", enabled ? "700" : "400", enabled ? "\u5df2\u8bbe\u4e3a\u7c97\u4f53" : "\u5df2\u53d6\u6d88\u7c97\u4f53");
    });
    fontItalicButton.addEventListener("click", () => {
      if (!selectedTextElement) return;
      const style = getComputedStyle(selectedTextElement).fontStyle;
      const enabled = style !== "italic" && style !== "oblique";
      commitTextStyle("font-style", enabled ? "italic" : "normal", enabled ? "\u5df2\u8bbe\u4e3a\u659c\u4f53" : "\u5df2\u53d6\u6d88\u659c\u4f53");
    });
    fontResetButton.addEventListener("click", resetTextStyles);
    strokeModeButton.addEventListener("click", () => setStrokeEditMode(!strokeEditMode));
    strokeScopeControl.addEventListener("change", () => {
      strokeScope = strokeScopeControl.value;
      updateStrokeControls();
    });
    function applyStrokeWidthInput() {
      const width = Number.parseFloat(strokeWidthControl.value);
      commitStrokeWidth(width);
    }
    strokeWidthControl.addEventListener("change", applyStrokeWidthInput);
    strokeWidthControl.addEventListener("keydown", event => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      applyStrokeWidthInput();
      strokeWidthControl.blur();
    });
    strokeWidthDownButton.addEventListener("click", () => {
      const width = effectiveStrokeWidth(selectedStrokeElement);
      if (width !== null) commitStrokeWidth(Math.max(0, Math.round((width - 0.1) * 1000) / 1000));
    });
    strokeWidthUpButton.addEventListener("click", () => {
      const width = effectiveStrokeWidth(selectedStrokeElement);
      if (width !== null) commitStrokeWidth(Math.min(1000, Math.round((width + 0.1) * 1000) / 1000));
    });
    strokeResetButton.addEventListener("click", resetStrokeWidths);
    sourceSearch.addEventListener("input", () => {
      sourceQuery = sourceSearch.value.trim().toUpperCase();
      if (/^[0-9A-F]{1,8}$/.test(sourceQuery)) sourceQuery = "#" + sourceQuery;
      sourcePageIndex = 0; renderSources();
    });
    sourcePrev.addEventListener("click", () => { if (sourcePageIndex > 0) { sourcePageIndex -= 1; renderSources(); } });
    sourceNext.addEventListener("click", () => { sourcePageIndex += 1; renderSources(); });
    document.getElementById("applyCustom").addEventListener("click", () => replaceSelected(document.getElementById("customPicker").value.toUpperCase()));
    document.getElementById("exportFigure").addEventListener("click", exportCurrentFigure);
    document.getElementById("exportBoard").addEventListener("click", exportAiBoard);
    document.getElementById("zoomOut").addEventListener("click", () => setZoom(zoom - .1));
    document.getElementById("zoomIn").addEventListener("click", () => setZoom(zoom + .1));
    document.getElementById("fitBtn").addEventListener("click", fitWindow);
    pdfPrev.addEventListener("click", () => loadPdfPage(pdfPageNumber - 1));
    pdfNext.addEventListener("click", () => loadPdfPage(pdfPageNumber + 1));
    undoBtn.addEventListener("click", undo); redoBtn.addEventListener("click", redo);
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && objectPointerState) { event.preventDefault(); cancelObjectPointer(); return; }
      if (event.key === "Escape" && textDragState) { event.preventDefault(); cancelTextDrag(); return; }
      if (event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')) return;
      if (event.key === "Escape" && strokeEditMode && selectedStrokeElement) { event.preventDefault(); setSelectedStroke(null); return; }
      if (event.key === "Escape" && layoutMode && selectedObjects.length) { event.preventDefault(); setSelectedObjects([]); return; }
      if (layoutMode && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "d") { event.preventDefault(); duplicateSelectedObjects(); return; }
      if (layoutMode && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "a") { event.preventDefault(); setSelectedObjects(compositionObjects()); return; }
      if (layoutMode && (event.key === "Delete" || event.key === "Backspace")) { event.preventDefault(); deleteSelectedObjects(); return; }
      if (layoutMode && ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) {
        event.preventDefault();
        const geometry = svgGeometry(activeSvg());
        const amount = Math.max(geometry.viewBox[2], geometry.viewBox[3]) / 1000 * (event.shiftKey ? 10 : 1);
        nudgeSelectedObjects(event.key === "ArrowLeft" ? -amount : (event.key === "ArrowRight" ? amount : 0), event.key === "ArrowUp" ? -amount : (event.key === "ArrowDown" ? amount : 0));
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") { event.preventDefault(); event.shiftKey ? redo() : undo(); }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "y") { event.preventDefault(); redo(); }
    });
    ["dragenter", "dragover"].forEach(type => shell.addEventListener(type, event => { event.preventDefault(); shell.classList.add("dragging"); }));
    ["dragleave", "drop"].forEach(type => shell.addEventListener(type, event => { event.preventDefault(); shell.classList.remove("dragging"); }));
    shell.addEventListener("drop", event => {
      if (busy) return;
      const file = [...event.dataTransfer.files].find(item => /\.(?:svg|pdf|fcproj)$/i.test(item.name));
      if (!file) { showToast("\u8bf7\u62d6\u5165 SVG\u3001PDF \u6216 .fcproj \u6587\u4ef6"); return; }
      if ((layoutMode || event.ctrlKey || event.metaKey) && !/\.fcproj$/i.test(file.name)) readObjectFile(file);
      else readFigureFile(file);
    });
    window.addEventListener("resize", fitWindow);
    window.addEventListener("beforeunload", () => resetPdfState());

    const initialResult = sanitizeSvg(initialSvgText);
    setActiveSvg(initialResult.svg);
    currentFileName = initialFileName;
    updateFileMeta();
    bindFigureInteractions(activeSvg());
    renderPalettes();
    scanColors(false);
    updateHistoryButtons();
    updateTextControls();
    updateStrokeControls();
    updateLayoutControls();
    requestAnimationFrame(fitWindow);
  </script>
</body>
</html>
'''


def parse_svg_length(value: str | None) -> float | None:
    match = re.fullmatch(r"\s*([-+]?\d*\.?\d+)\s*(px|pt|pc|in|cm|mm|q)?\s*", value or "", re.I)
    if not match:
        return None
    factors = {
        "px": 1.0,
        "pt": 96 / 72,
        "pc": 16.0,
        "in": 96.0,
        "cm": 96 / 2.54,
        "mm": 96 / 25.4,
        "q": 96 / 101.6,
    }
    return float(match.group(1)) * factors[(match.group(2) or "px").lower()]


def local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1].lower()


def safe_resource_reference(value: str) -> bool:
    normalized = html.unescape(value).strip().strip("\"'").strip()
    lowered = normalized.lower()
    return (
        not normalized
        or normalized.startswith("#")
        or lowered.startswith("data:image/")
        or lowered.startswith("data:font/")
        or lowered.startswith("data:application/font")
    )


def sanitize_svg_text(svg: str) -> str:
    if re.search(r"<\?xml-stylesheet\b", svg, re.I):
        raise RuntimeError("Source SVG contains an external stylesheet")
    for _event, namespace in ET.iterparse(io.StringIO(svg), events=("start-ns",)):
        prefix, uri = namespace
        if prefix != "xml":
            try:
                ET.register_namespace(prefix, uri)
            except ValueError:
                pass

    root = ET.fromstring(svg)
    if local_name(root.tag) != "svg":
        raise RuntimeError("Source SVG root is invalid")

    def clean_children(parent: ET.Element) -> None:
        for child in list(parent):
            if local_name(child.tag) in {"script", "foreignobject"}:
                parent.remove(child)
            else:
                clean_children(child)

    clean_children(root)
    for element in root.iter():
        if local_name(element.tag) == "style" and element.text:
            if re.search(r"@import\b", element.text, re.I):
                raise RuntimeError("Source SVG contains an external stylesheet")
            for match in re.finditer(r"url\(\s*(['\"]?)(.*?)\1\s*\)", element.text, re.I):
                if not safe_resource_reference(match.group(2)):
                    raise RuntimeError("Source SVG contains an external resource")
        for attribute, value in list(element.attrib.items()):
            attribute_name = local_name(attribute)
            if attribute_name.startswith("on"):
                del element.attrib[attribute]
                continue
            if attribute_name in {"href", "src"} and not safe_resource_reference(value):
                raise RuntimeError("Source SVG contains an external resource")
            for match in re.finditer(r"url\(\s*(['\"]?)(.*?)\1\s*\)", value, re.I):
                if not safe_resource_reference(match.group(2)):
                    raise RuntimeError("Source SVG contains an external resource")

    if not root.get("viewBox"):
        width = parse_svg_length(root.get("width")) or 1000
        height = parse_svg_length(root.get("height")) or 700
        root.set("viewBox", f"0 0 {width:g} {height:g}")
    return ET.tostring(root, encoding="unicode")


def nest_svg(svg: str, x: float, y: float, width: float, height: float) -> str:
    match = re.match(r"\s*<svg\b([^>]*)>", svg)
    if not match:
        raise RuntimeError("Source SVG root is invalid")
    attributes = re.sub(r'\s+(?:x|y|width|height|preserveAspectRatio)="[^"]*"', "", match.group(1))
    opening = (
        f'<svg{attributes} x="{x}" y="{y}" width="{width}" height="{height}" '
        'preserveAspectRatio="xMidYMin meet" overflow="hidden">'
    )
    return opening + svg[match.end() :]


def build_static_board(svg: str, output: Path, include_figure: bool = True) -> None:
    palettes = json.loads(PALETTES_JSON)
    if include_figure:
        figure = f'<g transform="translate(28,78)">{nest_svg(svg, 0, 0, 733, 669)}</g>'
        source_counts = Counter(match.upper() for match in re.findall(r"#[0-9A-Fa-f]{6}", svg))
    else:
        figure = (
            '<text x="394" y="390" text-anchor="middle" font-family="Arial" '
            'font-size="17" fill="#8A9498">PLACE VECTOR ARTWORK HERE</text>'
        )
        source_counts = Counter()

    source_entries = sorted(source_counts.items(), key=lambda item: (-item[1], item[0]))
    source_columns = 10
    source_rows_per_page = 48
    source_page_capacity = source_columns * source_rows_per_page
    source_page_count = max(1, math.ceil(len(source_entries) / source_page_capacity))
    source_grid_columns = math.ceil(math.sqrt(source_page_count))
    source_grid_rows = math.ceil(source_page_count / source_grid_columns)
    source_visible_rows = min(
        source_rows_per_page,
        math.ceil(min(len(source_entries), source_page_capacity) / source_columns) if source_entries else 2,
    )
    b1_x = 790
    b1_y = 58
    source_panel_width = source_columns * 64 + 20
    source_panel_height = 48 + source_visible_rows * 50 + 14
    source_panel_gap = 18
    source_layout_width = source_grid_columns * source_panel_width + (source_grid_columns - 1) * source_panel_gap
    source_layout_height = source_grid_rows * source_panel_height + (source_grid_rows - 1) * source_panel_gap
    b2_x = b1_x + source_layout_width + 30
    board_width = b2_x + 410
    board_height = max(1305, b1_y + source_layout_height + 20)
    source_pages = []
    for page_index in range(source_page_count):
        page_x = b1_x + (page_index % source_grid_columns) * (source_panel_width + source_panel_gap)
        page_y = b1_y + (page_index // source_grid_columns) * (source_panel_height + source_panel_gap)
        page_entries = source_entries[
            page_index * source_page_capacity : (page_index + 1) * source_page_capacity
        ]
        marks = []
        for index, (color, _count) in enumerate(page_entries):
            column = index % source_columns
            row = index // source_columns
            cx = page_x + 10 + column * 64 + 32
            y = page_y + 42 + row * 50
            marks.append(
                f'<circle cx="{cx}" cy="{y + 14}" r="12" fill="{color}"/>'
                f'<text x="{cx}" y="{y + 36}" text-anchor="middle" font-family="Arial" font-size="6.5" fill="#3F474B">{color}</text>'
            )
        if not marks:
            marks.append(
                f'<text x="{page_x + source_panel_width / 2}" y="{page_y + 92}" text-anchor="middle" font-family="Arial" '
                'font-size="12" fill="#7A858A">SOURCE COLORS ARE ADDED BY WEB EXPORT</text>'
            )
        source_pages.append(
            f'<rect x="{page_x}" y="{page_y}" width="{source_panel_width}" height="{source_panel_height}" fill="#F6F8F8"/>'
            f'<text x="{page_x + 14}" y="{page_y + 28}" font-family="Arial" font-size="16" font-weight="700" fill="#202629">'
            f'B1  SOURCE COLORS FROM A  {page_index + 1}/{source_page_count}</text>{"".join(marks)}'
        )

    target_rows = []
    target_definitions = []
    target_label_x = b2_x + 18
    for row, palette in enumerate(palettes):
        y = 80 + row * 60
        gradient_id = f"figurechange-static-target-gradient-{row}"
        gradient_x = target_label_x + 108
        target_definitions.append(
            f'<linearGradient id="{gradient_id}" gradientUnits="userSpaceOnUse" x1="{gradient_x - 13}" y1="{y + 18}" x2="{gradient_x + 13}" y2="{y + 18}">'
            + "".join(
                f'<stop offset="{index * 25}%" stop-color="{color}"/>'
                for index, color in enumerate(palette["colors"])
            )
            + "</linearGradient>"
        )
        circles = []
        circles.append(
            f'<circle cx="{gradient_x}" cy="{y + 18}" r="13" fill="url(#{gradient_id})"/>'
            f'<text x="{gradient_x}" y="{y + 42}" text-anchor="middle" font-family="Arial" font-size="6.5" fill="#3F474B">GRAD</text>'
        )
        for index, color in enumerate(palette["colors"]):
            cx = target_label_x + 108 + (index + 1) * 45
            circles.append(
                f'<circle cx="{cx}" cy="{y + 18}" r="14" fill="{color}"/>'
                f'<text x="{cx}" y="{y + 42}" text-anchor="middle" font-family="Arial" font-size="7" fill="#3F474B">{color}</text>'
            )
        target_rows.append(
            f'<text x="{target_label_x}" y="{y + 22}" font-family="Arial, Microsoft YaHei" font-size="11" font-weight="700" fill="#22292C">'
            f'{palette["code"]} {html.escape(palette["name"])}</text>{"".join(circles)}'
        )

    board = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="{board_width}" height="{board_height}" viewBox="0 0 {board_width} {board_height}">'
        f'<defs>{"".join(target_definitions)}</defs>'
        f'<rect width="{board_width}" height="{board_height}" fill="#FFFFFF"/>'
        '<text x="28" y="40" font-family="Arial" font-size="20" font-weight="700" fill="#202629">A  FIGURE</text>'
        '<rect x="20" y="58" width="748" height="700" fill="#FFFFFF" stroke="#C7CED1"/>'
        f'{figure}'
        f'{"".join(source_pages)}'
        f'<text x="{b2_x + 14}" y="40" font-family="Arial" font-size="20" font-weight="700" fill="#202629">B2  TARGET PALETTES</text>'
        f'<rect x="{b2_x}" y="58" width="386" height="1225" fill="#FAFBFB"/>'
        f'{"".join(target_rows)}</svg>'
    )
    output.write_text(board, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("svg", type=Path)
    parser.add_argument("html_output", type=Path)
    parser.add_argument("board_output", type=Path)
    parser.add_argument("--blank-board", type=Path, default=None)
    parser.add_argument("--blank-start", action="store_true")
    args = parser.parse_args()

    svg = sanitize_svg_text(args.svg.read_text(encoding="utf-8"))
    template = re.sub(
        r"\\u([0-9a-fA-F]{4})",
        lambda match: chr(int(match.group(1), 16)),
        HTML_TEMPLATE,
    )
    initial_svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="700" viewBox="0 0 1000 700"></svg>' if args.blank_start else svg
    initial_name = "未导入.svg" if args.blank_start else args.svg.name
    svg_json = json.dumps(initial_svg, ensure_ascii=True).replace("<", r"\u003C")
    file_name_json = json.dumps(initial_name, ensure_ascii=True).replace("<", r"\u003C")
    output = (
        template.replace("__INITIAL_SVG_JSON__", svg_json)
        .replace("__INITIAL_FILE_NAME_JSON__", file_name_json)
        .replace("__PALETTES__", PALETTES_JSON)
    )
    args.html_output.parent.mkdir(parents=True, exist_ok=True)
    args.html_output.write_text(output, encoding="utf-8")
    build_static_board(svg, args.board_output)
    if args.blank_board is not None:
        build_static_board(svg, args.blank_board, include_figure=False)
    print(f"html={args.html_output}")
    print(f"board={args.board_output}")
    if args.blank_board is not None:
        print(f"blank_board={args.blank_board}")
    print(f"html_bytes={args.html_output.stat().st_size}")
    print(f"board_bytes={args.board_output.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
