import re
import sys
import glob
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
TRANSLATE = re.compile(r"translate\(\s*(-?[\d.]+)[ ,]+\s*(-?[\d.]+)\s*\)")
PAD = 24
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


def clean(path):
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
    tree.write(path, encoding="utf-8", xml_declaration=False)
    print(f"cleaned: {path}")


if __name__ == "__main__":
    targets = sys.argv[1:] or ["profile-3d-contrib/*.svg"]
    files = []
    for t in targets:
        files.extend(glob.glob(t))
    for f in sorted(files):
        clean(f)
