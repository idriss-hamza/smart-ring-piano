# SmartRing Virtual Table Piano & 2D Drum Studio

Turn any flat desk into a responsive, velocity-sensitive **virtual piano and 2D drum pad** using an **ESP32-C3 SuperMini** and a tiny 6-axis **MPU6050 / MPU6500** motion sensor mounted on your index finger.

Glide your finger silently across the table to aim across **12, 18, or 22 wide-spaced piano keys** (up to 37 notes with sharps) while watching your live 2D `(X, Y)` cursor, elevation gauge, and tap-impact meter in the browser—then **tap the table** to trigger zero-latency polyphonic audio scaled by tap strength.

<p align="center">
  <img src="docs/images/piano_architecture.png" alt="SmartRing 2D Virtual Table Piano Architecture" width="96%" />
</p>

---

## Highlights & Features

- **Silent Aim, Tap-to-Play (Zero Hover False Triggers):** A 500 Hz high-pass vertical shock detector separates crisp desk impacts (`> 0.55g` tunable live) from smooth finger sliding (`< 0.12g`), so aiming never triggers accidental notes.
- **36 ms Pre-Impact Position Lookback:** A ring buffer inside the ESP32-C3 stores the exact `(yaw, pitch)` aimed **36 ms before** each strike, ensuring the downward tapping motion never shifts the note onto an adjacent key.
- **Wide Real-Piano Desk Spacing:** Direct **`Key Spacing`** control (`3.5°–14.0°` per key, default `7.5° ≈ 2.4 cm` per tile) plus 10% key-border hysteresis and auto-anchored resting white-key row.
- **5 Built-In WebAudio Synthesizers (Zero External Samples):**
  - `Grand Piano` (multi-harmonic velocity-sensitive voice)
  - `Rhodes Electric Piano` (warm sine body + bell tine)
  - `Warm Analog Synth` (detuned dual sawtooth + resonant low-pass envelope)
  - `Plucked Harp / Guitar` (fast bright pluck transient)
  - `2D Drum Kit` (8-pad 2×4 surface: Kick, Snare, Hi-Hat, Clap, Crash, Tom 1, Tom 2, Ride)
- **Beginner-Friendly Musical Tools:**
  - **Play-Along Song Guides:** Built-in melodies (*Ode to Joy*, *Twinkle Twinkle*, *Happy Birthday*, *Für Elise Intro*, *Canon in D*, *C Major Warmup*) with glowing gold target keys and audio preview.
  - **Auto-Chord Mode:** Tap a single key to play a full diatonic 3-note piano chord (`C Major`, `D Minor`, `A Minor`, `G Major`, etc.) or Power Octave.
  - **Multi-Layer Loop Recorder + Standard MIDI (`.mid`) Export:** Record a drum groove or bassline, click `↻ Loop`, overdub piano melodies live on top, and export your performance as a standard `.mid` file for FL Studio, Ableton, GarageBand, or MuseScore.
  - **Studio Reverb, Sustain (`Shift+S`), Metronome (`60–160 BPM`), & Live FFT Audio Visualizer.**
- **Try Without Hardware:** Mouse clicks and computer keyboard keys (`A–L`, `W/E/T/Y/U`) work out of the box so anyone can audition the synthesizer before wiring the ESP32-C3.

---

## How the 500 Hz IMU Tracking Works

Raw accelerometer double-integration drifts rapidly on cheap MEMS sensors. Instead, [`firmware/src/main.cpp`](firmware/src/main.cpp) uses clean rotational kinematics tailored specifically to a finger moving over a desk:

1. **Self-Healing Stillness Gyro-Bias Tracker:** Continuously detects stillness via raw gyro jitter (`< 1.8 deg/s` + `|aMag - 1g| < 0.045g`)—independent of initial bias error—and locks resting yaw drift down to **`0.00°/s`**.
2. **Gravity-Projected World Vertical Yaw (`X`-Axis):** Tracks the live unit gravity vector `g_est` via complementary fusion and projects angular rate onto `g_est` (`worldYawRate = -dot(gyro, g_est)`). Sideways finger sweeps stay decoupled from finger roll or tilt, across a wide `±170°` workspace.
3. **Roll-Immune Finger Pitch (`Y`-Axis):** Uses `atan2(ax, sqrt(ay² + az²))` fused with `-gy` for zero-drift 2D selection between the lower **White Keys** row and upper **Black Sharp Keys** row (and Top/Bottom rows in 2D Drum Kit mode).
4. **High-Pass Desk Shock Detector (`500 Hz`, `184 Hz` DLPF, `±8g`):** High-pass filters vertical acceleration along gravity to measure crisp impact spikes (`135 ms` rebound debounce) and maps impact magnitude to MIDI-style note velocity (`0.28–1.00`).

---

## Hardware & 4-Wire Pinout

