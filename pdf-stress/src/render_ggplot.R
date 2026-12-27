# render_ggplot.R: draw a pdf-stress case with ggplot2.
# Usage: Rscript --vanilla render_ggplot.R SPEC.R OUT DEVICE
# SPEC.R defines S (the case's "data", written as R by stress.py: no jsonlite
# needed).  DEVICE: cairo_pdf, pdf, svg, svglite, tikz (a LaTeX file).  Exit 3 (UNSUPPORTED) for a value it
# cannot draw.
suppressPackageStartupMessages(library(ggplot2))
args <- commandArgs(trailingOnly = TRUE)
source(args[1])
out <- args[2]
device <- args[3]
unsupported <- function(why) { cat("UNSUPPORTED:", why, "\n", file = stderr()); quit(status = 3) }

st <- S$style
kind <- S$kind
num <- function(v) if (is.null(v)) numeric(0) else as.numeric(unlist(lapply(v, function(x) if (is.null(x)) NA else x)))
chr <- function(v) if (is.null(v)) character(0) else as.character(unlist(v))
fs <- as.numeric(st$font)
shape_of <- function(shape, fill) {
  open <- fill == "open"
  switch(shape, circle = if (open) 1 else 16, square = if (open) 0 else 15,
         triangle = if (open) 2 else 17, diamond = if (open) 5 else 18, plus = 3, cross = 4, star = 8, 16)
}
lty_of <- c(solid = "solid", dashed = "dashed", dotted = "dotted", dashdot = "dotdash")
pt <- ggplot2::.pt
cols <- chr(st$colours)
graphs <- S$graphs
ng <- length(graphs)
cats_of <- function(g) gsub("\\\\n", "\n", chr(g$categories))
panel_names <- vapply(seq_len(ng), function(i) { s <- graphs[[i]]$strip; if (is.null(s)) "P1" else s }, "")

frames <- list()
for (i in seq_len(ng)) {
  g <- graphs[[i]]
  cats <- cats_of(g)
  for (j in seq_along(g$series)) {
    s <- g$series[[j]]
    nm <- if (is.null(s$name)) "" else s$name
    if (kind %in% c("sc", "ln", "lm", "step", "eb", "band", "area")) {
      x <- if (identical(g$xscale, "date")) as.Date(chr(s$x)) else num(s$x)
      y <- num(s$y)
      if (isTRUE(s$right)) y <- y / 10
      df <- data.frame(panel = panel_names[i], series = nm, x = x, y = y, stringsAsFactors = FALSE)
      if (!is.null(s$lo)) { df$lo <- num(s$lo); df$hi <- num(s$hi) }
      frames[[length(frames) + 1]] <- df
    } else if (kind %in% c("bar", "hbar", "gbar", "sbar", "fbar")) {
      y <- num(s$y)
      df <- data.frame(panel = panel_names[i], series = nm, cat = factor(cats, levels = cats), y = y,
                       stringsAsFactors = FALSE)
      if (kind == "fbar") df$lo <- num(s$lo)
      frames[[length(frames) + 1]] <- df
    } else if (kind %in% c("box", "nbox", "vio", "vioo")) {
      v <- num(s$samples)
      frames[[length(frames) + 1]] <- data.frame(panel = panel_names[i], cat = factor(rep(cats[j], length(v)), levels = cats),
                                                 y = v, stringsAsFactors = FALSE)
    } else if (kind == "arrow") {
      frames[[length(frames) + 1]] <- data.frame(panel = panel_names[i], cat = factor(cats[j], levels = cats),
                                                 tail = num(s$tail), head = num(s$head))
    } else if (kind == "dumbbell") {
      frames[[length(frames) + 1]] <- data.frame(panel = panel_names[i], series = nm,
                                                 cat = factor(cats, levels = cats), x = num(s$x))
    }
  }
  if (kind == "hist") {
    frames[[length(frames) + 1]] <- data.frame(panel = panel_names[i], v = num(g$samples))
  }
  if (kind %in% c("heat", "heatp")) {
    rows <- chr(g$rows)
    for (r in seq_along(g$matrix)) {
      frames[[length(frames) + 1]] <- data.frame(panel = panel_names[i], cat = factor(cats, levels = cats),
                                                 row = factor(rows[r], levels = rows), value = num(g$matrix[[r]]))
    }
  }
}
if (length(frames) == 0) unsupported(paste("ggplot2 renderer draws no", kind))
df <- do.call(rbind, frames)
df$panel <- factor(df$panel, levels = panel_names)
if ("series" %in% names(df)) df$series <- factor(df$series, levels = unique(df$series))

