import re
import sys
import glob
import xml.etree.ElementTree as ET

from github_cards import build_cards, load_data

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
TRANSLATE = re.compile(r"translate\(\s*(-?[\d.]+)[ ,]+\s*(-?[\d.]+)\s*\)")
PAD = 24
BG = "#07090e"
BLUE = (59, 130, 246)
PURPLE = (139, 92, 246)
LEVEL_BRIGHTNESS = [0.32, 0.50, 0.68, 0.84, 1.00]
FACE_SHADE = {"top": 1.00, "left": 0.84, "right": 0.70}
KEYFRAME = re.compile(r"@keyframes rb-l(\d)-(top|left|right)\{.*?\}\}", re.S)


def shade(rgb, k):
    return "rgb(%d, %d, %d)" % tuple(round(c * k) for c in rgb)


def recolor_rainbow(css):
    if "@keyframes rb-" not in css:
        return css

    def repl(m):
        level, face = int(m.group(1)), m.group(2)
        k = LEVEL_BRIGHTNESS[level] * FACE_SHADE[face]
        name = "rb-l%d-%s" % (level, face)
        return (
            "@keyframes %s{0%%{fill:%s}50%%{fill:%s}100%%{fill:%s}}"
            % (name, shade(BLUE, k), shade(PURPLE, k), shade(BLUE, k))
        )

    css = KEYFRAME.sub(repl, css)
    return re.sub(r"\.fill-bg \{ fill: [^;]+; \}", ".fill-bg { fill: %s; }" % BG, css)
CUBE_W = 18
CUBE_H = 40


def tag(el):
    return el.tag.split("}")[-1]


def is_cube_group(el):
    if tag(el) != "g" or "transform" not in el.attrib:
        return False
    rects = [c for c in el if tag(c) == "rect"]
    return len(rects) == 3 and len(list(el)) >= 3 and ("class" in rects[0].attrib or "fill" in rects[0].attrib)


def find_cube_container(root):
    best, best_n = None, 0
    for el in root:
        if tag(el) == "g":
            n = sum(1 for c in el if is_cube_group(c))
            if n > best_n:
                best, best_n = el, n
    return best


def clean(path, data=None):
    tree = ET.parse(path)
    root = tree.getroot()
    cubes = find_cube_container(root)
    if cubes is None:
        print(f"skip (no 3d graph found): {path}")
        return
    for el in list(root):
        if el is cubes:
            continue
        if tag(el) in ("style", "defs"):
            continue
        if tag(el) == "rect" and el.attrib.get("class") == "fill-bg":
            continue
        root.remove(el)
    xs, ys = [], []
    for c in cubes:
        m = TRANSLATE.search(c.attrib.get("transform", ""))
        if m:
            xs.append(float(m.group(1)))
            ys.append(float(m.group(2)))
    x0 = max(min(xs) - PAD, 0)
    y0 = max(min(ys) - CUBE_H * 3 - PAD, 0)
    x1 = max(xs) + CUBE_W * 2 + PAD
    y1 = max(ys) + CUBE_H + PAD
    w, h = round(x1 - x0), round(y1 - y0)
    root.set("viewBox", f"{round(x0)} {round(y0)} {w} {h}")
    root.set("width", str(w))
    root.set("height", str(h))
    for el in root:
        if tag(el) == "rect" and el.attrib.get("class") == "fill-bg":
            el.set("x", str(round(x0)))
            el.set("y", str(round(y0)))
            el.set("width", str(w))
            el.set("height", str(h))
    for el in root:
        if tag(el) == "style" and el.text:
            el.text = recolor_rainbow(el.text)
    if data:
        css = "".join(el.text or "" for el in root if tag(el) == "style")
        root.extend(build_cards(data, css, round(x0), round(y0), w, h))
    tree.write(path, encoding="utf-8", xml_declaration=False)
    print(f"cleaned: {path}")


if __name__ == "__main__":
    targets = sys.argv[1:] or ["profile-3d-contrib/*.svg"]
    files = []
    for t in targets:
        files.extend(glob.glob(t))
    data = load_data()
    for f in sorted(files):
        clean(f, data)