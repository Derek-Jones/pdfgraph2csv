"""rule_hints.py: settings of the factors (dims.py) likely to match a
rule of pdfgraph2csv, for match_rules.py.

KNOWN: a case of the bundles of 2026-12-21 (seeds 20 and 21, Linux Mint
22) that matched the rule: its seed and settings, the rest at their
defaults.  The same tools draw the same case.
HINTS: settings after the rule's own description; the others are chosen
at random.
Rules are named by their functions.
"""
from __future__ import annotations

KNOWN: dict[str, tuple[int, str]] = {
    "_legend_names": (20,
        ("route=seaborn/pdf;colour=black;grid=minor;layout=row-headings;legend=out-right;lglabels=numbers;"
        "msize=8;n=1;overlay=shade;panel=grey;scales=fixed;series=3;values=huge")),
    "ruled_tables": (21, "route=seaborn/pdf;grid=major;kind=boxen;n=1;panel=grey;titles=none"),
    "join_split_axes": (20,
        ("route=gnuplot/postscript;axline=gridonly;decimal=comma;habit=split-runs;kind=lm;layout=inset;"
        "legend=in-tr;n=3;scale=pct;series=8;ticks=minor")),
    "near_real": (21, "route=octave/qt;grid=dotted;kind=sbar;n=1;series=3"),
    "_add_bar_letters": (20, "route=ggplot2/svg;kind=lm;scale=date"),
    "_table_row": (20,
        ("route=matplotlib/cairo;axline=none;ctx=body;grid=major;habit=polygonise;layout=grid3x3;"
        "legend=shared;lglabels=long;msize=8;n=1;overlay=shade;pscale=2;rot=90;scales=fixed;series=2;"
        "ticks=data;tx=notounicode;values=int")),
    "_join_stacked_rows": (21,
        ("route=ggplot2/pdf;axline=none;kind=dumbbell;layout=grid2x2;n=3;overlay=title-in;panel=grey;"
        "pscale=0.5;rot=180;scales=fixed;shape=cross;titles=none")),
    "_marks": (20, "route=pstricks/dvips"),
    "_bar_outline": (20, "route=gnuplot/pdfcairo;kind=bar"),
    "_with_hyphens": (20,
        ("route=raw-svg/inkscape;angle=25;axline=open;colour=default;ctx=two;decimal=comma;font=12;"
        "grid=dotted;habit=split-runs;legend=in-bl;lglabels=long;msize=1;n=1;overlay=title-in;panel=grey;"
        "pp=mutool;pscale=0.5;rot=180;scale=sci;series=3;shape=diamond;special=clip;titles=none;tx=outlined;"
        "values=tiny")),
    "_type3_outline": (20, "route=seaborn/pdf;kind=boxen;n=1;pp=pdftocairo"),
    "letters_of": (21,
        ("route=pgfplots/lualatex;colour=default;ctx=twocol;decimal=comma;font=6;habit=split-at-vertex;"
        "kind=sbar;layout=side2;lglabels=long;names=nonascii;overlay=title-in;panel=grey;pp=pdftocairo;"
        "pscale=0.5;rot=270;scale=mult;series=8;titles=none;tx=notounicode;values=huge")),
    "numbered_row": (21,
        ("route=ggplot2/pdf;angle=60;axline=gridonly;colour=default;ctx=twocol;err=asym;font=12;"
        "habit=split-dashes;kind=eb;layout=grid2x2;legend=above;lgframe=plain;lglabels=numbers;n=3;"
        "pscale=0.5;rot=90;scale=mult;series=5;special=clip")),
    "_rounded_linear_steps": (20, "route=pstricks/dvips"),
    "flush_right_legend": (21, "route=gnuplot/svg;colour=black;legend=in-tr;series=3"),
    "repeated_legend": (20, "route=base-r/tikz;layout=inset;legend=in-tr;series=2"),
    "_alone": (20, "route=matplotlib/cairo;layout=inset;scale=log"),
    "_run_together": (20, "route=octave/qt;kind=hist;n=25"),
    "_one_category": (21, "route=base-r/postscript;font=6;kind=hbar;n=1;ticks=none"),
    "join_exponent_decimals": (20, "route=pgfplots/lualatex;layout=inset;scale=log"),
    "join_font_minus": (20, "route=matplotlib/pgf-lualatex;kind=gbar;n=3;series=5;tx=notounicode;values=signed"),
    "swatch_keyed": (21,
        ("route=gnuplot/pdfcairo;angle=45;colour=grey;ctx=table;font=3;kind=gbar;layout=grid2x2;legend=in-tr;"
        "lglabels=numbers;n=25;names=multi;pp=mutool;pscale=2;rot=90;scale=log;series=8;side=right;"
        "ticks=minor;values=huge")),
    "_notched_strokes": (20,
        ("route=matplotlib/ps;axline=open;ctx=caption;grid=major;habit=split-paths;kind=nbox;layout=stack2;"
        "n=1;pp=pdftocairo;rot=270")),
    "_on_ground": (20,
        ("route=ggplot2/pdf;axline=open;colour=default;ctx=twocol;font=3;grid=minor;habit=fill-stroke;"
        "kind=arrow;layout=grid2x2;names=long;overlay=title-in;pp=qpdf;rot=90;scale=pct;scales=fixed;"
        "ticks=none;tx=notounicode")),
    "_alike_labels": (20,
        ("route=matplotlib/cairo;axline=none;grid=major;layout=grid3x3;legend=shared;lglabels=long;msize=8;"
        "n=1;overlay=shade;pscale=2;scales=fixed;ticks=data")),
    "_drop_stacked_points": (21,
        ("route=matplotlib/pdf;angle=45;colour=grey;kind=lm;legend=inline;lw=0.3;n=3;series=8;side=twin;"
        "special=dup")),
    "_bodies": (20, "route=matplotlib/pgf-lualatex;tx=notounicode"),
    "names_keyed": (21,
        ("route=matplotlib/svg-inkscape;angle=25;font=3;grid=minor;kind=gbar;layout=stack2;legend=above;"
        "lgframe=plain;lglabels=long;n=1;overlay=title-left;scales=fixed;series=5;ticks=none;values=signed")),
    "outline_parts": (21,
        ("route=pgfplots/lualatex;colour=default;ctx=twocol;decimal=comma;font=6;habit=split-at-vertex;"
        "kind=sbar;layout=side2;lglabels=long;names=nonascii;overlay=title-in;panel=grey;pp=pdftocairo;"
        "pscale=0.5;rot=270;scale=mult;series=8;titles=none;tx=notounicode;values=huge")),
    "_ticked_inside": (20, "route=matplotlib/pgf-pdflatex;kind=ln;layout=grid3x3;n=3;overlay=title-left;scales=fixed"),
    "_in_plot": (20, "route=ggplot2/svg;kind=hbar;names=long"),
    "match_plot_boxes": (20, "route=matplotlib/pgf-lualatex;tx=notounicode"),
    "warn_twin_unsure": (21,
        ("route=asymptote/pdf;colour=default;ctx=body;font=12;habit=glyph-tj;kind=hbar;n=3;names=range;"
        "pp=pdftocairo;titles=none;values=signed")),
    "_predicted_image": (21, "route=seaborn/pdf;kind=heat"),
    "leading_minus": (20,
        ("route=base-r/svg;angle=60;colour=grey;font=6;grid=minor;habit=split-runs;kind=hist;layout=grid3x3;"
        "n=25;overlay=highlight;pp=pdftocairo;pscale=0.5;rot=90;ticks=none;tx=outlined;values=dec4")),
    "_drop_note_keys": (20, "route=base-r/cairo_pdf;kind=ln;overlay=annot"),
    "detect_bracket_axes": (21, "route=octave/qt;kind=eb;legend=in-tr;series=5"),
    "_unread_tick_labels": (21,
        ("route=gnuplot/pdfcairo;angle=45;colour=grey;ctx=table;font=3;kind=gbar;layout=grid2x2;legend=in-tr;"
        "lglabels=numbers;n=25;names=multi;pp=mutool;pscale=2;rot=90;scale=log;series=8;side=right;"
        "ticks=minor;values=huge")),
    "_program_unicode": (20,
        ("route=matplotlib/pdf;angle=45;ctx=table;grid=major;habit=split-paths;kind=heat;layout=row-headings;"
        "names=multi;overlay=annot;panel=grey;pp=gs;rot=180;ticks=none;tx=type42;values=const")),
    "add_dash_markers": (20,
        ("route=matplotlib/pdf;angle=60;axline=open;ctx=body;decimal=comma;font=6;habit=outline-strokes;"
        "kind=vio;layout=grid3x3;names=range;panel=grey;pp=gs;rot=270;scale=mult;scales=fixed;side=right;"
        "ticks=minor;titles=none;tx=type42")),
    "without_arrows": (20, "route=octave/gnuplot;kind=ln;overlay=annot"),
    "_key_medians": (20, "route=ggplot2/tikz;kind=eb;legend=in-tr;series=5"),
    "box_keyed_labels": (20, "route=ggplot2/svg;kind=lm;scale=date"),
    "_drop_tiny_texts": (20,
        ("route=ggplot2/pdf;colour=default;ctx=twocol;font=3;grid=minor;habit=fill-stroke;kind=arrow;"
        "layout=grid2x2;names=long;overlay=title-in;scale=pct;scales=fixed")),
    "merge_invisible_copies": (20, "route=matplotlib/svg-wkhtmltopdf;fill=open"),
    "detect_line_end_axes": (21, "route=base-r/postscript;font=6;kind=hbar;n=1;ticks=none"),
    "boxed_number_legends": (20, "route=seaborn/pdf;colour=black;legend=out-right;lglabels=numbers;msize=8;n=1;series=3;values=huge"),
}