shp <- shape_of(st$shape, st$fill)
msz <- as.numeric(st$msize) / pt
lw <- as.numeric(st$lw) / pt * 0.75
lty <- lty_of[[st$dash]]
p <- NULL
if (kind %in% c("sc", "ln", "lm", "step", "eb")) {
  p <- ggplot(df, aes(x = x, y = y, colour = series))
  if (kind == "sc") p <- p + geom_point(shape = shp, size = msz)
  if (kind == "ln") p <- p + geom_line(linetype = lty, linewidth = lw)
  if (kind == "lm") p <- p + geom_line(linetype = lty, linewidth = lw) + geom_point(shape = shp, size = msz)
  if (kind == "step") p <- p + geom_step(direction = "hv", linetype = lty, linewidth = lw)
  if (kind == "eb") p <- p + (if (st$err == "nocaps") geom_errorbar(aes(ymin = lo, ymax = hi), width = 0)
                              else geom_errorbar(aes(ymin = lo, ymax = hi))) + geom_point(shape = shp, size = msz)
} else if (kind == "band") {
  p <- ggplot(df, aes(x = x)) + geom_ribbon(aes(ymin = lo, ymax = hi), fill = if (length(cols)) cols[1] else "grey60", alpha = 0.3) +
    geom_line(aes(y = y), colour = if (length(cols)) cols[1] else "black", linetype = lty, linewidth = lw)
} else if (kind == "area") {
  p <- ggplot(df, aes(x = x, y = y, fill = series)) + geom_area(position = position_stack(reverse = TRUE))
} else if (kind %in% c("bar", "hbar")) {
  p <- ggplot(df, aes(x = cat, y = y)) + geom_col(fill = if (length(cols)) cols[1] else "grey35")
  if (kind == "hbar") p <- p + coord_flip()
} else if (kind == "gbar") {
  p <- ggplot(df, aes(x = cat, y = y, fill = series)) + geom_col(position = "dodge")
} else if (kind == "sbar") {
  p <- ggplot(df, aes(x = cat, y = y, fill = series)) + geom_col(position = position_stack(reverse = TRUE))
} else if (kind == "fbar") {
  p <- ggplot(df, aes(x = cat, y = (lo + y) / 2, height = y - lo)) + geom_tile(width = 0.9, fill = if (length(cols)) cols[1] else "grey35")
} else if (kind == "hist") {
  # (each panel's own bins, and its own fitted curve: with the first
  # panel's the others' bars fell outside them - seed 21's a38b76b349d1)
  barcol <- if (length(cols)) cols[1] else "grey35"
  p <- ggplot(df, aes(x = v))
  for (i in seq_along(graphs)) {
    e <- num(graphs[[i]]$edges); v <- num(graphs[[i]]$samples)
    p <- p + geom_histogram(data = df[df$panel == panel_names[i], ], breaks = e, fill = barcol, colour = "white")
    if (st$overlay == "fit") {
      # (a fitted normal curve in the bars' own colour: diss_finalfinal-101)
      xx <- seq(min(e), max(e), length.out = 100)
      fit <- data.frame(panel = factor(panel_names[i], levels = panel_names), x = xx,
                        y = dnorm(xx, mean(v), sd(v)) * length(v) * (e[2] - e[1]))
      p <- p + geom_line(data = fit, aes(x = x, y = y), inherit.aes = FALSE, colour = barcol, linewidth = 0.8)
    }
  }
} else if (kind %in% c("box", "nbox")) {
  p <- ggplot(df, aes(x = cat, y = y)) + geom_boxplot(notch = kind == "nbox")
} else if (kind == "vio") {
  p <- ggplot(df, aes(x = cat, y = y)) + geom_violin(trim = TRUE, fill = "grey85") + geom_boxplot(width = 0.1, outlier.shape = NA)
} else if (kind == "vioo") {
  p <- ggplot(df, aes(x = cat, y = y)) + geom_violin(trim = TRUE, fill = NA)
} else if (kind == "heat") {
  p <- ggplot(df, aes(x = cat, y = row, fill = value)) + geom_tile() + scale_fill_viridis_c(limits = c(0, 10))
} else if (kind == "heatp") {
  df$xi <- as.integer(df$cat); df$yi <- as.integer(df$row)
  p <- ggplot(df, aes(x = xi, y = yi, fill = value)) + geom_raster() + scale_fill_viridis_c(limits = c(0, 10)) +
    scale_x_continuous(breaks = seq_along(levels(df$cat)), labels = levels(df$cat), expand = c(0, 0)) +
    scale_y_continuous(breaks = seq_along(levels(df$row)), labels = levels(df$row), expand = c(0, 0))
} else if (kind == "arrow") {
  p <- ggplot(df) + geom_segment(aes(x = tail, xend = head, y = cat, yend = cat), linewidth = 0.8,
                                 arrow = arrow(type = "closed", length = unit(6, "pt")),
                                 colour = if (length(cols)) cols[1] else "black")
} else if (kind == "dumbbell") {
  wide <- reshape(df[, c("panel", "series", "cat", "x")], idvar = c("panel", "cat"), timevar = "series", direction = "wide")
  names(wide)[3:4] <- c("a", "b")
  p <- ggplot() + geom_segment(data = wide, aes(x = a, xend = b, y = cat, yend = cat), colour = "grey60") +
    geom_point(data = df, aes(x = x, y = cat, colour = series), shape = shp, size = msz)
} else {
  unsupported(paste("ggplot2 renderer draws no", kind))
}

