"""post.py: what happens to a drawn PDF before pdfgraph2csv reads it
(SPEC.md sections 3.8 to 3.10 and 5): conversion of SVG and PostScript
output, text set as outlines or without ToUnicode, the page context made
by a LaTeX wrapper, page rotation and scale, and the post-processors.

The commands are those of pdf-habits.sh --post and --embed.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any

import habits

BODY = ("The measurements were repeated on every configuration and the results were "
        "compared with the published values. Each run used the same input data and the same "
        "compiler options, so that differences between the configurations come from the "
        "hardware alone. ")


class StepFailed(Exception):
    pass


def run(cmd: list[str], log: Any, timeout: int, cwd: str | None = None) -> None:
    log.write("$ {}\n".format(" ".join(cmd)))
    log.flush()
    try:
        r = subprocess.run(cmd, stdout=log, stderr=log, timeout=timeout, cwd=cwd, check=False)
    except subprocess.TimeoutExpired:
        raise StepFailed(f"timeout: {cmd[0]}")
    except OSError as e:
        raise StepFailed(f"{cmd[0]}: {e}")
    log.write("exit %d\n" % r.returncode)
    if r.returncode != 0:
        raise StepFailed("%s exit %d" % (cmd[0], r.returncode))


def svg_to_pdf(tool: str, svg: str, pdf: str, log: Any, timeout: int) -> None:
    if tool == "rsvg":
        run(["rsvg-convert", "-f", "pdf", "-o", pdf, svg], log, timeout)
    elif tool == "inkscape":
        run(["inkscape", "--export-type=pdf", "--export-filename=" + pdf, svg], log, timeout)
    elif tool == "wkhtmltopdf":
        html = svg[:-4] + ".html"
        with open(svg, encoding="utf-8") as f:
            body = f.read()
        if body.startswith("<?xml"):
            body = body[body.index("?>") + 2:]
        with open(html, "w", encoding="utf-8") as f:
            f.write("<!DOCTYPE html><html><head><meta charset='utf-8'><style>body{margin:0}</style>"
                    f"</head><body>{body}</body></html>")
        run(["wkhtmltopdf", "--quiet", "--enable-local-file-access", html, pdf], log, timeout)
    else:
        raise StepFailed("no SVG converter " + tool)


def latex_to_pdf(engine: str, tex: str, pdf: str, log: Any, timeout: int) -> None:
    """A standalone LaTeX file set by ENGINE in its own directory, its PDF
    moved to PDF."""
    d, name = os.path.split(tex)
    run([engine, "-interaction=nonstopmode", "-halt-on-error", name], log, timeout, cwd=d)
    os.replace(tex[:-4] + ".pdf", pdf)


def ps_to_pdf(ps: str, pdf: str, log: Any, timeout: int) -> None:
    run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dEPSCrop",
         "-dAutoRotatePages=/None", "-sOutputFile=" + pdf, ps], log, timeout)


def outlines(src: str, dst: str, log: Any, timeout: int) -> None:
    """Text as outlines: Ghostscript -dNoOutputFonts, else pdftocairo -svg
    then rsvg-convert."""
    if shutil.which("gs"):
        run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dNoOutputFonts",
             "-dAutoRotatePages=/None", "-sOutputFile=" + dst, src], log, timeout)
    else:
        svg = dst + ".svg"
        run(["pdftocairo", "-svg", "-f", "1", "-l", "1", src, svg], log, timeout)
        run(["rsvg-convert", "-f", "pdf", "-o", dst, svg], log, timeout)


def no_tounicode(src: str, dst: str) -> None:
    import pikepdf
    with pikepdf.open(src) as pdf:
        for page in pdf.pages:
            fonts: list[Any] = []
            res = page.obj.get("/Resources")
            stack = [res] if res is not None else []
            seen = set()
            while stack:
                r = stack.pop()
                if r is None or id(r) in seen:
                    continue
                seen.add(id(r))
                fd = r.get("/Font")
                if fd is not None:
                    fonts += [fd[k] for k in fd]
                xo = r.get("/XObject")
                if xo is not None:
                    for k in xo:
                        sub = xo[k].get("/Resources")
                        if sub is not None:
                            stack.append(sub)
            for ft in fonts:
                if "/ToUnicode" in ft:
                    del ft["/ToUnicode"]
                for d in ft.get("/DescendantFonts", []):
                    if "/ToUnicode" in d:
                        del d["/ToUnicode"]
        pdf.save(dst)


def latex_wrap(src: str, dst: str, ctx: str, caption: str, log: Any, timeout: int) -> None:
    """Put the drawn page into a LaTeX page: a caption under it, body text
    round it, two columns, a table beside it, or two copies of it."""
    d = os.path.dirname(dst)
    tex = os.path.join(d, "wrap.tex")
    fig = os.path.basename(src)
    cap = caption.replace("%", "\\%").replace("_", "\\_")
    body = BODY * 2
    if ctx == "caption":
        doc = ("\\documentclass{{article}}\\usepackage{{graphicx}}\\pagestyle{{empty}}\\begin{{document}}"
               "\\begin{{figure}}[h]\\centering\\includegraphics[width=0.8\\textwidth]{{{}}}"
               "\\caption{{{}}}\\end{{figure}}\\end{{document}}".format(fig, cap[len("Figure 1: "):]))
    elif ctx == "body":
        doc = ("\\documentclass{article}\\usepackage{graphicx}\\pagestyle{empty}\\begin{document}"
               f"{body}\n\n\\begin{{center}}\\includegraphics[width=0.7\\textwidth]{{{fig}}}\\end{{center}}\n\n{body}"
               "\\end{document}")
    elif ctx == "twocol":
        doc = ("\\documentclass[twocolumn]{{article}}\\usepackage{{graphicx}}\\pagestyle{{empty}}"
               "\\begin{{document}}{}\n\n\\begin{{figure}}[h]\\centering\\includegraphics[width=\\columnwidth]{{{}}}"
               "\\caption{{{}}}\\end{{figure}}\n\n{}{}{}\\end{{document}}".format(body, fig, cap[len("Figure 1: "):], body, body, body))
    elif ctx == "table":
        rows = "\\\\\n".join("%s & %d & %.2f" % (w, i * 7 + 3, i * 1.25 + 0.5)
                             for i, w in enumerate(["Alpha", "Bravo", "Charlie", "Delta", "Echo"]))
        doc = ("\\documentclass{article}\\usepackage{graphicx}\\pagestyle{empty}\\begin{document}"
               "\\noindent\\begin{minipage}{0.35\\textwidth}\\begin{tabular}{lrr}\\hline Name & Runs & Mean\\\\"
               f"\\hline {rows}\\\\\\hline\\end{{tabular}}\\end{{minipage}}\\hfill"
               f"\\begin{{minipage}}{{0.6\\textwidth}}\\includegraphics[width=\\textwidth]{{{fig}}}\\end{{minipage}}"
               "\\end{document}")
    elif ctx == "two":
        doc = ("\\documentclass{article}\\usepackage{graphicx}\\pagestyle{empty}\\begin{document}"
               f"\\begin{{center}}\\includegraphics[width=0.75\\textwidth]{{{fig}}}\\\\[2ex]"
               f"\\includegraphics[width=0.75\\textwidth]{{{fig}}}\\end{{center}}\\end{{document}}")
    else:
        raise StepFailed("no context " + ctx)
    with open(tex, "w") as f:
        f.write(doc)
    run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "wrap.tex"], log, timeout, cwd=d)
    shutil.move(os.path.join(d, "wrap.pdf"), dst)


def turn_content(src: str, dst: str, quarter: int) -> None:
    """The page's contents turned by a matrix, 90 or 270 degrees
    anticlockwise, the page's sides exchanged and no /Rotate: a landscape
    figure set in an upright page (King_PhD-248, GovernmentPurchasesPlant-
    LevelPro_preview-029)."""
    import pikepdf
    with pikepdf.open(src) as pdf:
        for page in pdf.pages:
            x0, y0, x1, y1 = (float(v) for v in page.mediabox)
            w, h = x1 - x0, y1 - y0
            m = (0, 1, -1, 0, h + y0, -x0) if quarter == 90 else (0, -1, 1, 0, -y0, w + x0)
            page.contents_add(pikepdf.Stream(pdf, b"q %g %g %g %g %g %g cm\n" % m), prepend=True)
            page.contents_add(pikepdf.Stream(pdf, b"\nQ\n"))
            page.mediabox = pikepdf.Array([0, 0, h, w])
            for k in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox"):
                if k in page.obj:
                    del page.obj[k]
        pdf.save(dst)


def rotate_scale(src: str, dst: str, rot: int, scale: float) -> None:
    import pikepdf
    with pikepdf.open(src) as pdf:
        for page in pdf.pages:
            if scale != 1:
                mb = [float(v) for v in page.mediabox]
                page.contents_add(pikepdf.Stream(pdf, b"q %g 0 0 %g 0 0 cm\n" % (scale, scale)), prepend=True)
                page.contents_add(pikepdf.Stream(pdf, b"\nQ\n"))
                page.mediabox = pikepdf.Array([mb[0] * scale, mb[1] * scale, mb[2] * scale, mb[3] * scale])
                for k in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox"):
                    if k in page.obj:
                        del page.obj[k]
            if rot:
                page.rotate(rot, relative=True)
        pdf.save(dst)


def postprocess(name: str, src: str, dst: str, log: Any, timeout: int) -> None:
    if name == "pdftocairo":
        run(["pdftocairo", "-pdf", src, dst], log, timeout)
    elif name == "qpdf":
        run(["qpdf", "--qdf", "--object-streams=disable", src, dst], log, timeout)
    elif name == "objstm":
        import pikepdf
        with pikepdf.open(src) as pdf:
            pdf.save(dst, object_stream_mode=pikepdf.ObjectStreamMode.generate)
    elif name == "gs":
        run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dAutoRotatePages=/None",
             "-sOutputFile=" + dst, src], log, timeout)
    elif name == "mutool":
        run(["mutool", "clean", "-gggz", src, dst], log, timeout)
    else:
        raise StepFailed("no post-processor " + name)


def finish(drawn: str, final: str, f: dict[str, str], caption: str, log: Any, timeout: int) -> list[str]:
    """Apply text form, page context, rotation and scale, then the
    post-processor, in that order; return the steps taken."""
    steps: list[str] = []
    cur = drawn
    d = os.path.dirname(final)

    def nxt(tag: str) -> str:
        return os.path.join(d, f"step-{tag}.pdf")

    if f["tx"] == "outlined":
        o = nxt("outlined")
        outlines(cur, o, log, timeout)
        cur, steps = o, steps + ["outlined"]
    elif f["tx"] == "notounicode":
        o = nxt("notounicode")
        no_tounicode(cur, o)
        cur, steps = o, steps + ["notounicode"]
    if f["ctx"] != "alone":
        o = nxt("ctx")
        latex_wrap(cur, o, f["ctx"], caption, log, timeout)
        cur, steps = o, steps + ["latex-" + f["ctx"]]
    if f["rot"].startswith("turned"):
        o = nxt("turned")
        turn_content(cur, o, int(f["rot"][len("turned"):]))
        cur, steps = o, steps + [f["rot"]]
    rot = 0 if f["rot"].startswith("turned") else int(f["rot"])
    if rot or f["pscale"] != "1":
        o = nxt("page")
        rotate_scale(cur, o, rot, float(f["pscale"]))
        cur, steps = o, steps + ["rotate {} scale {}".format(f["rot"], f["pscale"])]
    if f["pp"] != "none":
        o = nxt("pp")
        postprocess(f["pp"], cur, o, log, timeout)
        cur, steps = o, steps + [f["pp"]]
    # (a producer's habit put in last, over whatever made the file: habits.py)
    if f.get("habit", "none") != "none":
        o = nxt("habit")
        habits.rewrite(cur, o, [f["habit"]])
        cur, steps = o, steps + ["habit " + f["habit"]]
    shutil.copyfile(cur, final)
    for name in os.listdir(d):
        if name.startswith(("step-", "wrap.")):
            os.remove(os.path.join(d, name))
    return steps
