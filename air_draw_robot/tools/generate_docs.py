"""
tools/generate_docs.py
======================
Generates professional PowerPoint and Word documentation
for the AirDraw Robot project.

Run:
    python tools/generate_docs.py
Output:
    docs/AirDraw_Robot_Presentation.pptx
    docs/AirDraw_Robot_Documentation.docx
"""

import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
from docx import Document
from docx.shared import Inches as DInches, Pt as DPt, RGBColor as DRGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import datetime

os.makedirs("docs", exist_ok=True)

# ── Color palette ──────────────────────────────────────────────────────────────
DARK_BG    = RGBColor(0x0C, 0x0E, 0x13)
ACCENT     = RGBColor(0x4F, 0x9E, 0xFF)
GREEN      = RGBColor(0x34, 0xD3, 0x99)
AMBER      = RGBColor(0xFB, 0xBF, 0x24)
TEXT_LIGHT = RGBColor(0xE2, 0xE8, 0xF0)
MUTED      = RGBColor(0x64, 0x74, 0x8B)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
PANEL      = RGBColor(0x13, 0x16, 0x1F)

# ══════════════════════════════════════════════════════════════════════════════
#  POWERPOINT
# ══════════════════════════════════════════════════════════════════════════════

def set_bg(slide, color: RGBColor):
    from pptx.oxml.ns import qn as pqn
    from lxml import etree
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color

def add_text_box(slide, text, left, top, width, height,
                 font_size=18, bold=False, color=TEXT_LIGHT,
                 align=PP_ALIGN.LEFT, italic=False):
    txBox = slide.shapes.add_textbox(
        Inches(left), Inches(top), Inches(width), Inches(height))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return txBox

def add_rect(slide, left, top, width, height, fill_color, line_color=None):
    from pptx.util import Inches
    shape = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE
        Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if line_color:
        shape.line.color.rgb = line_color
        shape.line.width = Pt(1)
    else:
        shape.line.fill.background()
    return shape

def add_card(slide, left, top, width, height, title, body_lines,
             title_color=ACCENT, border_color=RGBColor(0x25, 0x2A, 0x38)):
    add_rect(slide, left, top, width, height, PANEL, border_color)
    add_text_box(slide, title, left+0.12, top+0.1, width-0.2, 0.35,
                 font_size=11, bold=True, color=title_color)
    y = top + 0.42
    for line in body_lines:
        add_text_box(slide, line, left+0.12, y, width-0.2, 0.28,
                     font_size=9, color=TEXT_LIGHT)
        y += 0.27

