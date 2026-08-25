#define WEBSOCKETS_MAX_DATA_SIZE 4096

#include <WiFi.h>
#include <WebServer.h>
#include <WebSocketsServer.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <ArduinoJson.h>

#define CH_BASE      0
#define CH_SHOULDER  1
#define CH_ELBOW     2
#define CH_WRIST     3
#define CH_PEN       4

#define SERVO_MIN 150
#define SERVO_MAX 600

const float HOME_BASE     = 30.0f;
const float HOME_SHOULDER = 85.0f;
const float HOME_ELBOW    = 80.0f;
const float HOME_WRIST    = 60.0f;
const float HOME_PEN      = 0.0f;

const float ELBOW_LIFT = 5.0f;

const float WRIST_DEG_PER_CM = 4.0f;
const float PEN_DEG_PER_CM   = 4.0f;

const float LIM_WRIST_MIN = 20.0f;
const float LIM_WRIST_MAX = 100.0f;
const float LIM_PEN_MIN   = 0.0f;
const float LIM_PEN_MAX   = 60.0f;
const float LIM_ELBOW_MIN = 60.0f;
const float LIM_ELBOW_MAX = 100.0f;

const int INTERP_STEPS    = 20;
const int INTERP_DELAY_MS = 20;

float curWrist  = HOME_WRIST;
float curPen    = HOME_PEN;
bool  penIsDown = false;

WebServer server(80);
WebSocketsServer webSocket(81);
Adafruit_PWMServoDriver pca = Adafruit_PWMServoDriver();

static char               gBuf[4096];
static DynamicJsonDocument gDoc(6144);

// ================= SERVO =================

void setServoRaw(uint8_t ch, float angle) {
  angle = constrain(angle, 0, 180);
  int pulse = map((int)round(angle), 0, 180, SERVO_MIN, SERVO_MAX);
  pca.setPWM(ch, 0, pulse);
}

void moveSmooth(float toW, float toP) {
  toW = constrain(toW, LIM_WRIST_MIN, LIM_WRIST_MAX);
  toP = constrain(toP, LIM_PEN_MIN,   LIM_PEN_MAX);
  float fromW = curWrist;
  float fromP = curPen;
  for (int i = 1; i <= INTERP_STEPS; i++) {
    float t = (float)i / INTERP_STEPS;
    setServoRaw(CH_WRIST, fromW + (toW - fromW) * t);
    setServoRaw(CH_PEN,   fromP + (toP - fromP) * t);
    delay(INTERP_DELAY_MS);
  }
  curWrist = toW;
  curPen   = toP;
}

// ================= PEN =================

void penUp() {
  float lifted = constrain(HOME_ELBOW - ELBOW_LIFT, LIM_ELBOW_MIN, LIM_ELBOW_MAX);
  setServoRaw(CH_ELBOW, lifted);
  penIsDown = false;
  delay(200);
}

void penDown() {
  setServoRaw(CH_ELBOW, HOME_ELBOW);
  penIsDown = true;
  delay(200);
}

// ================= MOVE =================

void moveTo(float x, float y) {
  float wAngle = HOME_WRIST + (-y) * WRIST_DEG_PER_CM;
  float pAngle = HOME_PEN   + (x + 2.0f) * PEN_DEG_PER_CM;
  moveSmooth(wAngle, pAngle);
}

// ================= HOME =================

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

// ================= CALIBRATION =================

void cmdTestX() {
  penUp();
  moveTo(0, 0);  delay(400);
  moveTo(2, 0);  delay(400);
  moveTo(-2, 0); delay(400);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Test X Done");
}

void cmdTestY() {
  penUp();
  moveTo(0, 0);  delay(400);
  moveTo(0, 2);  delay(400);
  moveTo(0, -2); delay(400);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Test Y Done");
}

void cmdTestPen() {
  moveTo(0, 0);
  penDown(); delay(700);
  penUp();   delay(700);
  penDown(); delay(700);
  penUp();
  cmdHome();
  Serial.println("Test Pen Done");
}

// ================= SHAPES =================

