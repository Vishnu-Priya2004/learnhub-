"""Render silent, captioned explainer videos for the Java lessons.
Usage:  python tools/make_videos.py [preview]
Needs: playwright (chromium) and ffmpeg.  Output: app/static/videos/java-lesson-N-silent.mp4 (silent captioned fallback; the narrated java-lesson-N.mp4 files are not touched)
('preview' only writes PNG frames to /tmp/frames for a visual check.)"""
import html, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from seed_data.video_slides import JAVA_VIDEOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "app", "static", "videos")
import base64
def _uri(name):  # inline the logos: set_content pages can't load file:// images
    return "data:image/png;base64," + base64.b64encode(open(os.path.join(ROOT, "app/static/img", name), "rb").read()).decode()
LOGO1, LOGO2 = _uri("mit-logo.png"), _uri("dept-logo.png")
W, H, FPS = 1280, 720, 30

CSS = """
*{box-sizing:border-box;margin:0}
body{width:1280px;height:720px;background:linear-gradient(135deg,#1e1b4b,#312e81 55%,#4338ca);color:#fff;
 font-family:'Inter','Segoe UI','DejaVu Sans',sans-serif;position:relative;overflow:hidden}
.logos{position:absolute;top:26px;right:34px;display:flex;gap:12px}.logos img{width:58px;height:58px}
.tag{position:absolute;top:34px;left:56px;font-size:20px;letter-spacing:.12em;text-transform:uppercase;color:#a5b4fc}
.main{position:absolute;left:56px;right:56px;top:110px;bottom:150px}
h1{font-size:60px;line-height:1.1;margin-bottom:26px}h2{font-size:48px;margin-bottom:28px}
.sub{font-size:28px;color:#c7d2fe}
ul{list-style:none;padding:0}li{font-size:34px;margin:16px 0;padding-left:44px;position:relative;line-height:1.3}
li:before{content:"";position:absolute;left:0;top:14px;width:20px;height:20px;border-radius:50%;background:#fbbf24}
pre{background:#0f172a;border:2px solid #6366f1;border-radius:16px;padding:18px 28px;font:24px/1.4 'DejaVu Sans Mono','Consolas',monospace;color:#e2e8f0;white-space:pre;overflow:hidden}
.title .main{display:flex;flex-direction:column;justify-content:center;top:0;bottom:0}
.cap{position:absolute;left:0;right:0;bottom:0;height:130px;background:rgba(2,6,23,.78);display:flex;align-items:center;justify-content:center;
 padding:0 70px;text-align:center;font-size:31px;line-height:1.35;color:#f8fafc}
.prog{position:absolute;left:0;bottom:130px;height:6px;background:#fbbf24}
"""

def slide_html(kind, head, body, cap, i, n):
    if kind == "title":
        inner = f"<div class='main'><h1>{html.escape(head)}</h1><div class='sub'>{html.escape(body)}</div></div>"
    elif kind == "code":
        inner = f"<div class='main'><h2>{html.escape(head)}</h2><pre>{html.escape(body)}</pre></div>"
    else:
        lis = "".join(f"<li>{html.escape(b)}</li>" for b in body)
        inner = f"<div class='main'><h2>{html.escape(head)}</h2><ul>{lis}</ul></div>"
    return (f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body class='{kind}'>"
            f"<div class='tag'>MIT Mysore · Java</div><div class='logos'><img src='{LOGO1}'><img src='{LOGO2}'></div>"
            f"{inner}<div class='prog' style='width:{100*(i+1)/n:.0f}%'></div><div class='cap'>{html.escape(cap)}</div></body></html>")

def duration(cap):
    return max(5.0, round(len(cap.split()) / 2.4 + 1.5, 1))

def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def main():
    from playwright.sync_api import sync_playwright
    preview = len(sys.argv) > 1 and sys.argv[1] == "preview"
    os.makedirs(OUT, exist_ok=True)
    work = "/tmp/frames" if preview else tempfile.mkdtemp()
    os.makedirs(work, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": W, "height": H})
        for num, (_, slides) in JAVA_VIDEOS.items():
            clips = []
            for i, (kind, head, body, cap) in enumerate(slides):
                png = os.path.join(work, f"l{num}_s{i}.png")
                pg.set_content(slide_html(kind, head, body, cap, i, len(slides))); pg.wait_for_timeout(120)
                pg.screenshot(path=png)
                if preview: continue
                d = duration(cap); mp4 = os.path.join(work, f"l{num}_s{i}.mp4"); tmp = mp4 + ".part.mp4"
                run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", png, "-vf",
                     f"format=yuv420p,loop=-1:1,trim=duration={d},fade=t=in:st=0:d=0.35,fade=t=out:st={d-0.35}:d=0.35",
                     "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS), tmp])
                os.replace(tmp, mp4); clips.append(mp4)
            if preview: continue
            lst = os.path.join(work, f"l{num}.txt")
            open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
            final = os.path.join(OUT, f"java-lesson-{num}-silent.mp4"); tmp = final + ".part.mp4"
            run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", tmp])
            os.replace(tmp, final); print("wrote", final)
        b.close()

if __name__ == "__main__":
    main()