# scales
vax <- if (kind %in% c("arrow", "dumbbell")) "x" else "y"
g1 <- graphs[[1]]
labfun <- waiver()
isdate <- identical(g1$xscale, "date")
xpos <- function(v) if (isdate) as.Date(v, origin = "1970-01-01") else v
if (identical(g1$yscale, "pct")) labfun <- function(v) paste0(v, "%")
if (identical(g1$yscale, "sci")) labfun <- function(v) format(v, scientific = TRUE)
if (st$decimal == "comma") labfun <- function(v) format(v, decimal.mark = ",", trim = TRUE)
twin <- any(vapply(g1$series, function(s) isTRUE(s$right), TRUE))
if (!(kind %in% c("heat", "heatp", "hbar"))) {
  if (vax == "y") {
    sec <- if (twin) sec_axis(~ . * 10, labels = labfun) else waiver()
    pos <- if (st$side == "right") "right" else "left"
    if (identical(g1$yscale, "log")) p <- p + scale_y_log10(labels = labfun, sec.axis = sec, position = pos)
    else if (!(kind %in% c("fbar"))) p <- p + scale_y_continuous(labels = labfun, sec.axis = sec, position = pos)
    else p <- p + scale_y_continuous(labels = labfun, position = pos)
  } else {
    if (identical(g1$yscale, "log")) p <- p + scale_x_log10(labels = labfun) else p <- p + scale_x_continuous(labels = labfun)
  }
} else if (kind == "hbar") {
  if (identical(g1$yscale, "log")) p <- p + scale_y_log10(labels = labfun) else p <- p + scale_y_continuous(labels = labfun)
}
if (st$decimal == "comma" && kind %in% c("sc", "ln", "lm", "step", "eb", "band", "area") && !identical(g1$xscale, "date"))
  p <- p + scale_x_continuous(labels = labfun)
# (one coord_cartesian serves every facet: panels with limits of their own
# cannot be drawn - pdf-stress seed 21's 5fb242144ef4, a panel of years on
# the first one's 0 ... 20, empty)
lims <- unique(lapply(graphs, function(g) c(g$xlim, g$ylim)))
if (!is.null(g1$xlim) && length(lims) > 1) unsupported("axis limits of each panel's own")
if (!is.null(g1$xlim) && !identical(g1$xscale, "date")) p <- p + coord_cartesian(xlim = num(g1$xlim), ylim = num(g1$ylim), expand = FALSE)
if (is.null(g1$xlim) && !is.null(g1$ylim)) p <- p + coord_cartesian(ylim = num(g1$ylim), expand = !(kind %in% c("box", "nbox")))
if (length(cols)) {
  p <- p + scale_colour_manual(values = cols) + if (kind %in% c("area", "gbar", "sbar")) scale_fill_manual(values = cols) else NULL
}