Uses the exact same minimal 4-wire finger-mounted setup as [`smart-writing-ring`](https://github.com/idriss-hamza/smart-writing-ring): only the ~2 g IMU sits on your index finger while the ESP32-C3 SuperMini rests lightly on the back of your hand.

| Component | Part | Notes |
| :--- | :--- | :--- |
| **Microcontroller** | **ESP32-C3 SuperMini (USB-C)** | 160 MHz RISC-V, native USB-CDC serial (`115200` baud) |
| **6-Axis IMU** | **MPU6050 / MPU6500 (GY-521)** | Accepts both `MPU6050` (`0x68`) and `MPU6500` (`0x70`) `WHO_AM_I` IDs |
| **Connecting Cable** | `12–15 cm` thin flexible 4-wire cord | Keeps finger movement unrestricted across the desk |

| ESP32-C3 SuperMini | GY-521 (MPU6050 / MPU6500) | Notes |
| :---: | :---: | :--- |
| **`3V3`** | **`VCC`** | Strictly 3.3V logic (never 5V) |
| **`GND`** | **`GND`** | Common ground |
| **`GPIO 4`** | **`SCL`** | I2C Clock (firmware auto-scans common pin pairs) |
| **`GPIO 3`** | **`SDA`** | I2C Data (`400 kHz` Fast-Mode I2C) |

<p align="center">
  <img src="docs/images/wiring_diagram.png" alt="4-Wire ESP32-C3 to MPU6050 Wiring Diagram" width="48%" />
  <img src="docs/images/soldering_and_hand_mount.png" alt="Hand Mount & Soldering Layout" width="48%" />
</p>

*(Optional wireless 3D-printed ring housing render shown below—see [`smart-writing-ring`](https://github.com/idriss-hamza/smart-writing-ring) for the full parametric ring assembly.)*

<p align="center">
  <img src="docs/images/ring_hero.png" alt="3D-Printed Smart Ring Enclosure Concept" width="52%" />
</p>

---

## Quick Start

### 1. Flash the ESP32-C3 Firmware

Requires [PlatformIO](https://platformio.org/):

```bash
cd firmware
pio run -t upload
```

> `firmware/platformio.ini` already enables `-DARDUINO_USB_MODE=1 -DARDUINO_USB_CDC_ON_BOOT=1` so the ESP32-C3 SuperMini streams over its native USB-C port.

### 2. Install Python Dependency & Run the Studio

```bash
pip install -r requirements.txt
python3 piano_app.py
```

Optional CLI flags:

```bash
python3 piano_app.py --port 8767 --serial-port /dev/ttyACM0   # Linux
python3 piano_app.py --port 8767 --serial-port COM5           # Windows
```

### 3. Open in Your Browser & Play

Open **http://127.0.0.1:8767**:

1. Click **`Enable Sound`** once to unlock WebAudio.
2. Rest your finger comfortably in the middle of your desk and press **`SPACE`** (`Center`) — this centers the keyboard on Middle `C4` and locks your natural White Key level.
3. Adjust **`Key Spacing`** (`3.5°–14.0°`) so moving ~2 cm slides cleanly to the next tile, and tune **`Tap Threshold`** (`0.25g–1.25g`) to match your desk surface.
4. Hover silently to aim, then **tap the table** to play!

---

## Keyboard Shortcuts

| Key | Action |
| :--- | :--- |
| **`SPACE`** | Re-center keyboard on current finger yaw & anchor White Key row |
| **`1` / `2`** | Optional manual Left / Right desk span calibration |
| **`3` / `4`** | Set White Key row / Black Sharp Key row pitch angles |
| **`R`** | Start / Stop loop recording |
| **`Shift + S`** | Toggle Sustain pedal |
| **`A S D F G H J K L`** | Play `C4–D5` directly from computer keyboard (sharps on `W E T Y U`) |

---

## Serial Protocol (`115200` baud)

**ESP32-C3 → PC (`100 Hz`):**
```text
P,<yaw_deg>,<pitch_deg>,<tap_meter_0_1>,<tap_vel_0_1>,<tap_yaw>,<tap_pitch>
```
- `tap_vel` is `0.00` on hover frames and `0.28–1.00` on the single frame a physical desk impact triggers.
- `tap_yaw` and `tap_pitch` come from the **36 ms pre-impact ring buffer**.

**PC → ESP32-C3 (newline-terminated commands):**
- `Z` — Reset horizontal yaw angle to `0.0°`
- `C` — Run 0.7 s stillness gyro-bias & gravity calibration
- `T=<val>` — Live-update high-pass tap shock threshold in `g` (`0.22–1.80`, default `0.55`)

---

## Repository Structure

```text
smart-ring-piano/
├── firmware/
│   ├── platformio.ini          # ESP32-C3 SuperMini USB-CDC PlatformIO config
│   └── src/
│       └── main.cpp            # 500 Hz IMU fusion, stillness bias tracker, 36ms pre-impact tap detector
├── piano_app.py                # Local SSE server + full Studio WebAudio Piano & 2D Drum web app
├── requirements.txt            # pyserial
├── docs/images/                # Architecture diagram, wiring & hand-mount diagrams, 3D ring concept
├── LICENSE                     # MIT
└── README.md
```

---

## License

MIT License — see [LICENSE](LICENSE).
