#!/usr/bin/env python3
"""Render skill icons as README markup from this repo's assets, 
designed for use with GitHub Actions to avoid relying on external services.

CLI:
  python3 scripts/snippet.py -i git,py,aws --perline 9   # print markup
  python3 scripts/snippet.py --readme README.md          # update markers in place

README marker pair (parameters mirror the original API):

  <!-- skill-icons i=git,py,aws perline=9 size=48 -->
  <!-- /skill-icons -->

Optional: align=left|center|right, name=skills (output basename), titles=1,
mode=grid|picture|auto. Grid mode writes assets/<name>-dark.svg and -light.svg
and emits one <picture>; GitHub picks the variant from the viewer's theme.
"""
import argparse, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
MARKER = re.compile(r"(<!--\s*skill-icons\s+(?P<args>[^>]*?)\s*-->)(?P<body>.*?)(<!--\s*/skill-icons\s*-->)", re.S)


def short_names():
    """Parse the shortNames alias map (e.g. py -> python) from api/index.go."""
    src = (ROOT / "api" / "index.go").read_text()
    block = re.search(r"var shortNames = map\[string\]string\{(.*?)\n\}", src, re.S).group(1)
    return dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block))


def has(n, suffix):
    return (ASSETS / f"{n}{suffix}.svg").exists()


def grid_svg(names, theme, perline, size, titles=False):
    """Combine icons into one SVG grid (port of generateSvg in api/index.go).

    Icons sit on a 300px pitch inside a 256px viewBox cell; `size` scales the
    output to that many pixels per icon. Falls back to the theme-less file.
    """
    perline = max(1, min(perline or len(names), len(names)))
    scale = size / 256
    length = min(perline * 300, len(names) * 300) - 44
    height = -(-len(names) // perline) * 300 - 44
    out = [f'<svg width="{int(length * scale)}" height="{int(height * scale)}" viewBox="0 0 {length} {height}" '
           'fill="none" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1">']
    for i, n in enumerate(names):
        f = ASSETS / f"{n}-{theme}.svg"
        if not f.exists():
            f = ASSETS / f"{n}.svg"
        t = f"<title>{n}</title>" if titles else ""
        out.append(f'<g transform="translate({(i % perline) * 300}, {(i // perline) * 300})">{t}{f.read_text()}</g>')
    out.append("</svg>")
    return "\n".join(out)


def render_grid(names, perline, size, align, outdir, name, alt="skill icons", titles=False):
    """Write dark/light grid SVGs to `outdir` and return the <picture> markup referencing them."""
    outdir.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        (outdir / f"{name}-{theme}.svg").write_text(grid_svg(names, theme, perline, size, titles))
    rel = f"{outdir.name}/{name}"
    return (f'<p align="{align}">\n  <picture>\n'
            f'    <source media="(prefers-color-scheme: light)" srcset="{rel}-light.svg">\n'
            f'    <img src="{rel}-dark.svg" alt="{alt}" title="{alt}">\n  </picture>\n</p>')


def render(icons, perline=0, size=48, repo="jenydu/skill-icons", ref="main",
           mode="grid", theme=None, align="center", raw=False, outdir=None, name="skills", titles=False):
    """Return README markup for a comma-separated icon list.

    Short names are resolved and unknown icons exit with an error. `grid` builds
    combined SVGs; `picture`/`auto` emit one tag per icon served from jsDelivr
    (or raw.githubusercontent.com if `raw`), with `theme` pinning dark/light.
    """
    base = (f"https://raw.githubusercontent.com/{repo}/{ref}/assets" if raw
            else f"https://cdn.jsdelivr.net/gh/{repo}@{ref}/assets")
    shorts = short_names()
    names = [shorts.get(n.strip().lower(), n.strip().lower()) for n in icons.split(",") if n.strip()]
    for n in names:
        if not any(has(n, s) for s in ("", "-auto", "-dark")):
            sys.exit(f"Unknown icon: {n!r}")
    if mode == "grid":
        return render_grid(names, perline, size, align, outdir or Path("assets"), name, titles=titles)
    out = [f'<p align="{align}">']
    for i, n in enumerate(names, 1):
        if not any(has(n, s) for s in ("", "-auto", "-dark")):
            sys.exit(f"Unknown icon: {n!r}")
        themed = has(n, "-dark") and has(n, "-light")
        img = lambda f: f'<img src="{base}/{f}.svg" alt="{n}" width="{size}">'
        if theme and themed:
            out.append("  " + img(f"{n}-{theme}"))
        elif mode == "auto" or not themed:
            out.append("  " + img(f"{n}-auto" if has(n, "-auto") else n))
        else:
            out.append(f'  <picture><source media="(prefers-color-scheme: light)" '
                       f'srcset="{base}/{n}-light.svg">{img(n + "-dark")}</picture>')
        if perline and i % perline == 0 and i != len(names):
            out.append("  <br>")
    out.append("</p>")
    return "\n".join(out)


def parse_args(s):
    """Turn a marker's `key=value` string into keyword arguments for render()."""
    kv = dict(re.findall(r"(\w+)=(\S+)", s))
    if "i" not in kv:
        sys.exit("skill-icons marker needs i=...")
    return dict(icons=kv["i"], perline=int(kv.get("perline", 0)), size=int(kv.get("size", 48)),
                mode=kv.get("mode", "grid"), name=kv.get("name", "skills"), titles="titles" in kv, theme=kv.get("theme"), align=kv.get("align", "center"),
                repo=kv.get("repo", "jenydu/skill-icons"), ref=kv.get("ref", "main"))


def update_readme(path):
    """Regenerate every skill-icons marker block in the README at `path`, in place."""
    p = Path(path)
    text = p.read_text()
    new, n = MARKER.subn(
        lambda m: f"{m.group(1)}\n{render(**parse_args(m.group('args')), outdir=p.parent / 'assets')}\n{m.group(4)}", text)
    if n == 0:
        sys.exit("No <!-- skill-icons ... --> marker found")
    if new != text:
        p.write_text(new)
        print(f"updated {path}")
    else:
        print("no changes")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-i", "--icons")
    p.add_argument("--readme", help="update marker blocks in this file in place")
    p.add_argument("--mode", choices=["grid", "auto", "picture"], default="picture")
    p.add_argument("--repo", default="jenydu/skill-icons")
    p.add_argument("--ref", default="main")
    p.add_argument("--size", type=int, default=48)
    p.add_argument("--perline", type=int, default=0)
    p.add_argument("--raw", action="store_true")
    a = p.parse_args()
    if a.readme:
        return update_readme(a.readme)
    if not a.icons:
        p.error("-i or --readme required")
    print(render(a.icons, a.perline, a.size, a.repo, a.ref, a.mode, raw=a.raw))


main()