# panels
if (ng > 1) {
  ncol <- switch(st$layout, side2 = 2, stack2 = 1, grid2x2 = 2, grid3x3 = 3, grid2x6 = 6, 1)
  if (st$layout == "facet-free") {
    # (columns as wide as their categories: phd-thesis-053's facet_grid)
    p <- p + facet_grid(. ~ panel, scales = "free_x", space = "free_x")
  } else {
    # (scales fixed: one x and one y scale for every panel - FSE21-010)
    p <- p + facet_wrap(~panel, ncol = ncol, scales = if (identical(st$scales, "fixed")) "fixed" else "free")
  }
}

# theme
base <- switch(st$axline, frame = theme_bw(base_size = fs), open = theme_classic(base_size = fs),
               gridonly = theme_minimal(base_size = fs), none = theme_minimal(base_size = fs))
if (st$panel == "grey") base <- theme_gray(base_size = fs)
p <- p + base
th <- theme(axis.text = element_text(size = fs), legend.text = element_text(size = max(fs, 4)))
if (st$ticks == "in") th <- th + theme(axis.ticks.length = unit(-3, "pt"))
if (st$ticks == "none" || st$axline == "none") th <- th + theme(axis.ticks = element_blank())
# (axline none: labels only, no line, no ticks - 2305.04309v2-013, -015)
if (st$axline == "none") th <- th + theme(axis.line = element_blank(), panel.border = element_blank())
if (st$grid == "none" && st$panel != "grey" && st$axline != "gridonly") th <- th + theme(panel.grid = element_blank())
if (st$grid == "major") th <- th + theme(panel.grid.minor = element_blank())
if (st$grid == "dotted") th <- th + theme(panel.grid.major = element_line(linetype = "dotted", colour = "grey50"),
                                          panel.grid.minor = element_blank())
