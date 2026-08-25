#define WEBSOCKETS_MAX_DATA_SIZE 4096

#include <WiFi.h>
#include <WebSocketsServer.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <ArduinoJson.h>

// ── Channels ───────────────────────────────────
#define CH_BASE      0
#define CH_SHOULDER  1
#define CH_ELBOW     2
#define CH_WRIST     3
#define CH_PEN       4

#define SERVO_MIN 150
#define SERVO_MAX 600

// ── Home angles ────────────────────────────────
const float HOME_BASE     = 30.0f;
const float HOME_SHOULDER = 85.0f;
const float HOME_ELBOW    = 80.0f;
const float HOME_WRIST    = 60.0f;
const float HOME_PEN      = 0.0f;

// ── Motion limits ──────────────────────────────
const float ELBOW_LIFT       = 5.0f;
const float WRIST_DEG_PER_CM = 4.0f;
const float PEN_DEG_PER_CM   = 4.0f;
const float LIM_WRIST_MIN    = 20.0f;
const float LIM_WRIST_MAX    = 100.0f;
const float LIM_PEN_MIN      = 0.0f;
const float LIM_PEN_MAX      = 60.0f;
const float LIM_ELBOW_MIN    = 60.0f;
const float LIM_ELBOW_MAX    = 100.0f;
const int   INTERP_STEPS     = 20;
const int   INTERP_DELAY_MS  = 20;

// ── State ──────────────────────────────────────
float curWrist  = HOME_WRIST;
float curPen    = HOME_PEN;
bool  penIsDown = false;

WebSocketsServer webSocket(81);
Adafruit_PWMServoDriver pca = Adafruit_PWMServoDriver();

static char               gBuf[4096];
static DynamicJsonDocument gDoc(4096);

// ── Servo ──────────────────────────────────────

void setServoRaw(uint8_t ch, float angle) {
  angle = constrain(angle, 0, 180);
  pca.setPWM(ch, 0, map((int)round(angle), 0, 180, SERVO_MIN, SERVO_MAX));
}

void moveSmooth(float toW, float toP) {
  toW = constrain(toW, LIM_WRIST_MIN, LIM_WRIST_MAX);
  toP = constrain(toP, LIM_PEN_MIN,   LIM_PEN_MAX);
  float fromW = curWrist, fromP = curPen;
  for (int i = 1; i <= INTERP_STEPS; i++) {
    float t = (float)i / INTERP_STEPS;
    setServoRaw(CH_WRIST, fromW + (toW - fromW) * t);
    setServoRaw(CH_PEN,   fromP + (toP - fromP) * t);
    delay(INTERP_DELAY_MS);
    webSocket.loop();
  }
  curWrist = toW;
  curPen   = toP;
}

// ── Pen ────────────────────────────────────────

void penUp() {
  setServoRaw(CH_ELBOW, constrain(HOME_ELBOW - ELBOW_LIFT, LIM_ELBOW_MIN, LIM_ELBOW_MAX));
  penIsDown = false;
  delay(200);
}

void penDown() {
  setServoRaw(CH_ELBOW, HOME_ELBOW);
  penIsDown = true;
  delay(200);
}

// ── Move ───────────────────────────────────────

void moveTo(float x, float y) {
  moveSmooth(HOME_WRIST + (-y) * WRIST_DEG_PER_CM,
             HOME_PEN   + (x + 2.0f) * PEN_DEG_PER_CM);
}

// ── Home ───────────────────────────────────────

void cmdHome() {
  penIsDown = false;
  setServoRaw(CH_BASE,     HOME_BASE);
  setServoRaw(CH_SHOULDER, HOME_SHOULDER);
  setServoRaw(CH_ELBOW,    HOME_ELBOW - ELBOW_LIFT);
  curWrist = HOME_WRIST;
  curPen   = HOME_PEN;
  setServoRaw(CH_WRIST, HOME_WRIST);
  setServoRaw(CH_PEN,   HOME_PEN);
  delay(300);
  Serial.println("HOME");
}

// ── Shapes ─────────────────────────────────────
// All accept dimension parameters sent by Python.
// Default values match the original calibrated sizes.

// {"shape":"square","size":1.5}
void cmdSquare(float h = 1.5f) {
  penUp();
  moveTo( h,  h);
  penDown();
  moveTo( h, -h);
  moveTo(-h, -h);
  moveTo(-h,  h);
  moveTo( h,  h);
  penUp();
  delay(300);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Square Done");
}