void cmdSquare() {
  float h = 1.5f;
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

void cmdCircle() {
  float r  = 0.5f;
  float cx = 2.5f;
  float cy = 0.75f;
  int steps = 36;
  penUp();
  moveTo(cx + r, cy);
  penDown();
  for (int i = 1; i <= steps; i++) {
    float a = 2.0f * PI * i / steps;
    moveTo(cx + r * cos(a), cy + r * sin(a));
  }
  penUp();
  delay(300);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Circle Done");
}

void cmdTriangle() {
  float s  = 2.0f;
  float h  = s * sqrt(3.0f) / 2.0f;
  float cx = 2.0f;
  float p1x = cx + s/2.0f, p1y = -h/3.0f;
  float p2x = cx - s/2.0f, p2y = -h/3.0f;
  float p3x = cx,           p3y =  h*2.0f/3.0f;
  penUp();
  moveTo(p1x, p1y);
  penDown();
  moveTo(p2x, p2y);
  moveTo(p3x, p3y);
  moveTo(p1x, p1y);
  penUp();
  delay(300);
  moveTo(0, 0);
  cmdHome();
  Serial.println("Triangle Done");
}

void cmdMoon() {
  float r = 1.5f;
  int steps = 28;
  penUp();
  moveTo(r, 0);
  penDown();
  for (int i = 0; i <= steps; i++) {
    float a = -PI/2 + PI * i / steps;
    moveTo(r * cos(a), r * sin(a));
  }
  for (int i = steps; i >= 0; i--) {
    float a = -PI/2 + PI * i / steps;
    moveTo(0.6f + 1.0f * cos(a), 1.0f * sin(a));
  }
  penUp();
  moveTo(0, 0);
  cmdHome();
  Serial.println("Moon Done");
}

// ================= PYTHON TRAJECTORY =================

void cmdDrawTrajectory(uint8_t clientNum) {
  JsonArray wpts = gDoc["wpts"].as<JsonArray>();
  if (wpts.isNull() || wpts.size() == 0) {
    webSocket.sendTXT(clientNum, "error:no_wpts");
    return;
  }

  float prevS = HOME_SHOULDER;
  float prevE = HOME_ELBOW;
  bool  prevP = false;

  for (JsonVariant wp : wpts) {
    float toS      = constrain((float)wp[0], 0.0f, 180.0f);
    float toE      = constrain((float)wp[1], 0.0f, 180.0f);
    bool  wantDown = ((int)wp[2] == 1);

    for (int i = 1; i <= INTERP_STEPS; i++) {
      float t = (float)i / INTERP_STEPS;
      float s = prevS + (toS - prevS) * t;
      float e = prevE + (toE - prevE) * t;
      setServoRaw(CH_SHOULDER, s);
      float eActual = wantDown
        ? e
        : constrain(e + ELBOW_LIFT, LIM_ELBOW_MIN, LIM_ELBOW_MAX);
      setServoRaw(CH_ELBOW, eActual);
      delay(INTERP_DELAY_MS);
      webSocket.loop();
      server.handleClient();
    }

    if (wantDown != prevP) {
      delay(150);
      prevP = wantDown;
    }

    prevS = toS;
    prevE = toE;
  }

  penUp();
  delay(300);
  cmdHome();
  webSocket.sendTXT(clientNum, "done");
  Serial.println("Trajectory Done");
}

// ================= WEB PAGE =================

const char PAGE[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Drawing Arm</title>
<style>
:root{--bg:#0c0e13;--panel:#13161f;--border:#252a38;--accent:#4f9eff;--green:#34d399;--red:#f87171;--amber:#fbbf24;--text:#e2e8f0;--muted:#64748b}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:Arial,sans-serif;min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:20px 14px 32px;gap:14px}
.hdr{text-align:center}
.hdr h1{font-size:1.2rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--accent)}
.hdr .ver{font-size:.7rem;color:var(--muted);margin-top:4px}
.pill{display:flex;align-items:center;gap:7px;background:var(--panel);border:1px solid var(--border);border-radius:999px;padding:7px 15px;font-size:.8rem}
.dot{width:8px;height:8px;border-radius:50%;background:var(--red)}
.dot.ok{background:var(--green)}
.card{background:var(--panel);border:1px solid var(--border);border-radius:16px;padding:14px;width:100%;max-width:400px}
.lbl{font-size:.7rem;text-transform:uppercase;letter-spacing:.12em;color:var(--muted);margin-bottom:10px}
.g2{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.g3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px}
.s2{grid-column:1/-1}
button{background:transparent;border:1px solid var(--border);border-radius:10px;color:var(--text);font-family:inherit;font-size:.8rem;padding:13px 6px;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:4px}
button:hover{background:rgba(79,158,255,.08);border-color:var(--accent)}
button:active{transform:scale(.95)}
button:disabled{opacity:.35;pointer-events:none}
.ic{font-size:1.25rem}
.bh{border-color:var(--accent);color:var(--accent)}
.bc{border-color:var(--amber);color:var(--amber)}
#log{font-size:.75rem;color:var(--muted);line-height:1.65;max-height:95px;overflow-y:auto;background:var(--bg);border-radius:8px;padding:8px 10px}
#log span{display:block}
.ok{color:var(--green)!important}
.er{color:var(--red)!important}
.inf{color:var(--amber)!important}
</style>
</head>
<body>

<div class="hdr">
  <h1>Drawing Arm</h1>
  <div class="ver">ESP32 · PCA9685 · Wi-Fi Control</div>
</div>

<div class="pill">
  <div class="dot" id="dot"></div>
  <span id="st">Connecting…</span>
</div>

<div class="card">
  <div class="lbl">System</div>
  <div class="g2">
    <button class="bh s2" onclick="send('home')"><span class="ic">⌂</span>Home Position</button>
  </div>
</div>

<div class="card">
  <div class="lbl">Calibration</div>
  <div class="g3">
    <button class="bc" onclick="send('test_x')"><span class="ic">↕</span>Test X</button>
    <button class="bc" onclick="send('test_y')"><span class="ic">↔</span>Test Y</button>
    <button class="bc" onclick="send('test_pen')"><span class="ic">✎</span>Test Pen</button>
  </div>
</div>

<div class="card">
  <div class="lbl">Choose Design</div>
  <div class="g2">
    <button onclick="send('square')"><span class="ic">□</span>Square</button>
    <button onclick="send('circle')"><span class="ic">○</span>Circle</button>
    <button onclick="send('triangle')"><span class="ic">△</span>Triangle</button>
    <button onclick="send('moon')"><span class="ic">☽</span>Crescent</button>
  </div>
</div>

<div class="card">
  <div class="lbl">Log</div>
  <div id="log"><span class="ok">› Ready.</span></div>
</div>

<script>
let ws;
const dot=document.getElementById('dot');
const st=document.getElementById('st');
const log=document.getElementById('log');
const btns=document.querySelectorAll('button');

function addLog(m,c=''){
  const s=document.createElement('span');
  if(c)s.className=c;
  s.textContent='› '+m;
  log.appendChild(s);
  if(log.children.length>30)log.removeChild(log.firstChild);
  log.scrollTop=log.scrollHeight;
}

function busy(b){btns.forEach(btn=>btn.disabled=b);}

function connect(){
  ws=new WebSocket('ws://'+location.hostname+':81/');
  ws.onopen=()=>{
    dot.className='dot ok';
    st.textContent='Connected';
    addLog('Connected','ok');
    busy(false);
  };
  ws.onmessage=e=>{addLog('Done','ok');busy(false);};
  ws.onclose=()=>{
    dot.className='dot';
    st.textContent='Disconnected…';
    addLog('Lost connection','er');
    busy(true);
    setTimeout(connect,2000);
  };
  ws.onerror=()=>{addLog('WebSocket error','er');};
}

function send(cmd){
  if(!ws||ws.readyState!==1){addLog('Not connected','er');return;}
  busy(true);
  addLog('→ '+cmd,'inf');
  ws.send(cmd);
}

connect();
</script>
</body>
</html>
)rawliteral";

// ================= WEBSOCKET =================

void onWebSocketEvent(uint8_t num, WStype_t type, uint8_t* payload, size_t length) {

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

  if (length >= sizeof(gBuf)) {
    Serial.println("[WS] message too large");
    webSocket.sendTXT(num, "error:too_large");
    return;
  }

  memcpy(gBuf, payload, length);
  gBuf[length] = '\0';
  Serial.printf("[WS] %u bytes: %.80s\n", (unsigned)length, gBuf);

  // JSON from Python
  if (gBuf[0] == '{') {
    gDoc.clear();
    if (deserializeJson(gDoc, gBuf)) {
      webSocket.sendTXT(num, "error:json");
      return;
    }

    // trajectory command: {"cmd":"draw","wpts":[...]}
    const char* cmd = gDoc["cmd"] | "";
    if (strcmp(cmd, "draw") == 0) {
      cmdDrawTrajectory(num);
      return;
    }

    // shape command from Python: {"shape":"square","size":1.5}
    const char* shape = gDoc["shape"] | "";
    if      (strcmp(shape, "square")   == 0) { cmdSquare();   }
    else if (strcmp(shape, "circle")   == 0) { cmdCircle();   }
    else if (strcmp(shape, "triangle") == 0) { cmdTriangle(); }
    else if (strcmp(shape, "moon")     == 0) { cmdMoon();     }
    else if (strcmp(shape, "home")     == 0) { cmdHome();     }
    else {
      webSocket.sendTXT(num, "error:unknown_shape");
      return;
    }

    webSocket.sendTXT(num, "done");
    return;
  }

  // Plain text from web UI
  String msg(gBuf);
  if      (msg == "home")     cmdHome();
  else if (msg == "test_x")   cmdTestX();
  else if (msg == "test_y")   cmdTestY();
  else if (msg == "test_pen") cmdTestPen();
  else if (msg == "square")   cmdSquare();
  else if (msg == "circle")   cmdCircle();
  else if (msg == "triangle") cmdTriangle();
  else if (msg == "moon")     cmdMoon();

  webSocket.sendTXT(num, "done");
}

// ================= SETUP =================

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
  Serial.print  ("Open     : http://");
  Serial.println(WiFi.softAPIP());
  Serial.println("=================");

  server.on("/", []() { server.send_P(200, "text/html", PAGE); });
  server.begin();
  webSocket.begin();
  webSocket.onEvent(onWebSocketEvent);
  Serial.println("READY");
}

// ================= LOOP =================

void loop() {
  server.handleClient();
  webSocket.loop();
}