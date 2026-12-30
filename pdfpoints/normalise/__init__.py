"""The normalisation layer: the drawing rewritten into one standard form.

Between reading (read/, which records what is drawn) and the analysis
(text, axes, graphs, marks, charts, naming - which knows no program), each
way of drawing a thing that two or more programs use is rewritten here
into one form, one module per way:

  occlusion      drawing seen or not: texts clipped out of view, drawn
                 twice over or painted over, halos, paths outside their
                 form's window, repeated texts
  outlined_text  text drawn as filled glyph outlines, read as text
  fill_stroke    fill and stroke drawn as two paths, joined
  words          text set in pieces, merged into words and labels
  drawn_numbers  numbers partly drawn as paths: minus bars, fraction bars,
                 date dashes
  shades         one colour at several opacities in a legend's keys: each
                 shape the shade it shows
  copies         paths drawn again exactly alike kept once, the markers
                 found in them copied back at the symbol stage
  stage          the steps in order (NORMALISERS) and the stage that runs
                 them on a page (normalise_page)
"""

from __future__ import annotations

from .stage import NORMALISERS as NORMALISERS
from .stage import Drawing as Drawing
from .stage import Normaliser as Normaliser
from .stage import normalise_page as normalise_page
