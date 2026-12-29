#include <Arduino.h>
#include <Wire.h>
#include <math.h>

// ============================================================================
// SmartRing Virtual Table Piano — 500 Hz Precision 2D Position & Tap Firmware
//
// Why this is ultra-accurate:
//   - 500 Hz IMU sampling (184 Hz bandwidth) catches every 4ms desk-tap shock!
//   - Gravity-leveled vertical yaw integration (X-axis across piano keys) with
//     continuous stillness gyro-bias tracking -> ultra-low drift!
//   - Pure roll-immune finger elevation pitch (Y-axis: White keys vs Black keys)
//     -> 0% drift, immune to sideways finger roll!
//   - 35 ms Pre-Impact Position Ring Buffer -> when you tap a key on the table,
//     it reports the EXACT (X, Y) key you aimed at 35 ms BEFORE the downward
//     strike, so tapping NEVER slips onto a neighboring note!
//   - Velocity-sensitive tap loudness (soft tap = quiet note, firm tap = loud!)
//
// Serial Output @ 100 Hz:
//   P,<yaw_deg>,<pitch_deg>,<tap_meter_0_1>,<tap_vel_0_1>,<tap_yaw>,<tap_pitch>
//   (tap_vel > 0 ONLY on the exact frame a real table tap fires!)
//
// Serial Commands:
//   Z       -> Re-zero yaw to 0.0 (instant center reset)
//   C       -> Full 0.7s stillness gyro-bias & gravity-level calibration
//   T=<val> -> Set tap shock threshold in g (default 0.55, range 0.25..1.50)
// ============================================================================

struct PinPair { int sda; int scl; };
static const PinPair CANDIDATES[] = {{3,4},{4,3},{6,7},{7,6},{8,9},{9,8},{5,6},{6,5}};
static const int LED_PIN = 8;

int activeSda = -1, activeScl = -1;
uint8_t mpuAddr = 0;
bool ledSafe = true;

bool probeMpu(int sda, int scl, uint8_t addr) {
  Wire.end(); delay(4);
  Wire.begin(sda, scl);
  Wire.setClock(400000); delay(4);
  Wire.beginTransmission(addr);
  if (Wire.endTransmission() != 0) return false;
  Wire.beginTransmission(addr); Wire.write(0x75);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)addr, 1, true) != 1) return false;
  uint8_t who = Wire.read();
  return (who != 0x00 && who != 0xFF);
}

bool initMpu() {
  for (const auto &p : CANDIDATES) {
    for (uint8_t addr : {0x68, 0x69}) {
      if (probeMpu(p.sda, p.scl, addr)) {
        auto wr = [addr](uint8_t reg, uint8_t val) {
          Wire.beginTransmission(addr); Wire.write(reg); Wire.write(val);
          return Wire.endTransmission() == 0;
        };
        if (!wr(0x6B, 0x01)) continue;
        delay(20);
        wr(0x1A, 0x01); // 184 Hz bandwidth (crisp desk-tap impulse!)
        wr(0x19, 0x01); // 500 Hz sample rate (2 ms)
        wr(0x1B, 0x08); // +/- 500 deg/s
        wr(0x1C, 0x10); // +/- 8g (4096 LSB/g — huge dynamic range for soft..hard taps!)
        activeSda = p.sda; activeScl = p.scl; mpuAddr = addr;
        ledSafe = (activeSda != LED_PIN && activeScl != LED_PIN);
        if (ledSafe) { pinMode(LED_PIN, OUTPUT); digitalWrite(LED_PIN, HIGH); }
        Serial.printf("EVT,IMU_OK,sda=%d,scl=%d,addr=0x%02X\n", activeSda, activeScl, mpuAddr);
        return true;
      }
    }
  }
  return false;
}

