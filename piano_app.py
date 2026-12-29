#!/usr/bin/env python3
"""
SmartRing Virtual Table Piano & 2D Drum Studio (http://127.0.0.1:8767)
Real-time 500 Hz IMU desk tracking over USB Serial -> 100 Hz Server-Sent Events (SSE)
with zero-latency polyphonic WebAudio synthesis, guided songs, auto-chord mode,
overdub loop recorder, standard MIDI export, and built-in metronome.
"""

import argparse
import glob
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8767

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>SmartRing Virtual Table Piano Studio</title>
<style>
  :root {
    --bg: #060911;
    --panel: #0e1422;
    --panel-2: #141c2f;
    --border: #232e48;
    --border-hi: #36476f;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #3b82f6;
    --accent-2: #38bdf8;
    --good: #22c55e;
    --amber: #f59e0b;
    --danger: #ef4444;
  }
  * { box-sizing: border-box; font-family: Inter, system-ui, -apple-system, Segoe UI, sans-serif; user-select: none; }
  body {
    margin: 0;
    background: radial-gradient(circle at 50% -10%, #111b33 0%, var(--bg) 52%);
    color: var(--text);
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 14px 18px 24px;
  }
  .shell { width: 100%; max-width: 1500px; display: grid; gap: 11px; }

  .card {
    background: linear-gradient(180deg, rgba(20, 28, 47, 0.92), rgba(13, 19, 34, 0.96));
    border: 1px solid var(--border);
    border-radius: 15px;
    padding: 13px 16px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  }
  .row { display: flex; flex-wrap: wrap; gap: 9px; align-items: center; justify-content: space-between; }
  .group { display: flex; flex-wrap: wrap; gap: 7px; align-items: center; }

  /* Brand header */
  .brand { display: flex; align-items: center; gap: 11px; }
  .brand-mark {
    width: 36px; height: 36px; border-radius: 10px;
    background: linear-gradient(135deg, #2563eb, #0ea5e9);
    display: grid; place-items: center; font-size: 18px; font-weight: 900; color: #fff;
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.45);
  }
  h1 { margin: 0; font-size: 19px; letter-spacing: -0.02em; font-weight: 800; }
  .sub { color: var(--muted); font-size: 12.5px; margin-top: 2px; }

  /* Pills & Buttons */
  .pill {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 700;
    background: #172036; border: 1px solid var(--border-hi); color: #cbd5e1;
  }
  .pill .dot { width: 7px; height: 7px; border-radius: 50%; background: #64748b; }
  .pill.ok { background: rgba(34,197,94,0.14); border-color: rgba(34,197,94,0.65); color: #86efac; }
  .pill.ok .dot { background: #22c55e; box-shadow: 0 0 8px #22c55e; }
  .pill.rec { background: rgba(239,68,68,0.18); border-color: #ef4444; color: #fca5a5; }

  button, select {
    cursor: pointer; border-radius: 9px; font-size: 12.5px; font-weight: 650;
    padding: 7px 11px; border: 1px solid var(--border-hi);
    background: #182238; color: var(--text);
    transition: transform 0.07s ease, background 0.14s ease, border-color 0.14s ease, box-shadow 0.14s ease;
  }
  button:hover, select:hover { background: #22304f; border-color: #4f6495; }
  button:active { transform: scale(0.96); }
  button.primary { background: linear-gradient(180deg, #3b82f6, #2563eb); border-color: #60a5fa; color: #fff; }
  button.primary:hover { background: linear-gradient(180deg, #60a5fa, #3b82f6); }
  button.good { background: linear-gradient(180deg, #22c55e, #16a34a); border-color: #4ade80; color: #052e16; font-weight: 800; }
  button.toggle-on { background: rgba(56, 189, 248, 0.2); border-color: #38bdf8; color: #e0f2fe; box-shadow: 0 0 0 1px rgba(56,189,248,0.25); }
  button.rec-on { background: #dc2626; border-color: #f87171; color: #fff; animation: pulseRec 1.1s infinite; }
  button.loop-on { background: rgba(34, 197, 94, 0.22); border-color: #22c55e; color: #bbf7d0; }
  button.warn-on { background: rgba(245, 158, 11, 0.22); border-color: #f59e0b; color: #fef3c7; }
  @keyframes pulseRec { 0%,100% { box-shadow: 0 0 0 0 rgba(239,68,68,0.55); } 50% { box-shadow: 0 0 0 6px rgba(239,68,68,0); } }

  .keycap {
    display: inline-block; background: #25314d; border: 1px solid #3c4d75;
    padding: 1px 6px; border-radius: 5px; font-family: ui-monospace, monospace;
    font-size: 11px; color: #e2e8f0;
  }

  /* Compact Toolbar Strip */
  .dock-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 10px;
  }
  .dock-box {
    background: rgba(8, 12, 22, 0.72);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 9px 12px;
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    align-items: center;
    justify-content: space-between;
  }
  .dock-lbl {
    font-size: 10.5px; font-weight: 800; letter-spacing: 0.08em;
    text-transform: uppercase; color: #64748b; margin-right: 4px;
  }

  /* Guided Song Banner */
  .song-banner {
    display: none;
    background: linear-gradient(90deg, rgba(245,158,11,0.14), rgba(59,130,246,0.12));
    border: 1px solid rgba(245,158,11,0.45);
    border-radius: 11px;
    padding: 9px 14px;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 10px;
  }
  .song-banner.active { display: flex; flex-wrap: wrap; }
  .song-seq { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
  .song-chip {
    padding: 4px 9px; border-radius: 7px; font-family: ui-monospace, monospace;
    font-size: 13px; font-weight: 800; background: #172036; color: #94a3b8;
    border: 1px solid #2b3859;
  }
  .song-chip.cur { background: #f59e0b; color: #1c1100; border-color: #fde68a; transform: scale(1.08); box-shadow: 0 0 12px rgba(245,158,11,0.5); }
  .song-chip.next { background: rgba(56,189,248,0.16); color: #7dd3fc; border-color: rgba(56,189,248,0.45); }
  .song-chip.done { background: rgba(34,197,94,0.15); color: #4ade80; border-color: rgba(34,197,94,0.35); opacity: 0.7; }

  /* Piano Stage + Side Y-Level Gauge + Visualizer */
  .bezel {
    background: #050810;
    border: 1.5px solid #293654;
    border-radius: 14px;
    padding: 8px 10px 10px;
  }
  .viz-strip {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 2px 6px 8px;
  }
  #viz { width: 260px; height: 28px; display: block; border-radius: 6px; background: rgba(15,23,42,0.7); border: 1px solid #1e293b; }
  .hud-note {
    font-family: ui-monospace, monospace; font-size: 16px; font-weight: 800;
    display: flex; align-items: center; gap: 14px;
  }
  .hud-aim { color: #38bdf8; }
  .hud-hit { color: #4ade80; }
  .beat-dot {
    width: 11px; height: 11px; border-radius: 50%; background: #1e293b;
    border: 1px solid #475569; transition: background 0.05s, box-shadow 0.05s;
  }
  .beat-dot.flash { background: #f59e0b; box-shadow: 0 0 12px #f59e0b; }

  .stage-grid { display: grid; grid-template-columns: 1fr 78px; gap: 10px; align-items: stretch; }
  .stage-wrap { position: relative; width: 100%; border-radius: 11px; overflow: hidden; background: #04060c; border: 1px solid #1e293b; }
  #stage { width: 100%; height: 375px; display: block; cursor: pointer; }

  .level-panel {
    background: #080c17; border: 1px solid #24304c; border-radius: 11px;
    padding: 8px 6px; display: flex; flex-direction: column; align-items: center; justify-content: space-between;
  }
  .level-title { font-size: 10px; font-weight: 800; color: #94a3b8; letter-spacing: 0.07em; }
  .level-tag { font-size: 9px; font-weight: 700; color: #64748b; }
  .level-track {
    position: relative; width: 22px; flex: 1; margin: 6px 0;
    background: linear-gradient(180deg, #0f172a 0%, #1e293b 48%, #334155 52%, #475569 100%);
    border-radius: 999px; border: 1px solid #334155;
  }
  .level-split { position: absolute; left: -4px; right: -4px; top: 50%; height: 2px; background: rgba(56,189,248,0.6); }
  .level-dot {
    position: absolute; left: 50%; width: 18px; height: 18px; transform: translate(-50%, -50%);
    border-radius: 50%; background: #ef4444; border: 2.5px solid #fff;
    box-shadow: 0 0 10px rgba(239,68,68,0.85); top: 78%;
  }
  .level-val { font-family: ui-monospace, monospace; font-size: 11px; color: #38bdf8; font-weight: 700; }

  /* Tap Meter + Sliders */
  .tap-bar-wrap { display: grid; grid-template-columns: 105px 1fr 165px; gap: 12px; align-items: center; margin-top: 11px; }
  .tap-track { position: relative; height: 22px; background: #070b14; border: 1px solid #263250; border-radius: 999px; overflow: hidden; }
  .tap-fill { height: 100%; width: 0%; background: linear-gradient(90deg, #3b82f6 0%, #22c55e 55%, #f97316 100%); transition: width 0.035s linear; }
  .tap-line { position: absolute; top: 0; bottom: 0; width: 3px; background: #ef4444; left: 55.5%; box-shadow: 0 0 8px #ef4444; }
  .note-trail {
    font-family: ui-monospace, monospace; font-size: 12.5px; color: #94a3b8;
    margin-top: 9px; padding: 7px 12px; background: #070b14;
    border: 1px solid #1e293b; border-radius: 9px;
    display: flex; justify-content: space-between; align-items: center; gap: 10px;
  }
  .note-trail-txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  .slider-grp {
    display: inline-flex; align-items: center; gap: 7px; font-size: 12.5px; color: #cbd5e1;
    background: #080c17; border: 1px solid var(--border); padding: 5px 10px; border-radius: 9px;
  }
  .slider-grp input[type="range"] { accent-color: #38bdf8; cursor: pointer; width: 102px; }
  .slider-grp b { color: #f8fafc; font-variant-numeric: tabular-nums; }
  .cal-readout { font-family: ui-monospace, monospace; font-size: 11.5px; color: #64748b; }

  @media (max-width: 900px) {
    .stage-grid { grid-template-columns: 1fr; }
    .level-panel { display: none; }
    #stage { height: 300px; }
  }
</style>
</head>
<body>
<div class="shell">
  <!-- Studio Header -->
  <div class="card row">
    <div class="brand">
      <div class="brand-mark">♪</div>
      <div>
        <h1>SmartRing Virtual Table Piano</h1>
        <div class="sub">Hover silently across your desk (~2 cm per tile) → <b>Tap the table</b> to play · Press <span class="keycap">SPACE</span> to center · <span class="keycap">Shift+S</span> Sustain</div>
      </div>
    </div>
    <div class="group">
      <span id="conn-pill" class="pill"><span class="dot"></span><span id="conn-txt">Connecting...</span></span>
      <select id="inst-sel" onchange="setInstrument(this.value)" title="Select sound engine">
        <option value="piano">Grand Piano</option>
        <option value="epiano">Rhodes Electric Piano</option>
        <option value="synth">Warm Analog Synth</option>
        <option value="harp">Plucked Harp / Guitar</option>
        <option value="drums">2D Drum Kit (8 Pads)</option>
      </select>
      <select id="size-sel" onchange="setKeyCount(Number(this.value))" title="Number of white keys">
        <option value="12">12 White Keys (C4–G5)</option>
        <option value="18" selected>18 White Keys (C3–F5 · 30 Notes)</option>
        <option value="22">22 White Keys (C3–C6 · 37 Notes)</option>
      </select>
      <select id="chord-sel" onchange="chordMode = this.value" title="Auto-Chord plays full 3-note piano chords from a single finger tap!">
        <option value="single">Single Note</option>
        <option value="chord">Auto-Chord (3-Note)</option>
        <option value="octave">Power Octave</option>
      </select>
      <button id="btn-sustain" onclick="toggleSustain()" title="Hold notes longer like a piano sustain pedal [S]">Sustain: OFF</button>
      <button id="btn-reverb" class="toggle-on" onclick="toggleReverb()" title="Studio hall reverb">Reverb: ON</button>
      <button id="btn-audio" class="good" onclick="unlockAudio()">Enable Sound</button>
    </div>
  </div>

  <!-- Studio Action Dock: Calibration · Guided Songs · Loop Recorder & Metronome -->
  <div class="dock-grid">
    <div class="dock-box">
      <span class="dock-lbl">Desk Setup</span>
      <div class="group">
        <button class="primary" onclick="centerNow()" title="Center keyboard on current finger position and lock white row">Center [SPACE]</button>
        <button onclick="calLeft()" title="Set leftmost key at current finger position">Left [1]</button>
        <button onclick="calRight()" title="Set rightmost key at current finger position">Right [2]</button>
        <button onclick="calWhiteRow()" title="Set resting white-key row">White [3]</button>
        <button onclick="calBlackRow()" title="Set forward black-key row">Black [4]</button>
        <button onclick="sendCmd('C')" title="Keep finger still 0.7s to re-zero gyro bias">Re-Zero</button>
      </div>
    </div>

    <div class="dock-box">
      <span class="dock-lbl">Play-Along</span>
      <div class="group">
        <select id="song-sel" onchange="selectSong(this.value)">
          <option value="">Free Play (No Guide)</option>
          <option value="ode">Ode to Joy (Beginner)</option>
          <option value="twinkle">Twinkle Twinkle</option>
          <option value="happy">Happy Birthday</option>
          <option value="elise">Für Elise (Intro)</option>
          <option value="canon">Canon in D (Melody)</option>
          <option value="scale">C Major Scale Warmup</option>
        </select>
        <button id="btn-preview" onclick="previewSong()" title="Hear the selected song first">▶ Hear</button>
        <button onclick="resetSong()" title="Restart guided song">↺</button>
      </div>
    </div>

    <div class="dock-box">
      <span class="dock-lbl">Loop & Beat</span>
      <div class="group">
        <button id="btn-rec" onclick="toggleRecord()" title="Record what you play on the table [R]">● Rec</button>
        <button id="btn-play" onclick="togglePlayback(false)" title="Play recorded notes once">▶ Play</button>
        <button id="btn-loop" onclick="togglePlayback(true)" title="Loop recording so you can overdub piano over drums!">↻ Loop</button>
        <button onclick="clearRecording()" title="Clear recorded track">Clear</button>
        <button onclick="exportMidi()" title="Download your recording as a standard .mid MIDI file">⬇ MIDI</button>
        <button id="btn-metro" onclick="toggleMetronome()" title="Toggle rhythm metronome">♩ <span id="bpm-lbl">100</span></button>
        <input id="sl-bpm" type="range" min="60" max="160" step="5" value="100" style="width:62px;accent-color:#f59e0b;"
          oninput="setBpm(Number(this.value))" title="Metronome tempo (BPM)" />
      </div>
    </div>
  </div>

  <!-- Main Piano Stage -->
  <div class="card">
    <!-- Active Guided Song Strip -->
    <div id="song-banner" class="song-banner">
      <div>
        <b id="song-title" style="color:#fde68a;">Song Guide</b>
        <span id="song-prog" class="sub" style="margin-left:10px;">Tap the glowing gold tile!</span>
      </div>
      <div id="song-seq" class="song-seq"></div>
    </div>

    <div class="bezel">
      <div class="viz-strip">
        <div class="group">
          <div id="beat-dot" class="beat-dot" title="Metronome beat pulse"></div>
          <canvas id="viz" width="260" height="28"></canvas>
          <span id="rec-status" class="sub">Ready · 0 recorded events</span>
        </div>
        <div class="hud-note">
          <span id="hover-note" class="hud-aim">Aim: --</span>
          <span id="last-played" class="hud-hit">♪ Ready</span>
        </div>
      </div>

      <div class="stage-grid">
        <div class="stage-wrap">
          <canvas id="stage" width="1360" height="375"></canvas>
        </div>
        <div class="level-panel" title="Live finger elevation (Top = Black Sharp Keys, Bottom = White Keys)">
          <div class="level-title">Y LEVEL</div>
          <div class="level-tag">SHARP</div>
          <div class="level-track">
            <div class="level-split"></div>
            <div id="level-dot" class="level-dot"></div>
          </div>
          <div class="level-tag">WHITE</div>
          <div id="level-val" class="level-val">0.0°</div>
        </div>
      </div>
    </div>

    <!-- Tap Shock Meter -->
    <div class="tap-bar-wrap">
      <span class="sub" style="font-weight:800;letter-spacing:0.05em;">TAP IMPACT</span>
      <div class="tap-track">
        <div id="tap-fill" class="tap-fill"></div>
        <div id="tap-line" class="tap-line"></div>
      </div>
      <span id="vel-readout" class="sub" style="text-align:right;font-family:monospace;">Trigger @ 0.55g</span>
    </div>

    <!-- Tuning Sliders & Telemetry -->
    <div class="row" style="margin-top:11px;">
      <div class="group">
        <label class="slider-grp" title="Physical distance between neighboring piano keys on your desk">
          <span>Key Spacing:</span>
          <input id="sl-space" type="range" min="3.5" max="14.0" step="0.5" value="7.5"
            oninput="setKeySpacing(Number(this.value))" />
          <b id="val-space">7.5° (~2.4 cm)</b>
        </label>
        <label class="slider-grp" title="Higher = requires firmer tap; lower = responds to softer taps">
          <span>Tap Threshold:</span>
          <input id="sl-tap" type="range" min="0.25" max="1.25" step="0.05" value="0.55"
            oninput="updateTapThr(this.value)" />
          <b id="val-tap">0.55g</b>
        </label>
        <label class="slider-grp" title="Master volume">
          <span>Vol:</span>
          <input id="sl-vol" type="range" min="0.1" max="1.2" step="0.05" value="0.85" style="width:70px;"
            oninput="setMasterVol(Number(this.value))" />
        </label>
        <label class="slider-grp" title="Shift entire keyboard up or down an octave">
          <span>Octave:</span>
          <select id="oct-sel" onchange="octaveShift = Number(this.value)" style="padding:3px 6px;font-size:12px;">
            <option value="-1">-1</option>
            <option value="0" selected>0</option>
            <option value="1">+1</option>
          </select>
        </label>
        <label class="slider-grp" title="Enable upper-row black sharp keys via Y tilt">
          <input id="chk-2d" type="checkbox" checked onchange="use2D = this.checked" />
          <span>2D Black Keys</span>
        </label>
        <label class="slider-grp" title="Reverse left/right X tracking direction">
          <input id="chk-fx" type="checkbox" onchange="flipX = this.checked" />
          <span>Flip X</span>
        </label>
      </div>
      <div id="cal-readout" class="cal-readout">Span: -67.5°..+67.5° | Live: (0.0°, 0.0°)</div>
    </div>

    <div class="note-trail">
      <div id="note-trail-txt" class="note-trail-txt">Played notes: (tap the table or click any key — computer keys A–L also work!)</div>
      <button onclick="clearTrail()" style="padding:3px 8px;font-size:11px;">Clear</button>
    </div>
  </div>
</div>

<script>
// ===========================================================================
// 1. Studio WebAudio Engine (Reverb + Analyser + 5 Voices + Auto-Chord + Metronome)
// ===========================================================================
let audioCtx = null;
let masterGain = null;
let dryGain = null;
let wetGain = null;
let analyser = null;
let vizData = null;

let instrument = 'piano';
let chordMode = 'single';
let octaveShift = 0;
let sustainOn = false;
let reverbOn = true;
let masterVol = 0.85;

function buildImpulseResponse(ctx, seconds = 1.65, decay = 2.6) {
  const len = Math.floor(ctx.sampleRate * seconds);
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const data = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) {
      data[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
    }
  }
  return buf;
}

function initAudioGraph() {
  if (audioCtx) return;
  audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  masterGain = audioCtx.createGain();
  masterGain.gain.value = masterVol;

  dryGain = audioCtx.createGain();
  dryGain.gain.value = 0.88;

  wetGain = audioCtx.createGain();
  wetGain.gain.value = reverbOn ? 0.30 : 0.0;

  const conv = audioCtx.createConvolver();
  conv.buffer = buildImpulseResponse(audioCtx);

  const comp = audioCtx.createDynamicsCompressor();
  comp.threshold.value = -10;
  comp.ratio.value = 4;

  analyser = audioCtx.createAnalyser();
  analyser.fftSize = 128;
  vizData = new Uint8Array(analyser.frequencyBinCount);

  dryGain.connect(comp);
  conv.connect(wetGain);
  wetGain.connect(comp);
  comp.connect(masterGain);
  masterGain.connect(analyser);
  analyser.connect(audioCtx.destination);
  masterGain._conv = conv;
}

function unlockAudio(silent = false) {
  initAudioGraph();
  if (audioCtx.state === 'suspended') audioCtx.resume();
  const btn = document.getElementById('btn-audio');
  btn.textContent = 'Sound ON ✓';
  btn.className = 'pill ok';
  if (!silent) playSingleVoice(523.25, 0.30, 'piano');
}

function setMasterVol(v) {
  masterVol = v;
  if (masterGain) masterGain.gain.setTargetAtTime(v, audioCtx.currentTime, 0.02);
}

function toggleSustain() {
  sustainOn = !sustainOn;
  const b = document.getElementById('btn-sustain');
  b.textContent = sustainOn ? 'Sustain: ON' : 'Sustain: OFF';
  b.className = sustainOn ? 'toggle-on' : '';
}

function toggleReverb() {
  reverbOn = !reverbOn;
  const b = document.getElementById('btn-reverb');
  b.textContent = reverbOn ? 'Reverb: ON' : 'Reverb: OFF';
  b.className = reverbOn ? 'toggle-on' : '';
  if (wetGain && audioCtx) wetGain.gain.setTargetAtTime(reverbOn ? 0.30 : 0.0, audioCtx.currentTime, 0.03);
}

function setInstrument(v) {
  instrument = v;
  if (!audioCtx) unlockAudio(true);
}

function connectVoice(node) {
  node.connect(dryGain);
  node.connect(masterGain._conv);
}

function playSingleVoice(freq, velocity = 0.8, voice = instrument) {
  if (!audioCtx) unlockAudio(true);
  if (audioCtx.state === 'suspended') audioCtx.resume();
  const now = audioCtx.currentTime;
  const f = freq * Math.pow(2, octaveShift);
  const susMult = sustainOn ? 1.85 : 1.0;

  const bus = audioCtx.createGain();
  connectVoice(bus);

  if (voice === 'piano') {
    const partials = [
      { mult: 1.0, amp: 0.58, type: 'triangle', dec: 1.70 * susMult },
      { mult: 2.0, amp: 0.25, type: 'sine',     dec: 0.95 * susMult },
      { mult: 3.0, amp: 0.12, type: 'sine',     dec: 0.52 * susMult },
      { mult: 4.0, amp: 0.05, type: 'sine',     dec: 0.26 * susMult },
    ];
    partials.forEach(p => {
      const osc = audioCtx.createOscillator();
      const g = audioCtx.createGain();
      osc.type = p.type;
      osc.frequency.setValueAtTime(f * p.mult, now);
      const peak = p.amp * velocity * 0.48;
      g.gain.setValueAtTime(0.0001, now);
      g.gain.linearRampToValueAtTime(peak, now + 0.007);
      g.gain.exponentialRampToValueAtTime(0.0001, now + p.dec);
      osc.connect(g); g.connect(bus);
      osc.start(now); osc.stop(now + p.dec + 0.05);
    });
  } else if (voice === 'epiano') {
    const dec = 1.9 * susMult;
    const osc1 = audioCtx.createOscillator(), osc2 = audioCtx.createOscillator();
    const g1 = audioCtx.createGain(), g2 = audioCtx.createGain();
    osc1.type = 'sine'; osc1.frequency.setValueAtTime(f, now);
    osc2.type = 'sine'; osc2.frequency.setValueAtTime(f * 3.0, now);
    g1.gain.setValueAtTime(0.001, now);
    g1.gain.linearRampToValueAtTime(velocity * 0.42, now + 0.009);
    g1.gain.exponentialRampToValueAtTime(0.0001, now + dec);
    g2.gain.setValueAtTime(0.001, now);
    g2.gain.linearRampToValueAtTime(velocity * 0.15, now + 0.004);
    g2.gain.exponentialRampToValueAtTime(0.0001, now + 0.24);
    osc1.connect(g1); g1.connect(bus);
    osc2.connect(g2); g2.connect(bus);
    osc1.start(now); osc1.stop(now + dec + 0.05);
    osc2.start(now); osc2.stop(now + 0.30);
  } else if (voice === 'harp') {
    // Crisp Karplus-inspired plucked tone with fast bright filter decay
    const dec = 1.35 * susMult;
    const flt = audioCtx.createBiquadFilter();
    flt.type = 'lowpass';
    flt.frequency.setValueAtTime(Math.min(9000, f * 9), now);
    flt.frequency.exponentialRampToValueAtTime(f * 1.5, now + 0.28);
    flt.connect(bus);
    const osc = audioCtx.createOscillator();
    const g = audioCtx.createGain();
    osc.type = 'triangle';
    osc.frequency.setValueAtTime(f, now);
    const osc2 = audioCtx.createOscillator();
    osc2.type = 'sawtooth';
    osc2.frequency.setValueAtTime(f, now);
    const g2 = audioCtx.createGain();
    g2.gain.setValueAtTime(velocity * 0.18, now);
    g2.gain.exponentialRampToValueAtTime(0.0001, now + 0.16);
    g.gain.setValueAtTime(0.001, now);
    g.gain.linearRampToValueAtTime(velocity * 0.48, now + 0.004);
    g.gain.exponentialRampToValueAtTime(0.0001, now + dec);
    osc.connect(g); g.connect(flt);
    osc2.connect(g2); g2.connect(flt);
    osc.start(now); osc.stop(now + dec + 0.05);
    osc2.start(now); osc2.stop(now + 0.20);
  } else {
    // Warm detuned analog synth
    const dec = 1.05 * susMult;
    const flt = audioCtx.createBiquadFilter();
    flt.type = 'lowpass';
    flt.frequency.setValueAtTime(f * 5.2, now);
    flt.frequency.exponentialRampToValueAtTime(f * 1.35, now + 0.55);
    flt.connect(bus);
    [-5, 5].forEach(det => {
      const osc = audioCtx.createOscillator();
      const g = audioCtx.createGain();
      osc.type = 'sawtooth'; osc.frequency.setValueAtTime(f, now); osc.detune.value = det;
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(velocity * 0.16, now + 0.014);
      g.gain.exponentialRampToValueAtTime(0.0001, now + dec);
      osc.connect(g); g.connect(flt);
      osc.start(now); osc.stop(now + dec + 0.05);
    });
  }
}

// Diatonic C-Major chord intervals so any white key produces a lush musical chord!
const DIATONIC_INTERVALS = {
  0: [0, 4, 7], // C Major
  2: [0, 3, 7], // D Minor
  4: [0, 3, 7], // E Minor
  5: [0, 4, 7], // F Major
  7: [0, 4, 7], // G Major
  9: [0, 3, 7], // A Minor
  11: [0, 3, 6], // B Dim
};

function playNoteWithMode(midi, velocity, voice = instrument, mode = chordMode) {
  const semi = ((midi % 12) + 12) % 12;
  let offsets = [0];
  if (mode === 'chord') {
    offsets = DIATONIC_INTERVALS[semi] || [0, 4, 7];
  } else if (mode === 'octave') {
    offsets = [0, 12];
  }
  const scaleVel = offsets.length > 1 ? 0.72 : 1.0;
  offsets.forEach((off, idx) => {
    const f = midiToFreq(midi + off);
    const delayMs = idx * 14; // Subtle natural piano chord strum
    if (delayMs === 0) playSingleVoice(f, velocity * scaleVel, voice);
    else setTimeout(() => playSingleVoice(f, velocity * scaleVel * 0.88, voice), delayMs);
  });
}

function playDrum(id, vel = 0.85) {
  if (!audioCtx) unlockAudio(true);
  if (audioCtx.state === 'suspended') audioCtx.resume();
  const now = audioCtx.currentTime;
  const g = audioCtx.createGain();
  connectVoice(g);

  if (id === 'KICK') {
    const o = audioCtx.createOscillator();
    o.frequency.setValueAtTime(155, now); o.frequency.exponentialRampToValueAtTime(40, now + 0.14);
    g.gain.setValueAtTime(vel * 0.95, now); g.gain.exponentialRampToValueAtTime(0.001, now + 0.34);
    o.connect(g); o.start(now); o.stop(now + 0.36);
  } else if (id === 'SNARE' || id === 'CLAP' || id === 'HIHAT' || id === 'CRASH') {
    const dur = id === 'CRASH' ? 0.72 : (id === 'HIHAT' ? 0.085 : 0.22);
    const buf = audioCtx.createBuffer(1, Math.floor(audioCtx.sampleRate * dur), audioCtx.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    const src = audioCtx.createBufferSource(); src.buffer = buf;
    const flt = audioCtx.createBiquadFilter();
    flt.type = (id === 'HIHAT' || id === 'CRASH') ? 'highpass' : 'bandpass';
    flt.frequency.value = id === 'HIHAT' ? 7800 : (id === 'CRASH' ? 4400 : 1850);
    g.gain.setValueAtTime(vel * 0.65, now); g.gain.exponentialRampToValueAtTime(0.001, now + dur);
    src.connect(flt); flt.connect(g); src.start(now);
    if (id === 'SNARE') {
      const o = audioCtx.createOscillator(); const go = audioCtx.createGain();
      o.frequency.setValueAtTime(195, now); o.frequency.exponentialRampToValueAtTime(98, now + 0.1);
      go.gain.setValueAtTime(vel * 0.52, now); go.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
      o.connect(go); go.connect(dryGain); o.start(now); o.stop(now + 0.15);
    }
  } else {
    const freqs = { TOM1: 215, TOM2: 145, RIDE: 540 };
    const o = audioCtx.createOscillator(); o.type = id === 'RIDE' ? 'square' : 'triangle';
    const f0 = freqs[id] || 200;
    o.frequency.setValueAtTime(f0, now); o.frequency.exponentialRampToValueAtTime(f0 * 0.64, now + 0.18);
    g.gain.setValueAtTime(vel * 0.55, now); g.gain.exponentialRampToValueAtTime(0.001, now + 0.25);
    o.connect(g); o.start(now); o.stop(now + 0.28);
  }
}

function playMetronomeClick(accent) {
  if (!audioCtx) unlockAudio(true);
  if (audioCtx.state === 'suspended') audioCtx.resume();
  const now = audioCtx.currentTime;
  const o = audioCtx.createOscillator();
  const g = audioCtx.createGain();
  o.type = 'triangle';
  o.frequency.setValueAtTime(accent ? 1320 : 880, now);
  g.gain.setValueAtTime(accent ? 0.22 : 0.12, now);
  g.gain.exponentialRampToValueAtTime(0.0001, now + 0.045);
  o.connect(g); g.connect(dryGain);
  o.start(now); o.stop(now + 0.05);
}

// ===========================================================================
// 2. Dynamic Long Piano Generator + Guided Play-Along Songs
// ===========================================================================
const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const WHITE_OFFSETS = [0, 2, 4, 5, 7, 9, 11];
const HAS_SHARP_AFTER = { 0: true, 2: true, 4: false, 5: true, 7: true, 9: true, 11: false };

function midiToFreq(midi) { return 440.0 * Math.pow(2, (midi - 69) / 12.0); }

let WHITE_KEYS = [];
let BLACK_KEYS = [];
let numWhiteKeys = 18;

function buildKeyboard(count) {
  numWhiteKeys = count;
  const startOctave = (count === 12) ? 4 : 3;
  WHITE_KEYS = [];
  BLACK_KEYS = [];
  let oct = startOctave, wIdx = 0;
  for (let i = 0; i < count; i++) {
    const semi = WHITE_OFFSETS[wIdx];
    const midi = (oct + 1) * 12 + semi;
    const base = NOTE_NAMES[semi];
    WHITE_KEYS.push({ name: base + oct, shortName: base, octave: oct, midi, freq: midiToFreq(midi), idx: i });
    if (HAS_SHARP_AFTER[semi] && i < count - 1) {
      const sharpMidi = midi + 1;
      BLACK_KEYS.push({
        name: NOTE_NAMES[semi + 1] + oct,
        shortName: NOTE_NAMES[semi + 1],
        octave: oct, midi: sharpMidi, freq: midiToFreq(sharpMidi),
        cx: (i + 1) / count,
      });
    }
    wIdx++;
    if (wIdx >= 7) { wIdx = 0; oct++; }
  }
}

const DRUM_PADS = [
  { name: 'CRASH', row: 0, col: 0, color: '#eab308', midi: 49 },
  { name: 'TOM1',  row: 0, col: 1, color: '#3b82f6', midi: 48 },
  { name: 'TOM2',  row: 0, col: 2, color: '#6366f1', midi: 45 },
  { name: 'RIDE',  row: 0, col: 3, color: '#14b8a6', midi: 51 },
  { name: 'KICK',  row: 1, col: 0, color: '#ef4444', midi: 36 },
  { name: 'SNARE', row: 1, col: 1, color: '#f97316', midi: 38 },
  { name: 'HIHAT', row: 1, col: 2, color: '#22c55e', midi: 42 },
  { name: 'CLAP',  row: 1, col: 3, color: '#ec4899', midi: 39 },
];

const SONGS = {
  ode: {
    title: 'Ode to Joy',
    bpm: 112,
    notes: ['E4','E4','F4','G4','G4','F4','E4','D4','C4','C4','D4','E4','E4','D4','D4','E4','E4','F4','G4','G4','F4','E4','D4','C4','C4','D4','E4','D4','C4','C4'],
  },
  twinkle: {
    title: 'Twinkle Twinkle Little Star',
    bpm: 105,
    notes: ['C4','C4','G4','G4','A4','A4','G4','F4','F4','E4','E4','D4','D4','C4','G4','G4','F4','F4','E4','E4','D4'],
  },
  happy: {
    title: 'Happy Birthday',
    bpm: 110,
    notes: ['G4','G4','A4','G4','C5','B4','G4','G4','A4','G4','D5','C5','G4','G4','G5','E5','C5','B4','A4','F5','F5','E5','C5','D5','C5'],
  },
  elise: {
    title: 'Für Elise (Intro)',
    bpm: 120,
    notes: ['E5','D#5','E5','D#5','E5','B4','D5','C5','A4','C4','E4','A4','B4','E4','G#4','B4','C5'],
  },
  canon: {
    title: 'Canon in D (C-Major Arrangement)',
    bpm: 96,
    notes: ['E5','D5','C5','B4','A4','G4','A4','B4','C5','B4','A4','G4','F4','E4','F4','G4'],
  },
  scale: {
    title: 'C Major Scale Warmup',
    bpm: 108,
    notes: ['C4','D4','E4','F4','G4','A4','B4','C5','B4','A4','G4','F4','E4','D4','C4'],
  },
};

let activeSongId = '';
let songStep = 0;
let previewTimers = [];

function selectSong(id) {
  stopPreview();
  activeSongId = id;
  songStep = 0;
  if (id === 'elise' && !document.getElementById('chk-2d').checked) {
    document.getElementById('chk-2d').checked = true;
    use2D = true;
  }
  renderSongBanner();
}

function resetSong() {
  stopPreview();
  songStep = 0;
  renderSongBanner();
}

function stopPreview() {
  previewTimers.forEach(t => clearTimeout(t));
  previewTimers = [];
}

function findNoteByName(name) {
  return WHITE_KEYS.find(k => k.name === name) || BLACK_KEYS.find(k => k.name === name);
}

function previewSong() {
  if (!activeSongId || !SONGS[activeSongId]) return;
  stopPreview();
  unlockAudio(true);
  const s = SONGS[activeSongId];
  const stepMs = Math.round(60000 / s.bpm);
  s.notes.forEach((n, i) => {
    const tid = setTimeout(() => {
      const k = findNoteByName(n);
      if (k) {
        activeFlashes[k.name] = performance.now() + 260;
        playSingleVoice(k.freq, 0.72, instrument === 'drums' ? 'piano' : instrument);
      }
    }, i * stepMs);
    previewTimers.push(tid);
  });
}

function renderSongBanner() {
  const banner = document.getElementById('song-banner');
  if (!activeSongId || !SONGS[activeSongId]) {
    banner.classList.remove('active');
    return;
  }
  banner.classList.add('active');
  const s = SONGS[activeSongId];
  document.getElementById('song-title').textContent = `♪ ${s.title}`;
  if (songStep >= s.notes.length) {
    document.getElementById('song-prog').textContent = `Complete! (${s.notes.length}/${s.notes.length}) — Tap any key or click ↺ to replay`;
  } else {
    document.getElementById('song-prog').textContent = `Step ${songStep + 1} / ${s.notes.length} · Aim at the glowing gold key (${s.notes[songStep]}) and tap!`;
  }
  const winStart = Math.max(0, songStep - 2);
  const winEnd = Math.min(s.notes.length, winStart + 10);
  const seqEl = document.getElementById('song-seq');
  seqEl.innerHTML = '';
  for (let i = winStart; i < winEnd; i++) {
    const sp = document.createElement('span');
    sp.className = 'song-chip ' + (i < songStep ? 'done' : (i === songStep ? 'cur' : (i === songStep + 1 ? 'next' : '')));
    sp.textContent = s.notes[i];
    seqEl.appendChild(sp);
  }
}

// ===========================================================================
// 3. Multi-Layer Loop Recorder, Metronome & Standard MIDI (.mid) Export
// ===========================================================================
let isRecording = false;
let recStartMs = 0;
let recordedEvents = []; // { tMs, type, name, midi, vel, voice, mode }
let isPlaying = false;
let isLooping = false;
let playbackTimers = [];

let metroOn = false;
let metroBpm = 100;
let metroTimer = null;
let metroBeat = 0;

function updateRecStatus() {
  const el = document.getElementById('rec-status');
  const dur = recordedEvents.length ? ((recordedEvents[recordedEvents.length - 1].tMs / 1000).toFixed(1) + 's') : '0.0s';
  if (isRecording) el.textContent = `● Recording... (${recordedEvents.length} notes)`;
  else if (isLooping) el.textContent = `↻ Looping ${recordedEvents.length} notes (${dur}) — play live to overdub!`;
  else if (isPlaying) el.textContent = `▶ Playing ${recordedEvents.length} notes (${dur})`;
  else el.textContent = `Ready · ${recordedEvents.length} recorded events`;
}

function toggleRecord() {
  if (!isRecording) {
    stopPlayback();
    isRecording = true;
    recordedEvents = [];
    recStartMs = performance.now();
    document.getElementById('btn-rec').className = 'rec-on';
    document.getElementById('btn-rec').textContent = '■ Stop';
  } else {
    isRecording = false;
    document.getElementById('btn-rec').className = '';
    document.getElementById('btn-rec').textContent = '● Rec';
  }
  updateRecStatus();
}

function stopPlayback() {
  playbackTimers.forEach(t => clearTimeout(t));
  playbackTimers = [];
  isPlaying = false;
  isLooping = false;
  document.getElementById('btn-play').className = '';
  document.getElementById('btn-loop').className = '';
  updateRecStatus();
}

function scheduleRecordingPass(loop) {
  if (!recordedEvents.length) return;
  const maxT = recordedEvents[recordedEvents.length - 1].tMs;
  const loopLen = Math.max(800, maxT + 420);
  recordedEvents.forEach(ev => {
    const tid = setTimeout(() => {
      activeFlashes[ev.name] = performance.now() + 220;
      if (ev.type === 'drum') playDrum(ev.name, ev.vel);
      else playNoteWithMode(ev.midi, ev.vel, ev.voice, ev.mode);
    }, ev.tMs);
    playbackTimers.push(tid);
  });
  const endTid = setTimeout(() => {
    if (loop && isLooping) scheduleRecordingPass(true);
    else stopPlayback();
  }, loopLen);
  playbackTimers.push(endTid);
}

function togglePlayback(loop) {
  if (!recordedEvents.length) return;
  if (isRecording) toggleRecord();
  if ((loop && isLooping) || (!loop && isPlaying && !isLooping)) {
    stopPlayback();
    return;
  }
  stopPlayback();
  unlockAudio(true);
  isPlaying = true;
  isLooping = loop;
  document.getElementById(loop ? 'btn-loop' : 'btn-play').className = 'loop-on';
  updateRecStatus();
  scheduleRecordingPass(loop);
}

function clearRecording() {
  stopPlayback();
  if (isRecording) toggleRecord();
  recordedEvents = [];
  updateRecStatus();
}

function setBpm(v) {
  metroBpm = v;
  document.getElementById('bpm-lbl').textContent = String(v);
  if (metroOn) { toggleMetronome(); toggleMetronome(); }
}

function toggleMetronome() {
  metroOn = !metroOn;
  const btn = document.getElementById('btn-metro');
  btn.className = metroOn ? 'warn-on' : '';
  if (metroTimer) { clearInterval(metroTimer); metroTimer = null; }
  if (metroOn) {
    unlockAudio(true);
    metroBeat = 0;
    const tick = () => {
      playMetronomeClick(metroBeat % 4 === 0);
      const dot = document.getElementById('beat-dot');
      dot.classList.add('flash');
      setTimeout(() => dot.classList.remove('flash'), 90);
      metroBeat++;
    };
    tick();
    metroTimer = setInterval(tick, Math.round(60000 / metroBpm));
  }
}

// Pure-JS Standard MIDI File (SMF Type 0) Exporter
function encodeVLQ(v) {
  let bytes = [v & 0x7F];
  while ((v >>= 7) > 0) bytes.unshift((v & 0x7F) | 0x80);
  return bytes;
}

function exportMidi() {
  if (!recordedEvents.length) {
    alert('Record a melody first (click ● Rec, play a few notes, then click ■ Stop).');
    return;
  }
  const tpq = 480;
  const usPerBeat = 500000; // 120 BPM reference grid
  const msToTicks = ms => Math.max(0, Math.round((ms / 500.0) * tpq));

  const rawMsgs = [];
  recordedEvents.forEach(ev => {
    const ch = ev.type === 'drum' ? 9 : 0; // GM channel 10 for drums
    const note = Math.max(21, Math.min(108, ev.midi || 60));
    const vel = Math.max(20, Math.min(127, Math.round(ev.vel * 127)));
    const t0 = msToTicks(ev.tMs);
    const t1 = t0 + Math.round(tpq * 0.7);
    rawMsgs.push({ tick: t0, data: [0x90 | ch, note, vel] });
    rawMsgs.push({ tick: t1, data: [0x80 | ch, note, 0] });
  });
  rawMsgs.sort((a, b) => a.tick - b.tick);

  const track = [];
  // Set tempo meta event
  track.push(0x00, 0xFF, 0x51, 0x03, (usPerBeat >> 16) & 0xFF, (usPerBeat >> 8) & 0xFF, usPerBeat & 0xFF);
  let prevTick = 0;
  rawMsgs.forEach(m => {
    const dt = Math.max(0, m.tick - prevTick);
    prevTick = m.tick;
    track.push(...encodeVLQ(dt), ...m.data);
  });
  track.push(0x00, 0xFF, 0x2F, 0x00); // End of track

  const tLen = track.length;
  const header = [
    0x4D,0x54,0x68,0x64, 0,0,0,6, 0,0, 0,1, (tpq >> 8) & 0xFF, tpq & 0xFF,
    0x4D,0x54,0x72,0x6B, (tLen >> 24) & 0xFF, (tLen >> 16) & 0xFF, (tLen >> 8) & 0xFF, tLen & 0xFF,
  ];
  const blob = new Blob([new Uint8Array([...header, ...track])], { type: 'audio/midi' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `smartring_piano_${Date.now()}.mid`;
  a.click();
}

// ===========================================================================
// 4. Desk 2D Calibration & Mapping
// ===========================================================================
let degPerKey  = 7.5;
let yawCenter  = 0.0;
let yawLeft    = -(18 * 7.5) / 2;
let yawRight   =  (18 * 7.5) / 2;
let pitchWhite = null;
let pitchBlack = null;
let use2D      = true;
let flipX      = false;

let curYaw = 0, curPitch = -8.0, curTapMeter = 0;
let smoothX = 0.5, smoothY = 0.78;
let lastHoverKey = null;
let activeFlashes = {};
let particles = [];
let playedHistory = [];

try {
  const saved = JSON.parse(localStorage.getItem('smartring_piano_studio_v1') || 'null');
  if (saved) {
    if (typeof saved.numWhiteKeys === 'number') {
      numWhiteKeys = saved.numWhiteKeys;
      document.getElementById('size-sel').value = String(numWhiteKeys);
    }
    if (typeof saved.degPerKey === 'number') {
      degPerKey = saved.degPerKey;
      document.getElementById('sl-space').value = String(degPerKey);
    }
  }
} catch (_) {}

buildKeyboard(numWhiteKeys);

function recomputeSpanFromSpacing() {
  const half = (numWhiteKeys * degPerKey) / 2.0;
  yawLeft = yawCenter - half;
  yawRight = yawCenter + half;
  const approxCm = (degPerKey * 0.32).toFixed(1);
  document.getElementById('val-space').textContent = `${degPerKey.toFixed(1)}° (~${approxCm} cm)`;
  updateCalLabel();
}
recomputeSpanFromSpacing();

function savePrefs() {
  try {
    localStorage.setItem('smartring_piano_studio_v1', JSON.stringify({ numWhiteKeys, degPerKey }));
  } catch (_) {}
}
function setKeySpacing(deg) { degPerKey = deg; recomputeSpanFromSpacing(); savePrefs(); }
function setKeyCount(n) { buildKeyboard(n); recomputeSpanFromSpacing(); savePrefs(); }

function mapTo2D(yaw, pitch) {
  let spanX = yawRight - yawLeft;
  if (Math.abs(spanX) < 12) spanX = numWhiteKeys * degPerKey;
  let nx = (yaw - yawLeft) / spanX;
  if (flipX) nx = 1.0 - nx;
  nx = Math.max(0.0, Math.min(0.9999, nx));

  const pw = (pitchWhite !== null) ? pitchWhite : pitch;
  const pb = (pitchBlack !== null) ? pitchBlack : (pw + 11.0);

  let ny = 0.78;
  if (use2D) {
    let spanY = pb - pw;
    if (Math.abs(spanY) < 4) spanY = 11.0;
    const t = Math.max(-0.25, Math.min(1.25, (pitch - pw) / spanY));
    ny = Math.max(0.08, Math.min(0.92, 0.80 - t * 0.58));
  }
  return { x: nx, y: ny };
}

function hitTest(nx, ny, applyHysteresis = false) {
  if (instrument === 'drums') {
    const col = Math.min(3, Math.floor(nx * 4));
    const row = ny < 0.5 ? 0 : 1;
    return DRUM_PADS.find(p => p.row === row && p.col === col);
  }
  if (use2D && ny < 0.50) {
    const halfW = (0.31 / numWhiteKeys);
    for (const bk of BLACK_KEYS) {
      if (Math.abs(nx - bk.cx) <= halfW) return { ...bk, isBlack: true };
    }
  }
  const fIdx = nx * WHITE_KEYS.length;
  let idx = Math.min(WHITE_KEYS.length - 1, Math.floor(fIdx));
  if (applyHysteresis && lastHoverKey && !lastHoverKey.isBlack && typeof lastHoverKey.idx === 'number') {
    const prev = lastHoverKey.idx;
    if (Math.abs(idx - prev) === 1) {
      const distIntoNew = (idx > prev) ? (fIdx - idx) : ((idx + 1) - fIdx);
      if (distIntoNew < 0.10) idx = prev;
    }
  }
  return { ...WHITE_KEYS[idx], isBlack: false };
}

function triggerItem(item, nx, ny, velocity = 0.8) {
  if (!item) return;
  activeFlashes[item.name] = performance.now() + 260;
  particles.push({ x: nx, y: ny, label: item.name, r: 9, alpha: 1.0, vel: velocity });
  document.getElementById('last-played').textContent = `♪ ${item.name} (${Math.round(velocity * 100)}%)`;

  playedHistory.push(item.name);
  if (playedHistory.length > 28) playedHistory.shift();
  document.getElementById('note-trail-txt').textContent = 'Played notes: ' + playedHistory.join('  ·  ');

  if (instrument === 'drums') {
    playDrum(item.name, velocity);
    if (isRecording) {
      recordedEvents.push({ tMs: performance.now() - recStartMs, type: 'drum', name: item.name, midi: item.midi, vel: velocity, voice: 'drums', mode: 'single' });
      updateRecStatus();
    }
  } else {
    playNoteWithMode(item.midi, velocity, instrument, chordMode);
    if (isRecording) {
      recordedEvents.push({ tMs: performance.now() - recStartMs, type: 'note', name: item.name, midi: item.midi, vel: velocity, voice: instrument, mode: chordMode });
      updateRecStatus();
    }
    // Advance guided song when target note is hit!
    if (activeSongId && SONGS[activeSongId]) {
      const s = SONGS[activeSongId];
      if (songStep >= s.notes.length) {
        songStep = 0;
      } else if (item.name === s.notes[songStep]) {
        songStep++;
      }
      renderSongBanner();
    }
  }
}

function triggerAt(nx, ny, velocity = 0.8) {
  triggerItem(hitTest(nx, ny, false), nx, ny, velocity);
}

function clearTrail() {
  playedHistory = [];
  document.getElementById('note-trail-txt').textContent = 'Played notes: (tap the table or click any key)';
}

function updateCalLabel() {
  const pw = (pitchWhite !== null) ? pitchWhite.toFixed(1) : 'auto';
  const pb = (pitchBlack !== null) ? pitchBlack.toFixed(1) : 'auto';
  document.getElementById('cal-readout').textContent =
    `Span: [${yawLeft.toFixed(1)}° .. ${yawRight.toFixed(1)}°] (${degPerKey.toFixed(1)}°/key) | Y: W=${pw}° B=${pb}° | Live: (${curYaw.toFixed(1)}°, ${curPitch.toFixed(1)}°)`;
}
function applyLeftRightSpan() {
  if (Math.abs(yawRight - yawLeft) > 12) {
    degPerKey = Math.max(3.5, Math.min(14.0, Math.abs(yawRight - yawLeft) / numWhiteKeys));
    yawCenter = (yawLeft + yawRight) / 2.0;
    document.getElementById('sl-space').value = degPerKey.toFixed(1);
    const approxCm = (degPerKey * 0.32).toFixed(1);
    document.getElementById('val-space').textContent = `${degPerKey.toFixed(1)}° (~${approxCm} cm)`;
    savePrefs();
  }
  updateCalLabel();
}
function calLeft()  { yawLeft = curYaw; applyLeftRightSpan(); }
function calRight() { yawRight = curYaw; applyLeftRightSpan(); }
function calWhiteRow() {
  pitchWhite = curPitch;
  if (pitchBlack === null || Math.abs(pitchBlack - pitchWhite) < 5) pitchBlack = pitchWhite + 11.0;
  updateCalLabel();
}
function calBlackRow() {
  pitchBlack = curPitch;
  if (pitchWhite === null) pitchWhite = curPitch - 11.0;
  updateCalLabel();
}
function centerNow() {
  yawCenter = 0.0;
  recomputeSpanFromSpacing();
  pitchWhite = curPitch;
  pitchBlack = curPitch + 11.0;
  sendCmd('Z');
  updateCalLabel();
}

async function sendCmd(cmd) {
  await fetch('/api/cmd', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ cmd }) });
}
function updateTapThr(v) {
  const f = Number(v);
  document.getElementById('val-tap').textContent = f.toFixed(2) + 'g';
  document.getElementById('vel-readout').textContent = `Trigger @ ${f.toFixed(2)}g`;
  sendCmd('T=' + f.toFixed(2));
}

// Keyboard shortcuts + PC keyboard fallback (A S D F G H J K L)
const PC_KEY_MAP = { a:'C4', w:'C#4', s:'D4', e:'D#4', d:'E4', f:'F4', t:'F#4', g:'G4', y:'G#4', h:'A4', u:'A#4', j:'B4', k:'C5', l:'D5' };
window.addEventListener('keydown', e => {
  if (e.repeat || e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
  if (e.code === 'Space') { e.preventDefault(); centerNow(); }
  else if (e.key === '1') calLeft();
  else if (e.key === '2') calRight();
  else if (e.key === '3') calWhiteRow();
  else if (e.key === '4') calBlackRow();
  else if (e.key.toLowerCase() === 's' && e.shiftKey) toggleSustain();
  else if (e.key.toLowerCase() === 'r') toggleRecord();
  else {
    const noteName = PC_KEY_MAP[e.key.toLowerCase()];
    if (noteName && instrument !== 'drums') {
      const k = findNoteByName(noteName);
      if (k) {
        const nx = k.cx !== undefined ? k.cx : (k.idx + 0.5) / WHITE_KEYS.length;
        const ny = k.cx !== undefined ? 0.25 : 0.78;
        triggerItem({ ...k, isBlack: k.cx !== undefined }, nx, ny, 0.80);
      }
    }
  }
});

const canvas = document.getElementById('stage');
const ctx = canvas.getContext('2d');
const vizCanvas = document.getElementById('viz');
const vctx = vizCanvas.getContext('2d');

canvas.addEventListener('mousedown', e => {
  const rect = canvas.getBoundingClientRect();
  const nx = (e.clientX - rect.left) / rect.width;
  const ny = (e.clientY - rect.top) / rect.height;
  triggerAt(nx, ny, 0.85);
});

// ===========================================================================
// 5. 60 FPS Studio Canvas Renderer + Real-Time Spectrum Visualizer
// ===========================================================================
function drawVisualizer() {
  const W = vizCanvas.width, H = vizCanvas.height;
  vctx.clearRect(0, 0, W, H);
  if (!analyser || !vizData) return;
  analyser.getByteFrequencyData(vizData);
  const bars = 26;
  const bw = W / bars;
  for (let i = 0; i < bars; i++) {
    const v = vizData[i] / 255.0;
    const h = Math.max(2, v * (H - 4));
    vctx.fillStyle = v > 0.6 ? '#4ade80' : '#38bdf8';
    vctx.fillRect(i * bw + 1.5, H - h - 2, bw - 3, h);
  }
}

function draw() {
  drawVisualizer();
  const W = canvas.width, H = canvas.height;
  const now = performance.now();
  ctx.clearRect(0, 0, W, H);

  const hoverItem = hitTest(smoothX, smoothY, true);
  lastHoverKey = hoverItem;
  if (hoverItem) document.getElementById('hover-note').textContent = `Aim: ${hoverItem.name}`;

  const curTarget = (activeSongId && SONGS[activeSongId] && songStep < SONGS[activeSongId].notes.length)
    ? SONGS[activeSongId].notes[songStep] : null;
  const nextTarget = (activeSongId && SONGS[activeSongId] && songStep + 1 < SONGS[activeSongId].notes.length)
    ? SONGS[activeSongId].notes[songStep + 1] : null;

  if (instrument === 'drums') {
    const pw = W / 4, ph = H / 2;
    DRUM_PADS.forEach(p => {
      const x = p.col * pw + 11, y = p.row * ph + 11, w = pw - 22, h = ph - 22;
      const isHover = hoverItem && hoverItem.name === p.name;
      const isHit = (activeFlashes[p.name] || 0) > now;
      const grad = ctx.createLinearGradient(x, y, x, y + h);
      grad.addColorStop(0, isHit ? p.color : (isHover ? '#202d4c' : '#131b2e'));
      grad.addColorStop(1, isHit ? p.color : '#0b101d');
      ctx.fillStyle = grad;
      ctx.strokeStyle = isHit ? '#ffffff' : (isHover ? p.color : '#2a3756');
      ctx.lineWidth = isHover || isHit ? 3.5 : 1.5;
      ctx.beginPath(); ctx.roundRect(x, y, w, h, 15); ctx.fill(); ctx.stroke();

      // Top accent bar on pad
      ctx.fillStyle = p.color;
      ctx.beginPath(); ctx.roundRect(x + 14, y + 10, w - 28, 5, 3); ctx.fill();

      ctx.fillStyle = isHit ? '#050810' : '#f8fafc';
      ctx.font = '800 25px Inter, system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(p.name, x + w/2, y + h/2 + 4);
    });
  } else {
    const N = WHITE_KEYS.length;
    const slotW = W / N;
    const gap = Math.max(5, Math.min(9, Math.round(slotW * 0.11)));

    WHITE_KEYS.forEach((k, i) => {
      const x = i * slotW + gap / 2;
      const w = slotW - gap;
      const isHover = hoverItem && !hoverItem.isBlack && hoverItem.name === k.name;
      const isHit = (activeFlashes[k.name] || 0) > now;
      const isTarget = curTarget === k.name;
      const isNext = nextTarget === k.name;
      const pressY = isHit ? 5 : 0;
      const h = H - 16 - pressY;

      // Subtle ivory gradient + octave shading
      const grad = ctx.createLinearGradient(x, 8, x, H);
      if (isHit) {
        grad.addColorStop(0, '#86efac'); grad.addColorStop(1, '#22c55e');
      } else if (isTarget) {
        grad.addColorStop(0, '#fef08a'); grad.addColorStop(1, '#f59e0b');
      } else if (isHover) {
        grad.addColorStop(0, '#dbeafe'); grad.addColorStop(1, '#93c5fd');
      } else {
        const top = (k.octave === 4) ? '#ffffff' : (k.octave < 4 ? '#e8eef7' : '#f6f9ff');
        const bot = (k.octave === 4) ? '#e2e8f0' : (k.octave < 4 ? '#cbd5e1' : '#dbe5f2');
        grad.addColorStop(0, top); grad.addColorStop(1, bot);
      }

      ctx.fillStyle = grad;
      ctx.strokeStyle = isHit ? '#16a34a' : (isTarget ? '#fbbf24' : (isHover ? '#2563eb' : (isNext ? '#38bdf8' : '#334155')));
      ctx.lineWidth = (isHover || isHit || isTarget) ? 3.5 : (isNext ? 2.5 : 1.5);
      ctx.beginPath(); ctx.roundRect(x, 8 + pressY, w, h, [5, 5, 11, 11]); ctx.fill(); ctx.stroke();

      // Bottom 3D lip shadow
      if (!isHit) {
        ctx.fillStyle = 'rgba(15, 23, 42, 0.16)';
        ctx.beginPath(); ctx.roundRect(x + 2, H - 16, w - 4, 7, [0, 0, 9, 9]); ctx.fill();
      }

      // Guided Song pulse badge
      if (isTarget) {
        ctx.fillStyle = '#1c1100';
        ctx.font = '900 11px Inter, system-ui'; ctx.textAlign = 'center';
        ctx.fillText('▼ TAP', x + w / 2, H - 58);
      } else if (k.name === 'C4') {
        ctx.fillStyle = '#2563eb';
        ctx.beginPath(); ctx.arc(x + w / 2, H - 56, 4.5, 0, Math.PI * 2); ctx.fill();
      }

      if (use2D) {
        ctx.strokeStyle = 'rgba(59,130,246,0.18)';
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(x + 3, H * 0.50); ctx.lineTo(x + w - 3, H * 0.50); ctx.stroke();
        ctx.setLineDash([]);
      }

      ctx.fillStyle = isHit ? '#052e16' : (isTarget ? '#1c1100' : (isHover ? '#1d4ed8' : '#1e293b'));
      ctx.font = N > 18 ? '800 14px Inter, system-ui' : '800 17px Inter, system-ui';
      ctx.textAlign = 'center';
      ctx.fillText(k.name, x + w / 2, H - 28 + pressY * 0.4);
    });

    // Raised Ebony Black Sharp Keys
    const bw = slotW * 0.56;
    const bh = H * 0.49;
    BLACK_KEYS.forEach(bk => {
      const x = bk.cx * W - bw / 2;
      const isHover = hoverItem && hoverItem.isBlack && hoverItem.name === bk.name;
      const isHit = (activeFlashes[bk.name] || 0) > now;
      const isTarget = curTarget === bk.name;
      const pressY = isHit ? 4 : 0;

      const grad = ctx.createLinearGradient(x, 8, x, bh);
      if (isHit) { grad.addColorStop(0, '#4ade80'); grad.addColorStop(1, '#16a34a'); }
      else if (isTarget) { grad.addColorStop(0, '#fbbf24'); grad.addColorStop(1, '#d97706'); }
      else if (isHover) { grad.addColorStop(0, '#3b82f6'); grad.addColorStop(1, '#1d4ed8'); }
      else if (use2D) { grad.addColorStop(0, '#1e293b'); grad.addColorStop(1, '#090e1a'); }
      else { grad.addColorStop(0, 'rgba(30,41,59,0.42)'); grad.addColorStop(1, 'rgba(9,14,26,0.42)'); }

      ctx.fillStyle = grad;
      ctx.strokeStyle = isTarget ? '#fef08a' : (isHover ? '#93c5fd' : '#334155');
      ctx.lineWidth = (isHover || isHit || isTarget) ? 3 : 1.5;
      ctx.beginPath(); ctx.roundRect(x, 8 + pressY, bw, bh - pressY, [3, 3, 9, 9]); ctx.fill(); ctx.stroke();

      ctx.fillStyle = (isTarget || isHit) ? '#050810' : (use2D ? '#f8fafc' : '#64748b');
      ctx.font = N > 18 ? '700 10.5px Inter, system-ui' : '700 12.5px Inter, system-ui';
      ctx.textAlign = 'center';
      ctx.fillText(bk.shortName, x + bw / 2, bh - 14);
    });
  }

  // Velocity-scaled Hit Shockwaves
  particles = particles.filter(p => p.alpha > 0.03);
  particles.forEach(p => {
    const px = p.x * W, py = p.y * H;
    ctx.strokeStyle = `rgba(74, 222, 128, ${p.alpha})`;
    ctx.lineWidth = 3 + p.vel * 2.5;
    ctx.beginPath(); ctx.arc(px, py, p.r, 0, Math.PI * 2); ctx.stroke();
    ctx.fillStyle = `rgba(134, 239, 172, ${p.alpha})`;
    ctx.font = '800 19px Inter, system-ui'; ctx.textAlign = 'center';
    ctx.fillText('♪ ' + p.label, px, py - p.r - 8);
    p.r += 2.2 + p.vel * 1.4;
    p.alpha *= 0.90;
  });

  // Live Glowing Finger Reticle + Floating Note Pill
  const fx = smoothX * W, fy = smoothY * H;
  const haloR = 16 + curTapMeter * 28;
  ctx.fillStyle = curTapMeter > 0.55 ? 'rgba(249,115,22,0.40)' : 'rgba(56,189,248,0.22)';
  ctx.beginPath(); ctx.arc(fx, fy, haloR, 0, Math.PI * 2); ctx.fill();

  ctx.strokeStyle = 'rgba(239, 68, 68, 0.9)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(fx - 18, fy); ctx.lineTo(fx + 18, fy);
  ctx.moveTo(fx, fy - 18); ctx.lineTo(fx, fy + 18);
  ctx.stroke();

  ctx.fillStyle = '#ef4444';
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = 3;
  ctx.beginPath(); ctx.arc(fx, fy, 9, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

  if (hoverItem) {
    const tag = hoverItem.name;
    const tw = Math.max(46, tag.length * 10 + 18);
    const tx = Math.max(tw/2 + 6, Math.min(W - tw/2 - 6, fx));
    const ty = Math.max(24, fy - 30);
    ctx.fillStyle = 'rgba(7, 11, 20, 0.88)';
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.roundRect(tx - tw/2, ty - 13, tw, 24, 7); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#e0f2fe';
    ctx.font = '800 13px ui-monospace, monospace'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(tag, tx, ty - 1);
  }

  requestAnimationFrame(draw);
}
requestAnimationFrame(draw);

// ===========================================================================
// 6. Real-Time SSE Telemetry Stream from ESP32-C3 (<10ms latency)
// ===========================================================================
const es = new EventSource('/events');
es.onmessage = (ev) => {
  const d = JSON.parse(ev.data);
  const pill = document.getElementById('conn-pill');
  const txt = document.getElementById('conn-txt');
  txt.textContent = d.connected ? `ESP32 Connected (${d.port})` : 'Waiting for ESP32 USB...';
  pill.className = 'pill ' + (d.connected ? 'ok' : '');
  if (!d.connected) return;

  curYaw = d.yaw;
  curPitch = d.pitch;
  curTapMeter = d.meter;
  document.getElementById('tap-fill').style.width = Math.min(100, Math.round(d.meter * 100)) + '%';

  if (pitchWhite === null) {
    pitchWhite = curPitch;
    pitchBlack = curPitch + 11.0;
  }

  const pos = mapTo2D(curYaw, curPitch);
  smoothX = 0.55 * smoothX + 0.45 * pos.x;
  smoothY = 0.72 * smoothY + 0.28 * pos.y;
  document.getElementById('level-dot').style.top = Math.round(smoothY * 100) + '%';
  document.getElementById('level-val').textContent = curPitch.toFixed(1) + '°';
  updateCalLabel();

  if (d.tap_vel > 0) {
    const tapPos = mapTo2D(d.tap_yaw, d.tap_pitch);
    triggerAt(tapPos.x, tapPos.y, d.tap_vel);
  }
};
</script>
</body>
</html>
"""


class PianoState:
    def __init__(self):
        self.lock = threading.Lock()
        self.ser = None
        self.connected = False
        self.port = ""
        self.subscribers = []

    def send(self, cmd: str):
        with self.lock:
            s = self.ser
        if s is not None:
            try:
                s.write((cmd.strip() + "\n").encode("utf-8"))
                return True
            except Exception:
                return False
        return False

    def publish(self, payload: dict):
        msg = f"data: {json.dumps(payload)}\n\n".encode("utf-8")
        is_tap = float(payload.get("tap_vel", 0.0)) > 0.0
        with self.lock:
            dead = []
            for q in self.subscribers:
                try:
                    if q.full():
                        if is_tap:
                            q.get_nowait()
                        else:
                            continue
                    q.put_nowait(msg)
                except Exception:
                    dead.append(q)
            for q in dead:
                if q in self.subscribers:
                    self.subscribers.remove(q)


ST = PianoState()


def serial_worker(preferred_port: str = ""):
    while True:
        ports = [preferred_port] if preferred_port else sorted(
            glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*") + glob.glob("/dev/cu.usbmodem*")
        )
        if not ports:
            with ST.lock:
                ST.connected = False
                ST.port = ""
                ST.ser = None
            ST.publish({"connected": False})
            time.sleep(0.7)
            continue

        p = ports[0]
        try:
            ser = serial.Serial(p, 115200, timeout=0.15)
            time.sleep(0.3)
            with ST.lock:
                ST.connected = True
                ST.port = p
                ST.ser = ser
            while True:
                ln = ser.readline().decode("utf-8", errors="ignore").strip()
                if not ln.startswith("P,"):
                    continue
                parts = ln.split(",")
                if len(parts) != 7:
                    continue
                try:
                    ST.publish({
                        "connected": True,
                        "port": p,
                        "yaw": float(parts[1]),
                        "pitch": float(parts[2]),
                        "meter": float(parts[3]),
                        "tap_vel": float(parts[4]),
                        "tap_yaw": float(parts[5]),
                        "tap_pitch": float(parts[6]),
                    })
                except ValueError:
                    pass
        except Exception:
            with ST.lock:
                ST.connected = False
                ST.ser = None
            ST.publish({"connected": False})
            time.sleep(0.7)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            b = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = queue.Queue(maxsize=32)
            with ST.lock:
                ST.subscribers.append(q)
            try:
                while True:
                    msg = q.get(timeout=2.0)
                    self.wfile.write(msg)
                    self.wfile.flush()
            except Exception:
                pass
            finally:
                with ST.lock:
                    if q in ST.subscribers:
                        ST.subscribers.remove(q)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
        if self.path == "/api/cmd":
            ok = ST.send(str(body.get("cmd", "")))
            out = json.dumps({"ok": ok}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        else:
            self.send_response(404)
            self.end_headers()


def main():
    ap = argparse.ArgumentParser(description="SmartRing Virtual Table Piano Studio")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--serial-port", default="", help="Optional serial device (e.g. /dev/ttyACM0 or COM5)")
    args = ap.parse_args()

    t = threading.Thread(target=serial_worker, args=(args.serial_port,), daemon=True)
    t.start()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"SmartRing Virtual Table Piano Studio running at http://{args.host}:{args.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