HINTS: dict[str, tuple[str, ...]] = {
    # group 1: overlapped
    "_drop_lone_letters": ("kind=lm,ln;tx=outlined;series=3;legend=in-tr;pp=gs", "kind=step;tx=outlined;titles=under"),
    "_legend_names": ("kind=lm,ln,sc;series=3,5;lglabels=numbers;legend=in-tr,out-right,shared",),
    "detect_name_row_axes": ("route=base-r;axline=none;kind=nbox,box", "axline=none;ticks=none;kind=box,bar,vio"),
    "ruled_tables": ("ctx=table;grid=major", "kind=boxen;grid=major;panel=grey"),
    "_mac_order_cids": ("route=base-r/cairo_pdf,ggplot2/cairo_pdf;pp=gs,mutool",),
    "_outlined_pieces": ("kind=ln;habit=outline-strokes,polygonise;lw=1,3", "kind=ln;lw=3;pp=gs;habit=outline-strokes"),
    "_outlined_ring": ("kind=ln;habit=outline-strokes;lw=1,3;pp=gs,mutool",),
    "near_real": ("kind=sc;n=200,5000;fill=open;tx=outlined",),
    "_add_bar_letters": ("tx=outlined;names=long;kind=hbar,bar", "route=ggplot2/svg,base-r/svg"),
    "_across_rows": ("route=ggplot2;side=twin;layout=grid3x3,grid2x2;scales=fixed;grid=major;series=2",),
    "_shadowed": ("series=8;lglabels=numbers;legend=in-tr,in-bl;grid=major;scale=log,sci",),
    "_table_row": ("ctx=table", "layout=grid3x3;grid=major;axline=none;ticks=data"),
    "_join_stacked_rows": ("route=ggplot2;layout=grid2x2,grid3x3;scales=fixed", "route=ggplot2;layout=grid2x6"),
    "_labels_nearer_other": ("layout=side2,grid3x3;side=right;ticks=none", "layout=grid2x6;ticks=none;scales=free"),
    "_over_frame_row": ("layout=side2,grid3x3;overlay=title-in,title-left;kind=heatp,rast",),
    "_number_rows": ("tx=outlined;font=12,8;side=right,left;values=dec2;layout=grid3x3",),
    "_values_on_bars": ("kind=sbar;overlay=values;pp=gs;values=tiny;axline=none",),
    "drop_grid_crossings": ("kind=ln;grid=major,minor,dotted;panel=grey;colour=black;habit=split-paths",),
    "_marks": ("layout=grid2x2",),
    "_level_chain": ("kind=ln;values=const;dash=dotted;grid=major;layout=grid3x3", "kind=ln;values=const;grid=major;n=200"),
    "_bar_outline": ("kind=bar;habit=fill-stroke", "route=pgfplots;kind=bar,sbar"),
    "_one_phrase": ("ctx=table,twocol;grid=major;ticks=none",),
    "_beyond_top_labels": ("side=top;rot=90,270;pp=pdftocairo", "rot=90,270;pp=pdftocairo;angle=90"),
    "_prose_name": ("ctx=twocol,body;kind=box,ln;values=const;legend=inline,none",),
    "_level_bar": ("kind=heat;layout=side2,grid2x2,stack2",),
    "_with_hyphens": ("tx=outlined;legend=in-bl,in-tr;series=3;lglabels=long", "tx=outlined;names=range,long;kind=hbar"),
    "join_split_axes": ("layout=inset;legend=in-tr;series=5,8", "ticks=minor;legend=in-tr;series=8;axline=gridonly"),
    # group 2: no test notices
    "strip_cell_graphs": ("route=ggplot2;layout=grid2x2,grid3x3,facet-free;scales=fixed;kind=sc,ln",),
    "_type3_outline": ("route=matplotlib/pdf,seaborn/pdf;pp=pdftocairo",),
    "letters_of": ("route=matplotlib/pdf,seaborn/pdf;pp=pdftocairo", "tx=notounicode;pp=pdftocairo"),
    "outline_parts": ("route=matplotlib/pdf,seaborn/pdf;pp=pdftocairo", "tx=notounicode;pp=pdftocairo"),
    "numbered_row": ("legend=above,shared;lglabels=numbers;series=3,5;kind=sc,lm,eb;layout=grid2x2",),
    "_calculator": ("pp=gs,mutool;kind=bar;colour=grey",),
    "_joins": ("angle=0;habit=split-runs,glyph-tj;scale=sci,mult,pct", "decimal=comma;habit=split-runs;values=huge"),
    "_rounded_linear_steps": ("route=pstricks,grace,plotutils,grap", "values=int;ticks=data"),
    "strip_pixels": ("kind=heat,heatp;route=ggplot2/pdf,base-r/pdf,ggplot2/cairo_pdf",),
    "type3_shape_char": ("route=matplotlib/svg-wkhtmltopdf,plotly/pdf;scale=mult,sci;values=huge", "route=plotly/pdf;pp=pdftocairo"),
    "shape_char": ("route=matplotlib/pgf-xelatex,pgfplots/xelatex;scale=mult,sci;values=huge,tiny",
                   "route=matplotlib/pgf-xelatex;scale=lin;values=huge"),
    "_shape_of": ("route=matplotlib/pgf-xelatex,plotly/pdf;scale=mult,sci;values=huge,tiny",),
    "flush_right_legend": ("route=gnuplot;legend=in-tr,in-bl;series=3,5",),
    "repeated_legend": ("legend=in-tr;series=2,3;layout=grid2x2,side2,inset",),
    "_alone": ("kind=sc,lm;shape=plus;err=nocaps",),
    "_run_together": ("route=octave;kind=hist;n=25,200",),
    "_past_caption": ("ctx=caption,two;kind=bar,sc", "ctx=two;kind=bar,hbar"),
    "_one_category": ("kind=hbar;n=1;ticks=none", "kind=hbar;n=1;axline=none"),
    "join_exponent_decimals": ("route=pgfplots/lualatex,pgfplots/xelatex;scale=log;layout=inset,single;values=dec2",),
    "join_font_minus": ("route=matplotlib/pgf-lualatex,pgfplots/lualatex;tx=notounicode;values=signed",),
    "_rays_from_hub": ("shape=star,plus,cross;kind=sc,lm;route=reportlab,plotly,bokeh,gnuplot",),
    "swatch_keyed": ("route=gnuplot;kind=gbar,sbar;lglabels=numbers;legend=in-tr;series=8,5;layout=grid2x2",),
    "outline_twin": ("pp=gs;route=octave,gnuplot/postscript,base-r/postscript,matplotlib/ps", "tx=type42;pp=gs"),
    "join_e_notation": ("tx=outlined;scale=sci,mult;values=tiny,huge", "tx=outlined;values=tiny;decimal=comma"),
    "turned_parts": ("rot=90,270;ctx=body,two,twocol;route=base-r,ggplot2", "rot=90;ctx=caption;axline=gridonly;panel=grey"),
    "_notched_strokes": ("kind=nbox;habit=split-paths,split-at-vertex", "kind=nbox;pp=pdftocairo;route=matplotlib/ps"),
    "_on_ground": ("route=ggplot2;layout=grid2x2;kind=arrow,dumbbell;panel=grey;names=long",),
    "_alike_labels": ("layout=grid3x3;n=1;ticks=data;axline=none",),
    "_drop_stacked_points": ("kind=lm;special=dup;legend=inline;series=8,5;n=3",),
    "_cell_category_axis": ("route=ggplot2;layout=facet-free,side2,grid2x2;n=3;kind=bar,box",),
    "names_keyed": ("legend=above;lgframe=plain;kind=gbar,bar;ticks=none;series=5,3;lglabels=long",),
    "_off_row_dropped": ("scale=log;layout=grid2x2,grid3x3;route=base-r;font=12",),
    "_ticked_inside": ("route=matplotlib;scales=fixed;layout=grid3x3,stack2;overlay=title-left;kind=ln",),
    "_two_label_sliver": ("shape=plus;scale=log;lglabels=numbers;series=8;legend=in-tr;layout=grid2x2",),
    "drop_covered_graphs": ("kind=radial",),
    "_in_plot": ("kind=hbar;names=long;route=ggplot2/svg,base-r/svg", "kind=hbar;tx=outlined;names=long"),
    "find_price_days": ("kind=box;n=25;msize=2", "kind=fbar;n=25;overlay=annot"),
    # group 3 and the rules one case needs, where the settings reach them
    "warn_twin_unsure": ("side=twin;series=5,3;colour=black;legend=none",),
    "note_decisions": ("route=pgfplots;kind=ln;layout=grid2x2;ticks=minor;special=clip", "layout=inset,grid3x3;side=twin"),
    "rows_uneven": ("kind=rast,heatp",),
    "one_value": ("kind=heatp,rast;values=const",),
    "leading_minus": ("tx=outlined;values=signed;side=right,left;scale=sci", "route=base-r/svg;values=signed"),
    "_line_styles": ("kind=lm;dash=dashed;colour=black;series=2,3;legend=in-tr",),
    "frame_twin_graphs": ("layout=side2,stack2;axline=frame;scales=fixed",),
    "name_tagged_curves": ("kind=ln;legend=inline-tag;colour=black;series=3",),
    "_hatched_bars": ("kind=bar,gbar;colour=black",),
    "_drop_note_keys": ("kind=ln,lm;overlay=annot;route=base-r,matplotlib,ggplot2",),
    "_turned_columns": ("route=base-r;side=right,twin;tx=outlined;series=2",),
    "_group_headings": ("layout=row-headings;kind=sc",),
    "_row_headings": ("layout=row-headings",),
    "tick_names": ("names=numeric;kind=bar,box;route=base-r,gnuplot", "kind=sc;ticks=data"),
    "drop_broken_copies": ("layout=stack2;special=clip;kind=sc",),
    "_stack_order": ("kind=sbar;colour=dupes;series=3,5;legend=out-right,in-tr",),
    "log_by_decades": ("scale=log;angle=90;route=matplotlib",),
    "_program_unicode": ("tx=type42,notounicode;pp=gs", "tx=notounicode"),
    "tint_function": ("pp=gs,mutool;colour=grey",),
    "add_dash_markers": ("kind=eb;shape=square;habit=outline-strokes",),
    "add_stroke_markers": ("kind=lm;shape=plus;habit=split-paths;route=pgfplots",),
    "join_block_lines": ("route=ggplot2;kind=hbar;names=multi",),
    "_drop_text_halos": ("overlay=values;kind=bar;habit=outline-strokes",),
    "key_tiles": ("kind=heatp",),
    "add_number_cells": ("kind=heat;overlay=values;habit=polygonise",),
    "_heat_row_labels": ("kind=heat;layout=grid2x2,side2;names=long",),
    "detect_numbers_as_names": ("names=numeric;route=ggplot2;layout=side2,facet-free;kind=bar,box",),
    "without_arrows": ("route=octave/gnuplot,gnuplot;overlay=annot;kind=ln",),
    "_key_medians": ("route=ggplot2;kind=eb,box;legend=in-tr,out-right;series=5",),
    "box_keyed_labels": ("kind=gbar,sbar;legend=out-right,in-tr;tx=outlined",),
    "_unread_tick_labels": ("tx=outlined;font=3;kind=box;angle=45",),
    "_drop_tiny_texts": ("font=3;pscale=0.5",),
    "drop_dotted_outlines": ("kind=ln;dash=dotted;overlay=highlight",),
    "_drop_hatch_dots": ("route=matplotlib/pgf-pdflatex;kind=bar;colour=black",),
    "detect_line_end_axes": ("route=base-r;kind=bar,hbar;font=3,6;ticks=none",),
    "detect_second_scales": ("route=ggplot2;side=twin;grid=major;axline=none;series=2",),
    "_dashed_dates": ("scale=date;tx=outlined;route=matplotlib/svg-rsvg,raw-svg,ggplot2/svg",),
    "detect_dot_tick_axes": ("route=base-r;axline=none;kind=arrow,dumbbell,hbar",),
    "written_dashes": ("kind=ln;dash=dashed,dashdot;route=seaborn;habit=split-dashes", "kind=ln;dash=dashed;habit=split-dashes"),
    "log_by_tick_pattern": ("scale=log;values=const;ticks=minor", "scale=log;n=3;route=matplotlib"),
    "boxed_number_legends": ("lglabels=numbers;series=3,5;legend=in-tr,out-right;colour=black;layout=grid3x3",),
    "_flat_violins": ("kind=vio,vioo;values=const", "kind=vioo;layout=row-headings;values=const"),
    "merge_invisible_copies": ("route=matplotlib/svg-wkhtmltopdf,raw-svg/wkhtmltopdf;kind=sc",),
}