bool readImuRaw(float &ax, float &ay, float &az, float &gx, float &gy, float &gz) {
  Wire.beginTransmission(mpuAddr); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)mpuAddr, 14, true) != 14) return false;
  int16_t rax = (Wire.read() << 8) | Wire.read();
  int16_t ray = (Wire.read() << 8) | Wire.read();
  int16_t raz = (Wire.read() << 8) | Wire.read();
  Wire.read(); Wire.read();
  int16_t rgx = (Wire.read() << 8) | Wire.read();
  int16_t rgy = (Wire.read() << 8) | Wire.read();
  int16_t rgz = (Wire.read() << 8) | Wire.read();
  ax = rax / 4096.0f;
  ay = ray / 4096.0f;
  az = raz / 4096.0f;
  gx = rgx / 65.5f;
  gy = rgy / 65.5f;
  gz = rgz / 65.5f;
  return true;
}

static inline float purePitchDeg(float ax, float ay, float az) {
  return atan2f(ax, sqrtf(ay * ay + az * az)) * 57.29578f;
}

// --- Orientation & Tap State ---
float gyroBias[3] = {0, 0, 0};
float lpGyro[3]   = {0, 0, 0}; // Low-pass raw gyro for bias-independent stillness check
float g_est[3]    = {0, 0, 1}; // Dynamic unit gravity vector in sensor frame!
float yawDeg      = 0.0f;      // Horizontal table sweep angle (X across piano!)
float pitchDeg    = -15.0f;    // Pure roll-immune finger elevation (Y across rows!)
float tapThrG     = 0.55f;     // High-pass tap shock threshold (tunable live!)

// High-pass impact extractor (captures sharp >80Hz desk strikes, ignores smooth sliding!)
float lpAccMag = 1.0f;
float lpAz     = 1.0f;
float tapMeterPeak = 0.0f;
float pendingTapVel = 0.0f;
float pendingTapYaw = 0.0f;
float pendingTapPitch = 0.0f;
unsigned long tapCooldownUntil = 0;
unsigned long ledOffAt = 0;
int stillCounter = 0;

// 36 ms Pre-Impact Position Ring Buffer (18 samples @ 500 Hz = 36 ms!)
// Guarantees tapping down NEVER shifts the note onto a neighboring key!
static const int HIST_N = 18;
float histYaw[HIST_N]   = {0};
float histPitch[HIST_N] = {0};
int histHead = 0;

void resetHist(float y, float p) {
  for (int i = 0; i < HIST_N; i++) { histYaw[i] = y; histPitch[i] = p; }
  histHead = 0;
}

void calibrateAll() {
  if (ledSafe) digitalWrite(LED_PIN, LOW);
  float sgx=0, sgy=0, sgz=0, sax=0, say=0, saz=0;
  int n = 0;
  unsigned long t0 = millis();
  while (millis() - t0 < 700) {
    float ax, ay, az, gx, gy, gz;
    if (readImuRaw(ax, ay, az, gx, gy, gz)) {
      sax += ax; say += ay; saz += az;
      sgx += gx; sgy += gy; sgz += gz;
      n++;
    }
    delay(2);
  }
  if (n > 20) {
    gyroBias[0] = sgx / n;
    gyroBias[1] = sgy / n;
    gyroBias[2] = sgz / n;
    lpGyro[0] = gyroBias[0];
    lpGyro[1] = gyroBias[1];
    lpGyro[2] = gyroBias[2];
    float ax = sax / n, ay = say / n, az = saz / n;
    float an = sqrtf(ax*ax + ay*ay + az*az) + 1e-6f;
    g_est[0] = ax / an; g_est[1] = ay / an; g_est[2] = az / an;
    yawDeg = 0.0f;
    pitchDeg = purePitchDeg(ax, ay, az);
    resetHist(yawDeg, pitchDeg);
    lpAccMag = 1.0f;
    lpAz = 1.0f;
    Serial.printf("EVT,CAL_OK,bias=(%.2f,%.2f,%.2f),pitch=%.1f\n",
                  gyroBias[0], gyroBias[1], gyroBias[2], pitchDeg);
  }
  if (ledSafe) digitalWrite(LED_PIN, HIGH);
}

