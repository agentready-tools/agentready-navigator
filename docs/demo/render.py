"""Renders docs/demo/navigator-demo.gif from real Navigator runs. See docs/demo/README.md."""
import subprocess, os, sys
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "..", "skills", "agentready-navigator")
env = dict(os.environ, NODE_OPTIONS="--import " + os.path.join(HERE, "local-catalog.mjs")) if os.environ.get("AR_LOCAL_ROOT") else dict(os.environ)
CMD1 = """node scripts/get-route.mjs --find "transactional email" | jq -c '{task: .task.id, tools: [.tools[:4][].slug]}'"""
CMD2 = """node scripts/get-route.mjs send-email-api | jq -r .markdown | grep -oE 'Developer-first[^]]*|Free plan at \\$0 a month with [0-9,]+ emails a month|POST https://api\\.resend\\.com/emails|Authorization: Bearer|Source: https://resend\\.com/pricing' | awk '!s[$0]++'"""
def run(c):
    r = subprocess.run(["bash","-c","set -o pipefail; "+c], cwd=SKILL, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.rstrip("\n").split("\n")
out1, out2 = run(CMD1), run(CMD2)
print(out1, out2, file=sys.stderr)
W, H, FS, PAD = 960, 440, 15, 18
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", FS)
bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", FS)
CW = font.getlength("M"); LH = FS + 6; COLS = int((W - 2*PAD) / CW)
BG=(22,24,29); FG=(220,223,228); DIM=(120,128,140); GREEN=(126,200,120); CYAN=(110,190,230); YEL=(230,200,110)
PROMPT = "agentready-navigator $ "
def wrap(s):
    return [s[i:i+COLS] for i in range(0, max(len(s),1), COLS)]
lines = []  # (text, color, bold)
frames = []
def snap(ms, cursor=False):
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    for i, c in enumerate([(255,95,87),(255,189,46),(40,201,64)]):
        d.ellipse((PAD+i*20, 12, PAD+i*20+11, 23), fill=c)
    d.text((W/2-90, 9), "Navigator 0.5.1 · real run", font=font, fill=DIM)
    vis = lines[-int((H-50)/LH):]
    y = 40
    for t, col, b in vis:
        d.text((PAD, y), t, font=bold if b else font, fill=col); y += LH
    if cursor:
        last = vis[-1][0] if vis else ""
        d.rectangle((PAD+len(last)*CW, y-LH+2, PAD+len(last)*CW+CW-2, y-4), fill=FG)
    frames.append((img, ms))
def type_line(text, color, total_ms, prefix=""):
    rows_before = len(lines)
    steps = max(1, min(len(text), 24)); n = len(text)
    for k in range(1, steps+1):
        cut = int(n*k/steps)
        del lines[rows_before:]
        for j, w in enumerate(wrap(prefix+text[:cut])):
            lines.append((w, color, False))
        snap(total_ms//steps, cursor=True)
def out(text, color=FG, b=False):
    for w in wrap(text): lines.append((w, color, b))
lines.append(("", FG, False))
type_line("# A Node app needs transactional email. Which provider, endpoint, auth?", YEL, 1300)
snap(900)
type_line(CMD1, FG, 900, PROMPT)
for l in out1: out(l, GREEN)
snap(2600)
lines.append(("", FG, False))
type_line(CMD2, FG, 1100, PROMPT)
for l in out2: out(l, CYAN, True)
snap(4200)
lines.append(("", FG, False))
out("# Install: one command, no API key, no account, no telemetry", YEL)
out("npx skills add agentready-tools/agentready-navigator --skill agentready-navigator", FG, True)
snap(3200, cursor=False)
imgs = [f[0].convert("P", palette=Image.ADAPTIVE, colors=32) for f in frames]
imgs[0].save(sys.argv[1], save_all=True, append_images=imgs[1:], duration=[f[1] for f in frames], loop=0, optimize=True)
print("total ms", sum(f[1] for f in frames), "frames", len(frames), file=sys.stderr)