def make_pptx():
    prs = Presentation()
    prs.slide_width  = Inches(13.33)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # ── Slide 1: Title ─────────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)

    # Accent line top
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)

    # Title
    add_text_box(s, "AirDraw Robot", 1.5, 1.8, 10, 1.2,
                 font_size=54, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_text_box(s, "Computer Vision  ·  ESP32  ·  Robotic Arm  ·  Real-Time Drawing",
                 1.5, 3.1, 10, 0.5, font_size=16, color=MUTED, align=PP_ALIGN.CENTER)
    add_text_box(s, "Draw a shape in the air → robot draws it on paper",
                 1.5, 3.75, 10, 0.5, font_size=20, italic=True,
                 color=ACCENT, align=PP_ALIGN.CENTER)

    # Tag pills
    tags = ["Python", "OpenCV", "MediaPipe", "WebSocket", "Arduino C++"]
    x = 2.6
    for tag in tags:
        add_rect(s, x, 4.7, 1.5, 0.38, RGBColor(0x1E, 0x24, 0x33),
                 RGBColor(0x4F, 0x9E, 0xFF))
        add_text_box(s, tag, x, 4.72, 1.5, 0.35,
                     font_size=10, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)
        x += 1.65

    add_rect(s, 0, 7.44, 13.33, 0.06, ACCENT)
    add_text_box(s, f"2025  ·  Robotics Project", 0, 7.1, 13.33, 0.3,
                 font_size=9, color=MUTED, align=PP_ALIGN.CENTER)

    # ── Slide 2: Project Overview ──────────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Project Overview", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 2.0, 0.04, ACCENT)

    cards = [
        (0.3,  1.0, 3.8, 5.5, "🎯  Objective",
         ["The AirDraw Robot lets a user draw a shape",
          "in the air using their index finger in front",
          "of a camera. The system automatically:",
          "",
          "  • Detects the hand in real time",
          "  • Classifies what shape was drawn",
          "  • Sends the shape to the robot arm",
          "  • The arm draws it physically on paper"]),
        (4.3,  1.0, 3.8, 5.5, "🔧  Hardware",
         ["  • ESP32 microcontroller (Wi-Fi)",
          "  • PCA9685  16-ch PWM driver (I2C)",
          "  • 5 servo motors:",
          "      – Base rotation",
          "      – Shoulder joint",
          "      – Elbow joint",
          "      – Wrist joint",
          "      – Pen lift mechanism",
          "  • USB webcam (1280×720)"]),
        (8.3,  1.0, 4.6, 5.5, "💻  Software Stack",
         ["  Python (PC side):",
          "      – OpenCV  → camera & contours",
          "      – MediaPipe → hand landmarks",
          "      – websockets → Wi-Fi comms",
          "      – numpy  → mask processing",
          "",
          "  Arduino C++ (ESP32):",
          "      – WebSocketsServer",
          "      – ArduinoJson",
          "      – Adafruit PWM Servo Driver"]),
    ]
    for lft, tp, w, h, title, lines in cards:
        add_card(s, lft, tp, w, h, title, lines)

    # ── Slide 3: System Architecture ──────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "System Architecture", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 2.5, 0.04, ACCENT)

    # Two-layer architecture diagram
    add_text_box(s, "PC LAYER  (Python)", 0.3, 1.0, 6.0, 0.35,
                 font_size=12, bold=True, color=ACCENT)
    add_text_box(s, "ROBOT LAYER  (ESP32 + Servos)", 6.8, 1.0, 6.0, 0.35,
                 font_size=12, bold=True, color=GREEN)

    # PC layer boxes
    pc_modules = [
        ("Camera\n(OpenCV)", 0.3, 1.5),
        ("Hand Tracker\n(MediaPipe)", 2.0, 1.5),
        ("Drawing\nCanvas", 3.7, 1.5),
        ("Shape\nClassifier", 0.3, 3.2),
        ("WebSocket\nClient", 3.7, 3.2),
    ]
    for label, lx, ly in pc_modules:
        add_rect(s, lx, ly, 1.5, 1.0, RGBColor(0x1A, 0x22, 0x35),
                 RGBColor(0x4F, 0x9E, 0xFF))
        add_text_box(s, label, lx, ly+0.22, 1.5, 0.6,
                     font_size=9, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)

    # Robot layer boxes
    robot_modules = [
        ("ESP32\nWebSocket Server", 7.0, 1.5),
        ("JSON\nParser", 9.0, 1.5),
        ("Shape\nFunctions", 11.0, 1.5),
        ("PCA9685\nPWM Driver", 7.0, 3.2),
        ("5 × Servo\nMotors", 9.0, 3.2),
        ("Pen on\nPaper", 11.0, 3.2),
    ]
    for label, lx, ly in robot_modules:
        add_rect(s, lx, ly, 1.7, 1.0, RGBColor(0x12, 0x2A, 0x1E),
                 RGBColor(0x34, 0xD3, 0x99))
        add_text_box(s, label, lx, ly+0.22, 1.7, 0.6,
                     font_size=9, bold=True, color=GREEN, align=PP_ALIGN.CENTER)

    # WiFi bridge label
    add_rect(s, 5.5, 2.3, 1.5, 0.55, RGBColor(0x2A, 0x1A, 0x00),
             AMBER)
    add_text_box(s, "Wi-Fi\nWebSocket", 5.5, 2.3, 1.5, 0.55,
                 font_size=9, bold=True, color=AMBER, align=PP_ALIGN.CENTER)

    # Flow description
    add_text_box(s,
        "Data flow:  Camera frame  →  Hand landmarks  →  Fingertip trace  →  "
        "Binary mask  →  Contour analysis  →  Shape name + dims  →  "
        "Wi-Fi JSON  →  ESP32  →  Servo angles  →  Physical drawing",
        0.3, 4.5, 12.5, 0.8, font_size=10, color=MUTED)

    # ── Slide 4: Project Flow ──────────────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Project Flow — Step by Step", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 3.0, 0.04, ACCENT)

    steps = [
        ("1", "Camera Capture",
         "OpenCV reads 1280×720 frames at 30 FPS.\nFrame is flipped horizontally (mirror mode)."),
        ("2", "Hand Detection",
         "MediaPipe Hands detects 21 landmarks.\nIndex fingertip (landmark 8) position extracted."),
        ("3", "Gesture Recognition",
         "Drawing pose: index up, others curled.\nFist pose triggers shape classification."),
        ("4", "Canvas Painting",
         "Fingertip trace stored as white pixels\non a black mask (same size as camera frame)."),
        ("5", "Shape Classification",
         "Morphological close → largest contour.\nPolygon approx → vertex count → shape name."),
        ("6", "Wi-Fi Transmission",
         'JSON sent over WebSocket port 81:\n{"shape":"square","size":1.5}'),
        ("7", "ESP32 Execution",
         "Firmware parses JSON, calls shape function.\nServos move via PCA9685 I2C driver."),
        ("8", "Physical Drawing",
         "Arm executes smooth interpolated motion.\nElbow lifts for pen up, lowers for pen down."),
    ]

    cols = [(0.2, 0.9), (3.4, 0.9), (6.6, 0.9), (9.8, 0.9),
            (0.2, 3.6), (3.4, 3.6), (6.6, 3.6), (9.8, 3.6)]

    for idx, (num, title, desc) in enumerate(steps):
        lx, ly = cols[idx]
        add_rect(s, lx, ly, 3.0, 2.4, PANEL, RGBColor(0x25, 0x2A, 0x38))
        # Number badge
        add_rect(s, lx+0.1, ly+0.1, 0.38, 0.38, ACCENT)
        add_text_box(s, num, lx+0.1, ly+0.08, 0.38, 0.38,
                     font_size=12, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        add_text_box(s, title, lx+0.55, ly+0.12, 2.35, 0.35,
                     font_size=11, bold=True, color=ACCENT)
        add_text_box(s, desc, lx+0.12, ly+0.58, 2.75, 1.6,
                     font_size=8.5, color=TEXT_LIGHT)

    # ── Slide 5: Communication Protocol ───────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Communication Protocol", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 2.8, 0.04, ACCENT)

    # Protocol description
    add_text_box(s, "Transport:  WebSocket (ws://)  ·  Port 81  ·  ESP32 Access Point  ·  SSID: RobotArm  ·  IP: 192.168.4.1",
                 0.4, 0.85, 12.5, 0.35, font_size=10, color=MUTED)

    # JSON examples
    json_examples = [
        ("Square", '{"shape": "square",   "size": 1.5}',
         "size = half-width in cm"),
        ("Circle", '{"shape": "circle",   "r": 0.5, "cx": 2.5, "cy": 0.75}',
         "r = radius, cx/cy = center offset"),
        ("Triangle", '{"shape": "triangle", "size": 2.0}',
         "size = side length in cm"),
        ("Moon", '{"shape": "moon",     "r": 1.5}',
         "r = outer arc radius"),
        ("Home", '"home"',
         "Plain text — return arm to rest position"),
    ]

    y = 1.35
    for shape, json_str, note in json_examples:
        add_rect(s, 0.4, y, 2.0, 0.55, RGBColor(0x1A, 0x22, 0x35),
                 RGBColor(0x4F, 0x9E, 0xFF))
        add_text_box(s, shape, 0.4, y+0.1, 2.0, 0.35,
                     font_size=11, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)
        add_rect(s, 2.55, y, 7.5, 0.55, RGBColor(0x08, 0x0A, 0x0F),
                 RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, json_str, 2.65, y+0.1, 7.3, 0.35,
                     font_size=10, bold=True, color=GREEN)
        add_text_box(s, note, 10.2, y+0.1, 3.0, 0.35,
                     font_size=9, color=MUTED)
        y += 0.75

    # Response
    add_text_box(s, "ESP32 Response:", 0.4, y+0.1, 3.0, 0.35,
                 font_size=11, bold=True, color=TEXT_LIGHT)
    responses = [
        ('"ready"', "Sent on client connect",         GREEN),
        ('"done"',  "Sent after shape is finished",    GREEN),
        ('"busy"',  "Sent if arm is already drawing",  AMBER),
        ('"error:unknown_shape"', "Unknown shape name", RGBColor(0xF8, 0x71, 0x71)),
    ]
    rx = 0.4
    for resp, desc, color in responses:
        add_rect(s, rx, y+0.55, 2.9, 0.55, PANEL, RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, resp, rx+0.1, y+0.6, 2.7, 0.25,
                     font_size=10, bold=True, color=color)
        add_text_box(s, desc, rx+0.1, y+0.85, 2.7, 0.2,
                     font_size=7.5, color=MUTED)
        rx += 3.15

    # ── Slide 6: Shape Classification ─────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Shape Classification Algorithm", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 3.5, 0.04, ACCENT)

    pipeline = [
        ("Step 1", "Morphological Close",
         "Kernel 25×25, 2 iterations\nFills gaps from finger lifting between frames"),
        ("Step 2", "Dilate",
         "Kernel 15×15, 2 iterations\nThickens the stroke for solid contour detection"),
        ("Step 3", "Find Contours",
         "RETR_EXTERNAL mode\nFinds outermost boundary, ignores internal holes"),
        ("Step 4", "Largest Contour",
         "Area filter: minimum 2000 px²\nDiscards noise and accidental small marks"),
        ("Step 5", "Polygon Approximation",
         "Douglas-Peucker, ε = 4% of perimeter\nReduces contour to key vertices"),
        ("Step 6", "Classify by Vertices",
         "3 → triangle  |  4 → square\n5+ → circularity test → circle or square"),
    ]

    add_text_box(s, "Circularity formula:   C = (4π × Area) / Perimeter²",
                 3.5, 0.9, 9.5, 0.35, font_size=10, italic=True, color=AMBER)
    add_text_box(s, "C ≥ 0.60 → circle  |  C < 0.60 and vertices ≤ 7 → square",
                 3.5, 1.25, 9.5, 0.35, font_size=9, color=MUTED)

    for i, (step, title, desc) in enumerate(pipeline):
        col = i % 3
        row = i // 3
        lx = 0.3 + col * 4.3
        ly = 1.85 + row * 2.3
        add_rect(s, lx, ly, 4.0, 2.0, PANEL, RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, step, lx+0.1, ly+0.1, 1.2, 0.3,
                     font_size=8, color=MUTED)
        add_text_box(s, title, lx+0.1, ly+0.35, 3.8, 0.35,
                     font_size=11, bold=True, color=ACCENT)
        add_text_box(s, desc, lx+0.1, ly+0.72, 3.8, 1.1,
                     font_size=9, color=TEXT_LIGHT)

    # ── Slide 7: ESP32 Firmware ────────────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "ESP32 Firmware", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 2.0, 0.04, ACCENT)

    add_card(s, 0.3, 1.0, 4.0, 6.0, "Servo Channels (PCA9685)",
             ["CH 0 — Base rotation",
              "CH 1 — Shoulder joint",
              "CH 2 — Elbow (+ pen lift)",
              "CH 3 — Wrist orientation",
              "CH 4 — Pen axis",
              "",
              "PWM frequency: 50 Hz",
              "Pulse range: 150 – 600",
              "Angle map: 0° – 180°"])

    add_card(s, 4.5, 1.0, 4.2, 6.0, "Motion System",
             ["Smooth interpolation:",
              "  20 steps per move segment",
              "  20 ms delay between steps",
              "  Linear lerp on each servo",
              "",
              "Pen control:",
              "  Pen UP  → elbow − 5°",
              "  Pen DOWN → elbow home",
              "  200 ms settle delay",
              "",
              "webSocket.loop() called",
              "every step to keep link alive"])

    add_card(s, 8.9, 1.0, 4.1, 6.0, "Firmware Flow",
             ["1. Boot → cmdHome() → all servos",
              "   to safe home position",
              "2. Start WiFi AP: RobotArm",
              "3. WebSocket listen on port 81",
              "4. On connect → send 'ready'",
              "5. Receive JSON → parse shape",
              "6. Call shape function with dims",
              "7. Execute: penUp → move →",
              "   penDown → draw → penUp",
              "8. cmdHome() → send 'done'"])

    # ── Slide 8: Hardware Connections ─────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Hardware Connections", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 2.5, 0.04, ACCENT)

    # I2C table
    add_text_box(s, "ESP32  →  PCA9685  (I2C)", 0.4, 0.95, 5.0, 0.35,
                 font_size=13, bold=True, color=GREEN)
    i2c_rows = [
        ("ESP32 GPIO 21", "SDA", "PCA9685 SDA"),
        ("ESP32 GPIO 22", "SCL", "PCA9685 SCL"),
        ("ESP32 3.3V",    "VCC", "PCA9685 VCC"),
        ("ESP32 GND",     "GND", "PCA9685 GND"),
        ("External 5V",   "V+",  "PCA9685 V+  (servo power)"),
    ]
    y = 1.4
    for a, mid, b in i2c_rows:
        add_rect(s, 0.4, y, 2.2, 0.38, RGBColor(0x10, 0x14, 0x1C),
                 RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, a, 0.42, y+0.07, 2.16, 0.28, font_size=8.5, color=TEXT_LIGHT)
        add_rect(s, 2.7, y, 0.9, 0.38, RGBColor(0x1A, 0x28, 0x1A),
                 RGBColor(0x34, 0xD3, 0x99))
        add_text_box(s, mid, 2.72, y+0.07, 0.86, 0.28,
                     font_size=8.5, bold=True, color=GREEN, align=PP_ALIGN.CENTER)
        add_rect(s, 3.7, y, 2.7, 0.38, RGBColor(0x10, 0x14, 0x1C),
                 RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, b, 3.72, y+0.07, 2.66, 0.28, font_size=8.5, color=TEXT_LIGHT)
        y += 0.44

    # Servo table
    add_text_box(s, "PCA9685  →  Servo Motors", 6.8, 0.95, 5.0, 0.35,
                 font_size=13, bold=True, color=AMBER)
    servo_rows = [
        ("CH 0", "Base",     "Horizontal rotation of full arm"),
        ("CH 1", "Shoulder", "First link elevation angle"),
        ("CH 2", "Elbow",    "Second link + pen lift"),
        ("CH 3", "Wrist",    "Y-axis drawing motion"),
        ("CH 4", "Pen",      "X-axis drawing motion"),
    ]
    y = 1.4
    for ch, name, desc in servo_rows:
        add_rect(s, 6.8, y, 0.65, 0.38, ACCENT)
        add_text_box(s, ch, 6.8, y+0.07, 0.65, 0.28,
                     font_size=8.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        add_rect(s, 7.55, y, 1.2, 0.38, RGBColor(0x1A, 0x22, 0x35),
                 RGBColor(0x4F, 0x9E, 0xFF))
        add_text_box(s, name, 7.57, y+0.07, 1.16, 0.28,
                     font_size=8.5, bold=True, color=ACCENT)
        add_rect(s, 8.85, y, 4.1, 0.38, RGBColor(0x10, 0x14, 0x1C),
                 RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, desc, 8.87, y+0.07, 4.06, 0.28, font_size=8.5, color=TEXT_LIGHT)
        y += 0.44

    # Home angles
    add_text_box(s, "Home Angles (default calibration)", 0.4, 4.1, 12.5, 0.35,
                 font_size=13, bold=True, color=ACCENT)
    home_vals = [
        ("BASE", "30°"), ("SHOULDER", "85°"), ("ELBOW", "80°"),
        ("WRIST", "60°"), ("PEN", "0°")
    ]
    hx = 0.4
    for name, val in home_vals:
        add_rect(s, hx, 4.55, 2.3, 0.65, PANEL, RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, name, hx, 4.58, 2.3, 0.28,
                     font_size=9, color=MUTED, align=PP_ALIGN.CENTER)
        add_text_box(s, val, hx, 4.83, 2.3, 0.3,
                     font_size=16, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)
        hx += 2.45

    # ── Slide 9: Gesture Control ───────────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Gesture & Keyboard Controls", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 3.2, 0.04, ACCENT)

    gestures = [
        ("☝️", "Drawing Pose",
         "Index finger extended,\nall others curled.\nTracks fingertip on canvas."),
        ("✊", "Fist Pose",
         "All fingers curled.\nTriggers shape classification\nand sends to robot."),
        ("🖐️", "Open Hand",
         "3+ fingers extended.\nPauses drawing — useful\nto reposition hand."),
    ]
    gx = 0.5
    for emoji, name, desc in gestures:
        add_rect(s, gx, 1.0, 3.6, 3.5, PANEL, RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, emoji, gx, 1.1, 3.6, 0.8,
                     font_size=36, align=PP_ALIGN.CENTER)
        add_text_box(s, name, gx, 2.0, 3.6, 0.4,
                     font_size=14, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)
        add_text_box(s, desc, gx+0.2, 2.5, 3.2, 1.8,
                     font_size=10, color=TEXT_LIGHT, align=PP_ALIGN.CENTER)
        gx += 3.85

    add_text_box(s, "Keyboard Shortcuts", 0.4, 4.7, 5.0, 0.4,
                 font_size=14, bold=True, color=AMBER)
    keys = [
        ("D",     "Toggle draw mode on / off"),
        ("SPACE", "Classify drawing and send to robot"),
        ("C",     "Clear the drawing canvas"),
        ("H",     "Send arm to home position"),
        ("Q / ESC", "Quit application"),
    ]
    ky = 5.2
    kx = 0.4
    for k, desc in keys:
        add_rect(s, kx, ky, 1.1, 0.38, ACCENT)
        add_text_box(s, k, kx, ky+0.07, 1.1, 0.28,
                     font_size=10, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        add_text_box(s, desc, kx+1.2, ky+0.07, 4.5, 0.28,
                     font_size=10, color=TEXT_LIGHT)
        ky += 0.44

    # ── Slide 10: Results & Summary ────────────────────────────────────────────
    s = prs.slides.add_slide(blank_layout)
    set_bg(s, DARK_BG)
    add_rect(s, 0, 0, 13.33, 0.06, ACCENT)
    add_text_box(s, "Results & Summary", 0.4, 0.15, 12, 0.55,
                 font_size=26, bold=True, color=WHITE)
    add_rect(s, 0.4, 0.72, 2.5, 0.04, ACCENT)

    metrics = [
        ("4 Shapes", "Square · Circle\nTriangle · Moon", ACCENT),
        ("30 FPS", "Real-time camera\nprocessing", GREEN),
        ("20 ms", "Inter-step delay\nsmooth motion", AMBER),
        ("< 1 s", "Classify + send\nlatency", GREEN),
    ]
    mx = 0.5
    for val, label, color in metrics:
        add_rect(s, mx, 1.0, 2.8, 1.6, PANEL, RGBColor(0x25, 0x2A, 0x38))
        add_text_box(s, val, mx, 1.1, 2.8, 0.7,
                     font_size=28, bold=True, color=color, align=PP_ALIGN.CENTER)
        add_text_box(s, label, mx, 1.75, 2.8, 0.7,
                     font_size=9, color=MUTED, align=PP_ALIGN.CENTER)
        mx += 3.05

    add_card(s, 0.3, 2.8, 5.9, 3.8, "✅  Achieved",
             ["• Real-time hand tracking at 30 FPS",
              "• Gesture-based drawing (no physical contact)",
              "• Automatic shape classification (3 types + moon)",
              "• Wi-Fi WebSocket communication PC → ESP32",
              "• Smooth servo interpolation (20 steps/move)",
              "• Safety: pen lifts between strokes",
              "• Auto-reconnect on Wi-Fi drop"])

    add_card(s, 6.5, 2.8, 6.5, 3.8, "🚀  Future Improvements",
             ["• Add more shapes (star, heart, letters)",
              "• Handwriting recognition (free-draw mode)",
              "• Calibration UI via web browser",
              "• Multiple arm speed profiles (slow/fast)",
              "• Battery-powered portable mode",
              "• Offline gesture training with custom dataset",
              "• Mobile app control interface"])

    prs.save("docs/AirDraw_Robot_Presentation.pptx")
    print("✓  Saved: docs/AirDraw_Robot_Presentation.pptx")


# ══════════════════════════════════════════════════════════════════════════════
#  WORD DOCUMENT
# ══════════════════════════════════════════════════════════════════════════════

def set_doc_style(doc):
    from docx.oxml.ns import qn
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = DPt(11)

def add_heading(doc, text, level=1, color=(0x4F, 0x9E, 0xFF)):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = DRGBColor(*color)
    return h

def add_para(doc, text, bold=False, color=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    if color:
        run.font.color.rgb = DRGBColor(*color)
    return p

def add_table_row(table, cells, bold_first=True):
    row = table.add_row()
    for i, (cell, text) in enumerate(zip(row.cells, cells)):
        cell.text = text
        if bold_first and i == 0:
            for p in cell.paragraphs:
                for r in p.runs:
                    r.bold = True
    return row

def shade_cell(cell, hex_color="1A2235"):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)

def make_docx():
    doc = Document()
    set_doc_style(doc)

    # Page margins
    for section in doc.sections:
        section.top_margin    = DInches(0.8)
        section.bottom_margin = DInches(0.8)
        section.left_margin   = DInches(1.0)
        section.right_margin  = DInches(1.0)

    # ── Title ──────────────────────────────────────────────────────────────────
    title = doc.add_heading('AirDraw Robot', 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.size = DPt(28)
        run.font.color.rgb = DRGBColor(0x4F, 0x9E, 0xFF)

    sub = doc.add_paragraph('Technical Documentation')
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in sub.runs:
        run.font.size = DPt(14)
        run.font.color.rgb = DRGBColor(0x64, 0x74, 0x8B)

    date_p = doc.add_paragraph(f'Generated: {datetime.date.today().strftime("%B %d, %Y")}')
    date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in date_p.runs:
        run.font.size = DPt(10)
        run.font.color.rgb = DRGBColor(0x64, 0x74, 0x8B)

    doc.add_paragraph()

    # ── 1. Project Overview ────────────────────────────────────────────────────
    add_heading(doc, '1. Project Overview', 1)
    add_para(doc,
        'AirDraw Robot is a robotic arm system that draws shapes on paper based on '
        'real-time hand gesture recognition. The user draws a shape in the air using '
        'their index finger in front of a webcam. The computer vision system '
        'classifies the drawn shape and sends a command to the ESP32-controlled '
        'robotic arm, which physically draws the recognized shape on paper.')

    doc.add_paragraph()
    add_heading(doc, '1.1  Objective', 2, color=(0x34, 0xD3, 0x99))
    for item in [
        'Enable gesture-based, touchless shape drawing',
        'Demonstrate real-time computer vision with a physical robot',
        'Integrate Python (PC) and Arduino C++ (ESP32) over Wi-Fi',
        'Produce geometrically accurate drawings via servo interpolation',
    ]:
        doc.add_paragraph(item, style='List Bullet')

    # ── 2. System Architecture ─────────────────────────────────────────────────
    add_heading(doc, '2. System Architecture', 1)
    add_para(doc, 'The system is divided into two layers that communicate over Wi-Fi WebSocket:')
    doc.add_paragraph()

    add_heading(doc, '2.1  PC Layer (Python)', 2, color=(0x34, 0xD3, 0x99))
    pc_components = [
        ('Camera Module', 'OpenCV VideoCapture at 1280×720, 30 FPS. Frames are horizontally flipped for mirror mode.'),
        ('Hand Tracker', 'MediaPipe Hands detects 21 3D landmarks per hand. Extracts index fingertip (landmark 8) and classifies gesture as drawing / fist / open / none.'),
        ('Drawing Canvas', 'A binary mask (same size as the camera frame) accumulates the finger trace as white pixels on a black background. The stroke is 18 pixels wide.'),
        ('Shape Classifier', 'OpenCV contour analysis pipeline: morphological close → dilate → largest contour → polygon approximation → vertex count → circularity test.'),
        ('WebSocket Client', 'Thread-safe async client using the websockets library. Sends JSON commands and listens for "done" response. Safety timeout resets robot_busy after 60 seconds of silence.'),
    ]
    table = doc.add_table(rows=1, cols=2)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Component'
    hdr_cells[1].text = 'Description'
    for cell in hdr_cells:
        shade_cell(cell, '1A2235')
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0x4F, 0x9E, 0xFF)
    for name, desc in pc_components:
        row = table.add_row()
        row.cells[0].text = name
        row.cells[1].text = desc
        for p in row.cells[0].paragraphs:
            for r in p.runs:
                r.bold = True

    doc.add_paragraph()
    add_heading(doc, '2.2  Robot Layer (ESP32 + Hardware)', 2, color=(0x34, 0xD3, 0x99))
    robot_components = [
        ('ESP32 Microcontroller', 'Hosts a Wi-Fi Access Point (SSID: RobotArm, Password: 12345678). Runs a WebSocket server on port 81. Parses incoming JSON and executes servo commands.'),
        ('PCA9685 PWM Driver', '16-channel I2C PWM driver. Connected on GPIO 21 (SDA) and GPIO 22 (SCL). Drives all 5 servo motors at 50 Hz. Pulse range: 150–600 (maps to 0°–180°).'),
        ('Servo Motors (×5)', 'CH0=Base, CH1=Shoulder, CH2=Elbow, CH3=Wrist, CH4=Pen. Smooth interpolation: 20 steps per segment, 20 ms per step.'),
        ('Pen Mechanism', 'Elbow servo provides pen lift (+5° for pen up, 0° for pen down). 200 ms settle delay after each pen state change.'),
    ]
    table2 = doc.add_table(rows=1, cols=2)
    table2.style = 'Table Grid'
    table2.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr2 = table2.rows[0].cells
    hdr2[0].text = 'Component'
    hdr2[1].text = 'Description'
    for cell in hdr2:
        shade_cell(cell, '122A1E')
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0x34, 0xD3, 0x99)
    for name, desc in robot_components:
        row = table2.add_row()
        row.cells[0].text = name
        row.cells[1].text = desc
        for p in row.cells[0].paragraphs:
            for r in p.runs:
                r.bold = True

    # ── 3. Project Flow ────────────────────────────────────────────────────────
    doc.add_paragraph()
    add_heading(doc, '3. Project Flow', 1)
    flow_steps = [
        ('Step 1 — Camera Capture',
         'OpenCV reads frames from the webcam at 30 FPS (1280×720). Each frame is horizontally flipped to create a natural mirror effect for the user.'),
        ('Step 2 — Hand Detection',
         'MediaPipe Hands processes each RGB frame and outputs 21 3D landmarks per detected hand. The index fingertip (landmark 8) pixel coordinates are extracted each frame.'),
        ('Step 3 — Gesture Recognition',
         'Each finger is classified as extended or curled by comparing the distance from the wrist to the fingertip vs. the distance from the wrist to the MCP knuckle (5% margin). Gestures: drawing (index only up), fist (all curled), open (3+ extended).'),
        ('Step 4 — Canvas Painting',
         'When in draw mode and the gesture is "drawing", the fingertip position is recorded each frame. A thick line (18 px) is drawn between consecutive positions on the binary mask.'),
        ('Step 5 — Trigger Classification',
         'Classification is triggered by pressing SPACE or making a fist gesture (leading edge only, to prevent re-triggering).'),
        ('Step 6 — Shape Classification',
         'The binary mask is processed: morphological close fills frame-gap holes, dilate solidifies the stroke, findContours extracts the boundary, approxPolyDP reduces to vertices. Vertex count and circularity determine the shape.'),
        ('Step 7 — Wi-Fi Transmission',
         'The WebSocket client sends a JSON message to the ESP32: {"shape": "square", "size": 1.5}. The robot_busy flag is set. The canvas is cleared.'),
        ('Step 8 — ESP32 Execution',
         'The ESP32 firmware parses the JSON, reads the shape name and dimensions, calls the matching shape function (cmdSquare, cmdCircle, etc.). Servos move in 20-step interpolated segments.'),
        ('Step 9 — Physical Drawing',
         'The arm moves to each path point with the pen down. At the end, the pen lifts and the arm returns to home position.'),
        ('Step 10 — Completion Signal',
         'ESP32 sends "done" over WebSocket. Python receives it, clears robot_busy, and the system is ready for the next gesture.'),
    ]
    for step_title, step_desc in flow_steps:
        add_para(doc, step_title, bold=True, color=(0x4F, 0x9E, 0xFF))
        add_para(doc, step_desc)
        doc.add_paragraph()

    # ── 4. Communication Protocol ──────────────────────────────────────────────
    add_heading(doc, '4. Communication Protocol', 1)
    add_para(doc, 'Transport: WebSocket (ws://)  |  Port: 81  |  IP: 192.168.4.1')
    doc.add_paragraph()

    add_heading(doc, '4.1  Python → ESP32 (Commands)', 2, color=(0x34, 0xD3, 0x99))
    cmd_table = doc.add_table(rows=1, cols=3)
    cmd_table.style = 'Table Grid'
    hdr3 = cmd_table.rows[0].cells
    for i, h in enumerate(['Shape', 'JSON Message', 'Parameters']):
        hdr3[i].text = h
        shade_cell(hdr3[i], '1A2235')
        for p in hdr3[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0x4F, 0x9E, 0xFF)
    commands = [
        ('Square',   '{"shape": "square", "size": 1.5}',      'size = half-width in arm units'),
        ('Circle',   '{"shape": "circle", "r": 0.5, "cx": 2.5, "cy": 0.75}', 'r = radius, cx/cy = center'),
        ('Triangle', '{"shape": "triangle", "size": 2.0}',    'size = side length'),
        ('Moon',     '{"shape": "moon", "r": 1.5}',           'r = outer arc radius'),
        ('Home',     '"home"',                                  'Plain text — return to rest'),
    ]
    for shape, msg, params in commands:
        row = cmd_table.add_row()
        row.cells[0].text = shape
        row.cells[1].text = msg
        row.cells[2].text = params

    doc.add_paragraph()
    add_heading(doc, '4.2  ESP32 → Python (Responses)', 2, color=(0x34, 0xD3, 0x99))
    resp_table = doc.add_table(rows=1, cols=2)
    resp_table.style = 'Table Grid'
    hdr4 = resp_table.rows[0].cells
    for i, h in enumerate(['Response', 'Meaning']):
        hdr4[i].text = h
        shade_cell(hdr4[i], '1A2235')
        for p in hdr4[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0x4F, 0x9E, 0xFF)
    responses = [
        ('"ready"', 'Sent immediately when a client connects'),
        ('"done"',  'Sent after shape drawing completes — clears robot_busy'),
        ('"busy"',  'Rejected — arm is already executing a command'),
        ('"error:json"',          'Could not parse received JSON'),
        ('"error:unknown_shape"', 'Shape name not recognised by firmware'),
        ('"error:too_large"',     'Message exceeded 4096-byte buffer'),
    ]
    for resp, meaning in responses:
        row = resp_table.add_row()
        row.cells[0].text = resp
        row.cells[1].text = meaning

    # ── 5. Shape Classification Algorithm ─────────────────────────────────────
    doc.add_paragraph()
    add_heading(doc, '5. Shape Classification Algorithm', 1)
    algo_steps = [
        ('Morphological Close', 'Kernel 25×25, 2 iterations. Fills the gaps left by finger lifting between camera frames during drawing.'),
        ('Dilation', 'Kernel 15×15, 2 iterations. Thickens the stroke to produce a solid, well-defined region for contour detection.'),
        ('Contour Detection', 'cv2.findContours with RETR_EXTERNAL. Finds the outermost boundary of the drawn shape, ignoring internal holes.'),
        ('Area Filter', 'Contours smaller than 2000 pixels² are rejected as noise or accidental marks.'),
        ('Polygon Approximation', 'Douglas-Peucker algorithm with ε = 4% of perimeter. Simplifies the contour to its essential vertices.'),
        ('Classification', '3 vertices → triangle. 4 vertices → square. 5+ vertices → circularity test: C = (4π × Area) / Perimeter². C ≥ 0.60 → circle. C < 0.60 and n ≤ 7 → square. Otherwise → circle.'),
    ]
    for name, desc in algo_steps:
        add_para(doc, name, bold=True, color=(0x4F, 0x9E, 0xFF))
        add_para(doc, desc)
        doc.add_paragraph()

    # ── 6. Servo & Motion System ───────────────────────────────────────────────
    add_heading(doc, '6. Servo & Motion System', 1)

    add_heading(doc, '6.1  Servo Channel Mapping', 2, color=(0x34, 0xD3, 0x99))
    servo_table = doc.add_table(rows=1, cols=4)
    servo_table.style = 'Table Grid'
    hdr5 = servo_table.rows[0].cells
    for i, h in enumerate(['Channel', 'Joint', 'Home Angle', 'Function']):
        hdr5[i].text = h
        shade_cell(hdr5[i], '1A2235')
        for p in hdr5[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0x4F, 0x9E, 0xFF)
    servos = [
        ('CH 0', 'Base',     '30°',  'Rotates the entire arm horizontally'),
        ('CH 1', 'Shoulder', '85°',  'Controls first-link elevation'),
        ('CH 2', 'Elbow',    '80°',  'Controls second-link + pen lift (±5°)'),
        ('CH 3', 'Wrist',    '60°',  'Y-axis drawing sweep via WRIST_DEG_PER_CM'),
        ('CH 4', 'Pen',      '0°',   'X-axis drawing sweep via PEN_DEG_PER_CM'),
    ]
    for ch, joint, home, func in servos:
        row = servo_table.add_row()
        row.cells[0].text = ch
        row.cells[1].text = joint
        row.cells[2].text = home
        row.cells[3].text = func

    doc.add_paragraph()
    add_heading(doc, '6.2  Motion Interpolation', 2, color=(0x34, 0xD3, 0x99))
    add_para(doc,
        'Every movement between two positions is interpolated using linear interpolation '
        'over 20 steps with a 20 ms delay between each step (total ≈ 400 ms per segment). '
        'This prevents sudden jerks and reduces servo stress. The formula is:')
    add_para(doc, '    angle(t) = from_angle + (to_angle − from_angle) × (i / INTERP_STEPS)',
             bold=True, color=(0x34, 0xD3, 0x99))
    add_para(doc, 'webSocket.loop() is called every 20 ms during interpolation to keep the '
                  'WebSocket connection alive during long drawing sequences.')

    # ── 7. File Structure ──────────────────────────────────────────────────────
    doc.add_paragraph()
    add_heading(doc, '7. File Structure', 1)
    files = [
        ('main.py', 'Main application entry point. Camera loop, gesture processing, classification trigger, WebSocket dispatch.'),
        ('config/settings.py', 'Centralised configuration dataclass. Camera params, MediaPipe thresholds, servo calibration, workspace geometry.'),
        ('src/tracking/hand_tracker.py', 'MediaPipe Hands wrapper. Outputs TrackResult with fingertip position and gesture classification.'),
        ('src/vision/shape_detector.py', 'OpenCV contour-based shape classifier. classify_drawing() returns shape name string.'),
        ('src/communication/websocket_client.py', 'Thread-safe async WebSocket client. send_shape() and send_command() public API. Handles reconnect, busy-guard, and safety timeout.'),
        ('src/utils/drawing_canvas.py', 'HUD renderer. Overlays connection status, gesture info, shape name, and instructions on the camera frame.'),
        ('esp32_firmware/AirDrawRobot.ino', 'ESP32 Arduino firmware. Wi-Fi AP, WebSocket server, JSON parsing, shape execution, servo control.'),
        ('config/settings.py', 'All tunable parameters in one place: servo home angles, shape sizes, camera index, Wi-Fi IP/port.'),
    ]
    file_table = doc.add_table(rows=1, cols=2)
    file_table.style = 'Table Grid'
    hdr6 = file_table.rows[0].cells
    for i, h in enumerate(['File', 'Purpose']):
        hdr6[i].text = h
        shade_cell(hdr6[i], '1A2235')
        for p in hdr6[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0x4F, 0x9E, 0xFF)
    for fname, purpose in files:
        row = file_table.add_row()
        row.cells[0].text = fname
        row.cells[1].text = purpose
        for p in row.cells[0].paragraphs:
            for r in p.runs:
                r.font.name = 'Courier New'
                r.font.size = DPt(9)

    # ── 8. Setup & Testing ─────────────────────────────────────────────────────
    doc.add_paragraph()
    add_heading(doc, '8. Setup & Testing Guide', 1)

    add_heading(doc, '8.1  Arduino IDE Setup', 2, color=(0x34, 0xD3, 0x99))
    for step in [
        'Install board: ESP32 by Espressif (Board Manager)',
        'Install libraries: WebSockets (Markus Sattler), ArduinoJson (Benoit Blanchon), Adafruit PWM Servo Driver',
        'Open esp32_firmware/AirDrawRobot.ino',
        'Select board: ESP32 Dev Module, Upload speed: 115200',
        'Upload and verify Serial Monitor shows "READY"',
    ]:
        doc.add_paragraph(step, style='List Number')

    add_heading(doc, '8.2  Python Environment Setup', 2, color=(0x34, 0xD3, 0x99))
    for step in [
        'pip install opencv-python mediapipe==0.10.14 websockets numpy',
        'Connect PC Wi-Fi to network "RobotArm", password "12345678"',
        'Run: python main.py',
    ]:
        doc.add_paragraph(step, style='List Number')

    add_heading(doc, '8.3  Test Sequence', 2, color=(0x34, 0xD3, 0x99))
    tests = [
        ('Connection test',    'python -c "import asyncio, websockets; asyncio.run(websockets.connect(\'ws://192.168.4.1:81\'))"  — should not raise'),
        ('Shape test',         'python -c "..." — send {"shape":"square","size":1.5}, expect "done" reply'),
        ('Web UI test',        'Open http://192.168.4.1 in browser (needs old firmware with web server)'),
        ('Full pipeline test', 'python main.py → press D → draw shape → press SPACE → watch arm draw'),
    ]
    for test_name, desc in tests:
        add_para(doc, test_name, bold=True, color=(0xFB, 0xBF, 0x24))
        add_para(doc, desc)

    # ── 9. Troubleshooting ─────────────────────────────────────────────────────
    doc.add_paragraph()
    add_heading(doc, '9. Troubleshooting', 1)
    issues = [
        ('WebSocket timeout',      'PC not connected to "RobotArm" Wi-Fi, or ESP32 not flashed.'),
        ('mp.solutions AttributeError', 'mediapipe version too new. Run: pip install mediapipe==0.10.14'),
        ('ModuleNotFoundError cv2', 'Run: pip install opencv-python'),
        ('"Open : http://..." in Serial', 'Old firmware is flashed. Re-upload AirDrawRobot.ino.'),
        ('Arm does not move',       'Check PCA9685 wiring (GPIO 21=SDA, 22=SCL). Check servo power supply (external 5V on V+).'),
        ('Safety timeout 60s',      'ESP32 never sent "done". Check firmware version — must show "IP :" not "Open :".'),
        ('Shape not recognized',    'Draw larger and more clearly. Minimum contour area = 2000 px².'),
        ('Servo jitter at home',    'Tune HOME_* constants in AirDrawRobot.ino to match physical rest position.'),
    ]
    issue_table = doc.add_table(rows=1, cols=2)
    issue_table.style = 'Table Grid'
    hdr7 = issue_table.rows[0].cells
    for i, h in enumerate(['Problem', 'Solution']):
        hdr7[i].text = h
        shade_cell(hdr7[i], '2A0A00')
        for p in hdr7[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = DRGBColor(0xF8, 0x71, 0x71)
    for prob, sol in issues:
        row = issue_table.add_row()
        row.cells[0].text = prob
        row.cells[1].text = sol

    doc.save("docs/AirDraw_Robot_Documentation.docx")
    print("✓  Saved: docs/AirDraw_Robot_Documentation.docx")


if __name__ == "__main__":
    make_pptx()
    make_docx()
    print("\nDone! Open the files in docs/ folder.")