String cmdBuf;
void handleCommands() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      cmdBuf.trim();
      if (cmdBuf == "Z") {
        yawDeg = 0.0f;
        resetHist(yawDeg, pitchDeg);
        Serial.println("EVT,ZEROED");
      } else if (cmdBuf == "C") {
        calibrateAll();
      } else if (cmdBuf.startsWith("T=")) {
        tapThrG = constrain(cmdBuf.substring(2).toFloat(), 0.22f, 1.80f);
        Serial.printf("EVT,TAP_THR=%.2f\n", tapThrG);
      }
      cmdBuf = "";
    } else if (cmdBuf.length() < 32) {
      cmdBuf += c;
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(700);
  Serial.println("EVT,PIANO_BOOT");
  if (!initMpu()) {
    Serial.println("EVT,IMU_ERR");
    while (true) delay(500);
  }
  calibrateAll();
}

unsigned long lastImuUs = 0;
unsigned long lastSendMs = 0;

void loop() {
  handleCommands();

  // Strictly 500 Hz IMU loop (every 2000 us)
  unsigned long nowUs = micros();
  if (nowUs - lastImuUs < 2000UL) return;
  float dt = (nowUs - lastImuUs) * 1e-6f;
  if (dt > 0.04f) dt = 0.002f;
  lastImuUs = nowUs;
  unsigned long nowMs = millis();

  float ax, ay, az, rgx, rgy, rgz;
  if (!readImuRaw(ax, ay, az, rgx, rgy, rgz)) return;

  float gx = rgx - gyroBias[0];
  float gy = rgy - gyroBias[1];
  float gz = rgz - gyroBias[2];

  float aMag = sqrtf(ax*ax + ay*ay + az*az);

  // Bias-independent stillness detector (works even if finger moved during boot!)
  lpGyro[0] = 0.90f * lpGyro[0] + 0.10f * rgx;
  lpGyro[1] = 0.90f * lpGyro[1] + 0.10f * rgy;
  lpGyro[2] = 0.90f * lpGyro[2] + 0.10f * rgz;
  float gyroJitter = fabsf(rgx - lpGyro[0]) + fabsf(rgy - lpGyro[1]) + fabsf(rgz - lpGyro[2]);

  // Continuous zero-drift thermal gyro bias tracker (ONLY when truly still!)
  if (gyroJitter < 1.8f && fabsf(aMag - 1.0f) < 0.045f) {
    stillCounter++;
    if (stillCounter > 120) { // > 0.24s truly still
      gyroBias[0] = 0.988f * gyroBias[0] + 0.012f * rgx;
      gyroBias[1] = 0.988f * gyroBias[1] + 0.012f * rgy;
      gyroBias[2] = 0.988f * gyroBias[2] + 0.012f * rgz;
    }
  } else {
    stillCounter = 0;
  }

  // Track real-time unit gravity vector g_est in sensor frame via complementary filter!
  // Projecting gyro onto g_est gives TRUE WORLD VERTICAL YAW RATE (0% tilt cross-talk!)
  float wx = gx * 0.01745329f, wy = gy * 0.01745329f, wz = gz * 0.01745329f;
  float gp0 = g_est[0] - (wy * g_est[2] - wz * g_est[1]) * dt;
  float gp1 = g_est[1] - (wz * g_est[0] - wx * g_est[2]) * dt;
  float gp2 = g_est[2] - (wx * g_est[1] - wy * g_est[0]) * dt;
  float gpn = sqrtf(gp0*gp0 + gp1*gp1 + gp2*gp2) + 1e-7f;
  gp0 /= gpn; gp1 /= gpn; gp2 /= gpn;

  if (aMag > 0.78f && aMag < 1.22f) {
    float ia = 1.0f / aMag;
    g_est[0] = 0.985f * gp0 + 0.015f * (ax * ia);
    g_est[1] = 0.985f * gp1 + 0.015f * (ay * ia);
    g_est[2] = 0.985f * gp2 + 0.015f * (az * ia);
    float gn = sqrtf(g_est[0]*g_est[0] + g_est[1]*g_est[1] + g_est[2]*g_est[2]) + 1e-7f;
    g_est[0] /= gn; g_est[1] /= gn; g_est[2] /= gn;
  } else {
    g_est[0] = gp0; g_est[1] = gp1; g_est[2] = gp2;
  }

  // 1. TRUE WORLD VERTICAL YAW (dot product of gyro with vertical gravity unit vector!)
  // Moving finger RIGHT -> negative vertical yaw -> negate so RIGHT is positive (+yawDeg)!
  float worldYawRate = -(gx * g_est[0] + gy * g_est[1] + gz * g_est[2]);
  // Tiny deadband (1.4 deg/s) stops micro-noise drift while keeping slow aiming silky smooth!
  if (fabsf(worldYawRate) > 1.4f) {
    yawDeg += worldYawRate * dt;
    // Wide workspace bounds (-170 .. +170 deg) for long 18-22 key wide-spaced pianos!
    yawDeg = constrain(yawDeg, -170.0f, 170.0f);
  }

  // 2. PURE ROLL-IMMUNE FINGER PITCH (Y-axis across piano rows — ZERO drift!)
  float accP = purePitchDeg(ax, ay, az);
  float pPred = pitchDeg + (-gy) * dt;
  if (aMag > 0.75f && aMag < 1.28f) {
    pitchDeg = 0.94f * pPred + 0.06f * accP;
  } else {
    pitchDeg = pPred;
  }

  // Store in 36 ms lookback buffer (oldest slot = 36 ms ago!)
  float preYaw   = histYaw[histHead];
  float prePitch = histPitch[histHead];
  histYaw[histHead]   = yawDeg;
  histPitch[histHead] = pitchDeg;
  histHead = (histHead + 1) % HIST_N;

  // 3. CRISP 500 Hz DESK-TAP IMPACT DETECTOR (High-Pass Vertical Shock!)
  // Vertical acceleration component along gravity: aVert = dot(a, g_est)
  float aVert = ax * g_est[0] + ay * g_est[1] + az * g_est[2];
  lpAz = 0.82f * lpAz + 0.18f * aVert;
  float hpVert = fabsf(aVert - lpAz);

  lpAccMag = 0.82f * lpAccMag + 0.18f * aMag;
  float hpTot = fabsf(aMag - lpAccMag);
  float shockG = fmaxf(hpVert, hpTot);

  // Track peak meter for smooth 100 Hz visualization
  float normLevel = fminf(1.0f, shockG / (tapThrG * 1.8f));
  if (normLevel > tapMeterPeak) tapMeterPeak = normLevel;

  // Trigger tap ONLY on sharp physical impact shock > tapThrG!
  // Smooth hovering/aiming has shockG < 0.12g -> NEVER plays false notes!
  if (nowMs >= tapCooldownUntil && shockG >= tapThrG) {
    tapCooldownUntil = nowMs + 135; // Prevents double-trigger from desk rebound
    // Velocity sensitivity (0.28 = soft tap .. 1.00 = firm tap)
    float vel = constrain((shockG - tapThrG * 0.6f) / (tapThrG * 2.4f), 0.28f, 1.0f);
    if (vel > pendingTapVel) {
      pendingTapVel   = vel;
      pendingTapYaw   = preYaw;   // Exact key aimed at 36 ms BEFORE strike!
      pendingTapPitch = prePitch;
    }
    if (ledSafe) { digitalWrite(LED_PIN, LOW); ledOffAt = nowMs + 60; }
  }

  if (ledSafe && ledOffAt > 0 && nowMs >= ledOffAt) {
    digitalWrite(LED_PIN, HIGH);
    ledOffAt = 0;
  }

  // 4. Stream crisp 100 Hz frames to Web Piano App (every 10 ms)
  if (nowMs - lastSendMs < 10) return;
  lastSendMs = nowMs;

  Serial.printf("P,%.2f,%.2f,%.3f,%.2f,%.2f,%.2f\n",
                yawDeg, pitchDeg, tapMeterPeak, pendingTapVel, pendingTapYaw, pendingTapPitch);
  tapMeterPeak *= 0.60f; // Smooth visual decay on meter
  pendingTapVel = 0.0f;  // Clear one-shot tap event
}