// {"shape":"circle","r":0.5,"cx":2.5,"cy":0.75}
void cmdCircle(float r = 0.5f, float cx = 2.5f, float cy = 0.75f) {
  penUp();
  moveTo(cx + r, cy);
  penDown();
  for (int i = 1; i <= 36; i++) {
    float a = 2.0f * PI * i / 36;
    moveTo(cx + r * cos(a), cy + r * sin(a));
  }
  penUp();
  delay(300);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Circle Done");
}

// {"shape":"triangle","size":2.0}
void cmdTriangle(float s = 2.0f) {
  float h  = s * sqrt(3.0f) / 2.0f;
  float cx = 2.0f;
  penUp();
  moveTo(cx + s/2.0f, -h/3.0f);
  penDown();
  moveTo(cx - s/2.0f, -h/3.0f);
  moveTo(cx,           h*2.0f/3.0f);
  moveTo(cx + s/2.0f, -h/3.0f);
  penUp();
  delay(300);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Triangle Done");
}

// {"shape":"moon","r":1.5}
void cmdMoon(float r = 1.5f) {
  penUp();
  moveTo(r, 0);
  penDown();
  for (int i = 0; i <= 28; i++) {
    float a = -PI/2 + PI * i / 28;
    moveTo(r * cos(a), r * sin(a));
  }
  for (int i = 28; i >= 0; i--) {
    float a = -PI/2 + PI * i / 28;
    moveTo(0.6f + 1.0f * cos(a), 1.0f * sin(a));
  }
  penUp();
  moveTo(0, 0);
  cmdHome();
  Serial.println("Moon Done");
}

// ── WebSocket handler ──────────────────────────
// Accepts JSON from Python:
//   {"shape":"square",   "size": 1.5}
//   {"shape":"circle",   "r": 0.5, "cx": 2.5, "cy": 0.75}
//   {"shape":"triangle", "size": 2.0}
//   {"shape":"moon",     "r": 1.5}
// Also accepts plain text "home" for manual reset.

void onWS(uint8_t num, WStype_t type, uint8_t* payload, size_t len) {

  if (type == WStype_CONNECTED) {
    webSocket.sendTXT(num, "ready");
    Serial.printf("[WS] client #%u connected\n", num);
    return;
  }
  if (type == WStype_DISCONNECTED) {
    Serial.printf("[WS] client #%u disconnected\n", num);
    return;
  }
  if (type != WStype_TEXT) return;

  if (len >= sizeof(gBuf)) {
    webSocket.sendTXT(num, "error:too_large");
    return;
  }

  memcpy(gBuf, payload, len);
  gBuf[len] = '\0';
  Serial.printf("[WS] %s\n", gBuf);

  // Plain-text home command
  if (strcmp(gBuf, "home") == 0) {
    cmdHome();
    webSocket.sendTXT(num, "done");
    return;
  }

  // JSON shape command from Python
  gDoc.clear();
  if (deserializeJson(gDoc, gBuf)) {
    webSocket.sendTXT(num, "error:json");
    return;
  }

  const char* shape = gDoc["shape"] | "";

  if (strcmp(shape, "square") == 0) {
    float size = gDoc["size"] | 1.5f;
    cmdSquare(size);

  } else if (strcmp(shape, "circle") == 0) {
    float r  = gDoc["r"]  | 0.5f;
    float cx = gDoc["cx"] | 2.5f;
    float cy = gDoc["cy"] | 0.75f;
    cmdCircle(r, cx, cy);

  } else if (strcmp(shape, "triangle") == 0) {
    float size = gDoc["size"] | 2.0f;
    cmdTriangle(size);

  } else if (strcmp(shape, "moon") == 0) {
    float r = gDoc["r"] | 1.5f;
    cmdMoon(r);

  } else {
    webSocket.sendTXT(num, "error:unknown_shape");
    return;
  }

  webSocket.sendTXT(num, "done");
}

// ── Setup ──────────────────────────────────────

void setup() {
  Serial.begin(115200);

  Wire.begin(21, 22);
  pca.begin();
  pca.setPWMFreq(50);
  delay(500);
  cmdHome();

  WiFi.softAP("RobotArm", "12345678");
  delay(500);

  Serial.println();
  Serial.println("=== WIFI INFO ===");
  Serial.println("SSID     : RobotArm");
  Serial.println("Password : 12345678");
  Serial.print  ("IP       : ");
  Serial.println(WiFi.softAPIP());
  Serial.println("=================");

  webSocket.begin();
  webSocket.onEvent(onWS);

  Serial.println("READY");
}

// ── Loop ───────────────────────────────────────

void loop() {
  webSocket.loop();
}