ang <- as.numeric(st$angle)
if (ang > 0) th <- th + theme(axis.text.x = element_text(angle = ang, hjust = if (ang == 90) 1 else 1, vjust = if (ang == 90) 0.5 else 1))
leg <- st$legend
nser <- if ("series" %in% names(df)) length(levels(df$series)) else 1
if (leg == "none" || nser < 2) {
  th <- th + theme(legend.position = "none")
} else if (leg == "in-tr") {
  th <- th + theme(legend.position = c(0.98, 0.98), legend.justification = c(1, 1))
} else if (leg == "in-bl") {
  th <- th + theme(legend.position = c(0.02, 0.02), legend.justification = c(0, 0))
} else if (leg == "out-right") {
  th <- th + theme(legend.position = "right")
} else if (leg == "above") {
  th <- th + theme(legend.position = "top")
}
th <- th + theme(legend.title = element_blank())
if (st$lgframe == "boxed") th <- th + theme(legend.background = element_rect(colour = "black", linewidth = 0.3))
if (kind %in% c("heat", "heatp")) th <- th + theme(legend.position = "right")
p <- p + th
if (!is.null(S$axis_titles)) {
  p <- p + labs(x = chr(S$axis_titles)[1], y = chr(S$axis_titles)[2])
} else {
  p <- p + labs(x = NULL, y = NULL)
}
if (st$overlay == "title-in" && !is.null(g1$title)) {
  # (each panel its own title: one text per facet)
  tl <- data.frame(panel = factor(panel_names, levels = panel_names),
                   label = vapply(graphs, function(g) if (is.null(g$title)) "" else g$title, ""))
  p <- p + geom_text(data = tl, aes(label = label), x = if (isdate) as.Date(Inf) else Inf, y = Inf,
                     hjust = 1.1, vjust = 1.6, size = (fs + 1) / pt, inherit.aes = FALSE)
}
if (st$overlay == "title-left" && !is.null(g1$title)) {
  # (the plot's title, flush left over it - one plot only)
  p <- p + labs(title = g1$title) + theme(plot.title = element_text(hjust = 0, size = fs + 1))
}
if (st$ticks == "data" && kind %in% c("sc", "ln", "lm", "step", "eb")) {
  # (a tick at every data x, labels at three of them rounded, as R's
  # axis(at = ...): BehavioralNetworkScience-059)
  ux <- sort(unique(as.numeric(df$x)))
  at <- sort(unique(round(ux[c(1, (length(ux) %/% 2) + 1, length(ux))], 2)))
  p <- p + scale_x_continuous(breaks = at, labels = format(at, trim = TRUE, drop0trailing = TRUE)) +
    geom_rug(data = data.frame(x = ux), aes(x = x), sides = "b", length = unit(3, "pt"), inherit.aes = FALSE)
}
if (st$overlay == "values") {
  # (each value printed on its bar, in its segment or cell)
  vt <- function(v) format(v, trim = TRUE, drop0trailing = TRUE)
  if (kind %in% c("bar", "hbar")) {
    p <- p + geom_text(aes(label = vt(y)), vjust = if (kind == "bar") -0.3 else 0.5,
                       hjust = if (kind == "hbar") -0.1 else 0.5, size = fs / pt)
  } else if (kind == "gbar") {
    p <- p + geom_text(aes(label = vt(y), group = series), position = position_dodge(width = 0.9), vjust = -0.3,
                       size = fs / pt)
  } else if (kind == "sbar") {
    p <- p + geom_text(aes(label = vt(y)), position = position_stack(vjust = 0.5, reverse = TRUE), size = fs / pt,
                       angle = if (as.numeric(st$angle) >= 60) 90 else 0)
  } else if (kind %in% c("heat", "heatp")) {
    p <- p + geom_text(aes(label = vt(value)), size = fs / pt, angle = if (st$angle == "45") 45 else 0)
  }
}
if (st$overlay == "annot" && kind %in% c("sc", "ln", "lm", "step", "eb", "band", "area")) {
  xr <- range(as.numeric(df$x), na.rm = TRUE); yr <- range(df$y, na.rm = TRUE)
  p <- p + annotate("segment", x = xpos(xr[1] + diff(xr) * 0.62), y = yr[1] + diff(yr) * 0.85,
                    xend = xpos(xr[1] + diff(xr) * 0.5),
                    yend = yr[1] + diff(yr) * 0.5, arrow = arrow(length = unit(4, "pt"))) +
    annotate("text", x = xpos(xr[1] + diff(xr) * 0.62), y = yr[1] + diff(yr) * 0.88, label = "peak load", size = fs / pt)
}
if (st$overlay == "shade" && kind %in% c("sc", "ln", "lm", "step", "eb", "band", "area")) {
  xr <- range(as.numeric(df$x), na.rm = TRUE)
  p$layers <- c(annotate("rect", xmin = xpos(xr[1] + diff(xr) * 0.3), xmax = xpos(xr[1] + diff(xr) * 0.45),
                         ymin = -Inf, ymax = Inf,
                         fill = "grey85"), p$layers)
}

size <- switch(st$layout, single = c(4.6, 3.3), side2 = c(7.5, 3.2), stack2 = c(4.6, 5.2), grid2x2 = c(7, 5.4),
               grid3x3 = c(7.5, 7), grid2x6 = c(10, 4.2), `facet-free` = c(7.5, 3.4), c(4.6, 3.3))
if (st$legend == "out-right") size[1] <- size[1] + 1.2
if (device == "cairo_pdf") {
  cairo_pdf(out, width = size[1], height = size[2])
} else if (device == "pdf") {
  pdf(out, width = size[1], height = size[2], useDingbats = FALSE)
} else if (device == "svg") {
  svg(out, width = size[1], height = size[2])
} else if (device == "svglite") {
  svglite::svglite(out, width = size[1], height = size[2])
} else if (device == "tikz") {
  tikzDevice::tikz(out, width = size[1], height = size[2], standAlone = TRUE, sanitize = TRUE)
} else {
  unsupported(paste("device", device))
}
print(p)
invisible(dev.off())
