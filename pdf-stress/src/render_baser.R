# render_baser.R: draw a pdf-stress case with base R graphics.
# Usage: Rscript --vanilla render_baser.R SPEC.R OUT DEVICE
# DEVICE: pdf, pdf-dingbats, cairo_pdf, postscript, svg, svglite, tikz (a LaTeX file).  Exit 3
# (UNSUPPORTED) for a value it cannot draw.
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
cols <- chr(st$colours)
if (!length(cols)) cols <- palette()[-1]
col_of <- function(i) cols[(i - 1) %% length(cols) + 1]
pch_of <- function(shape, fill) {
  open <- fill == "open"
  switch(shape, circle = if (open) 1 else 16, square = if (open) 0 else 15, triangle = if (open) 2 else 17,
         diamond = if (open) 5 else 18, plus = 3, cross = 4, star = 8, 16)
}
pch <- pch_of(st$shape, st$fill)
cex_pt <- as.numeric(st$msize) / 5.25          # pch 16 at cex 1 is about 5.25 pt across (pointsize 12)
lty <- c(solid = 1, dashed = 2, dotted = 3, dashdot = 4)[[st$dash]]
lwd <- as.numeric(st$lw) / 0.75
graphs <- S$graphs
ng <- length(graphs)
titles <- chr(S$axis_titles)
xt <- if (length(titles)) titles[1] else ""
yt <- if (length(titles)) titles[2] else ""
ang <- as.numeric(st$angle)

size <- switch(st$layout, single = c(4.6, 3.3), side2 = c(7.5, 3.2), stack2 = c(4.6, 5.2), grid2x2 = c(7, 5.4),
               grid3x3 = c(7.5, 7), inset = c(4.6, 3.3), grid2x6 = c(10, 4.2))
if (st$legend == "out-right") size[1] <- size[1] + 1.2
if (device == "pdf") {
  pdf(out, width = size[1], height = size[2], useDingbats = FALSE)
} else if (device == "pdf-dingbats") {
  pdf(out, width = size[1], height = size[2], useDingbats = TRUE)
} else if (device == "cairo_pdf") {
  cairo_pdf(out, width = size[1], height = size[2])
} else if (device == "postscript") {
  postscript(out, width = size[1], height = size[2], horizontal = FALSE, onefile = FALSE, paper = "special")
} else if (device == "svg") {
  svg(out, width = size[1], height = size[2])
} else if (device == "svglite") {
  svglite::svglite(out, width = size[1], height = size[2])
} else if (device == "tikz") {
  tikzDevice::tikz(out, width = size[1], height = size[2], standAlone = TRUE, sanitize = TRUE)
} else {
  unsupported(paste("device", device))
}
heat_key <- kind %in% c("heat", "heatp")
mf <- switch(st$layout, single = c(1, 1), side2 = c(1, 2), stack2 = c(2, 1), grid2x2 = c(2, 2), grid3x3 = c(3, 3),
             inset = c(1, 1), grid2x6 = c(2, 6))
if (heat_key) {
  layout(matrix(seq_len(2 * prod(mf)), nrow = mf[1], byrow = TRUE),
         widths = rep(c(5, 1), mf[2]))
} else {
  par(mfrow = mf)
}
mar <- c(if (ang > 0) 6 else 4, 4, 2, if (st$side %in% c("right", "twin")) 4 else 1) + 0.1
if (st$layout %in% c("grid2x2", "grid3x3", "grid2x6")) mar <- mar * if (st$layout == "grid2x2") 0.75 else 0.5
if (st$legend == "out-right") mar[4] <- 8
par(mar = mar, cex.axis = fs / 12, cex.lab = fs / 12, ps = 12, xpd = FALSE)
if (st$legend == "out-right") par(xpd = FALSE)
# (labels such as "8e+01" of the first column run off the page in the
# narrow margins of three columns or more: pdf-stress seed 21's 5527985e5c2d)
if (mf[2] >= 3 && st$scale %in% c("sci", "mult")) par(oma = c(0, 2, 0, 0))
tcl <- if (st$ticks == "in") 0.4 else if (st$ticks == "none" || st$axline == "none") 0 else -0.5
# (axline none: labels only, no line, no ticks - 2305.04309v2-013, -015)
axlwd <- if (st$axline %in% c("gridonly", "none")) 0 else 1
bty <- if (st$axline == "frame") "o" else if (st$axline == "open") "l" else "n"
vlab <- function(v) {
  sc <- graphs[[1]]$yscale
  if (identical(sc, "pct")) return(paste0(format(v, trim = TRUE), "%"))
  if (identical(sc, "sci")) return(format(v, scientific = TRUE, trim = TRUE))
  if (st$decimal == "comma") return(format(v, decimal.mark = ",", trim = TRUE))
  format(v, trim = TRUE)
}
value_axis <- function(side, log = FALSE, lim = NULL) {
  at <- axTicks(side)
  if (st$ticks == "two-labels" && log) {
    # (a label at 10 and at 100, the minor ticks bare)
    axis(side, at = c(3:9, 2:9 * 10, 2:5 * 100), labels = FALSE, tcl = tcl / 2, lwd = axlwd)
    at <- c(10, 100)
  }
  axis(side, at = at, labels = vlab(at), tcl = tcl, las = 1, lwd = axlwd,
       lwd.ticks = if (st$ticks == "none") 0 else 1)
  if (st$ticks == "minor" && !log) {
    st2 <- diff(at)[1] / 5
    axis(side, at = seq(min(at) - 5 * st2, max(at) + 5 * st2, by = st2), labels = FALSE, tcl = tcl / 2)
  }
}
cat_axis <- function(side, at, labels) {
  if (ang == 0 || side == 2) {
    # (every name drawn: axis() leaves out names that would touch the one
    # before, every other of 25 - bundle of 2026-12-15, seed 2, d918571b10ab)
    axis(side, at = at, labels = labels, tcl = tcl, las = if (side == 2) 1 else 0,
         lwd = axlwd, lwd.ticks = if (st$ticks == "none") 0 else 1, gap.axis = -1)
  } else if (ang == 90) {
    axis(side, at = at, labels = labels, tcl = tcl, las = 2, lwd = axlwd, gap.axis = -1)
  } else {
    axis(side, at = at, labels = FALSE, tcl = tcl, lwd = axlwd)
    usr <- par("usr")
    text(at, usr[3] - (usr[4] - usr[3]) * 0.04, labels = labels, srt = ang, adj = c(1, 1), xpd = TRUE, cex = fs / 12)
  }
}
grid_lines <- function() {
  if (st$grid == "major" || st$axline == "gridonly") grid(col = "grey80", lty = 1)
  if (st$grid == "minor") grid(nx = NULL, ny = NULL, col = "grey85", lty = 1)
  if (st$grid == "dotted") grid(col = "grey50", lty = 3)
}
# (over a chart of categories: level lines at the values only)
value_grid <- function(side = 2) {
  if (st$grid == "none" && st$axline != "gridonly") return()
  at <- axTicks(side)
  if (side == 1) abline(v = at, col = "grey80", lty = if (st$grid == "dotted") 3 else 1)
  else abline(h = at, col = "grey80", lty = if (st$grid == "dotted") 3 else 1)
}
do_legend <- function(names, cols_, pch_ = NA, lty_ = 0, fill_ = NULL) {
  if (st$legend %in% c("none", "inline", "inline-tag") || length(names) < 2) return()
  where <- switch(st$legend, `in-tr` = "topright", `in-bl` = "bottomleft", `out-right` = "topright", above = "top")
  ins <- if (st$legend == "out-right") c(-0.45, 0) else c(0, 0)
  op <- par(xpd = st$legend %in% c("out-right", "above"))
  # (fill given only when there is one: a NULL draws an empty black box
  # over each key - seed 21's 3a613f311ebb, 86d30b826467)
  args <- list(legend = names, col = cols_, pch = pch_, lty = lty_, bty = if (st$lgframe == "boxed") "o" else "n",
               cex = max(fs, 4) / 12)
  if (!is.null(fill_)) args$fill <- fill_
  if (st$legend == "above") {
    usr <- par("usr")
    do.call(legend, c(list(x = mean(usr[1:2]), y = usr[4] + (usr[4] - usr[3]) * 0.12, horiz = TRUE, xjust = 0.5, yjust = 0), args))
  } else {
    do.call(legend, c(list(x = where, inset = ins), args))
  }
  par(op)
}
overlay <- function(g) {
  usr <- par("usr")
  if (st$overlay == "shade") rect(usr[1] + (usr[2] - usr[1]) * 0.3, usr[3], usr[1] + (usr[2] - usr[1]) * 0.45, usr[4],
                                  col = "grey88", border = NA)
  if (st$overlay == "annot") {
    arrows(usr[1] + (usr[2] - usr[1]) * 0.62, usr[3] + (usr[4] - usr[3]) * 0.82, usr[1] + (usr[2] - usr[1]) * 0.5,
           usr[3] + (usr[4] - usr[3]) * 0.5, length = 0.06)
    text(usr[1] + (usr[2] - usr[1]) * 0.62, usr[3] + (usr[4] - usr[3]) * 0.87, "peak load", cex = fs / 12)
  }
  if (st$overlay %in% c("title-above", "title-same") && !is.null(g$title)) title(main = g$title, line = 0.4, cex.main = (fs + 1) / 12, font.main = 1)
  if (st$overlay == "title-left" && !is.null(g$title)) title(main = g$title, adj = 0, line = 0.4, cex.main = (fs + 1) / 12,
                                                           font.main = 1)
  if (st$overlay == "title-in" && !is.null(g$title)) text(usr[2] - (usr[2] - usr[1]) * 0.03, usr[4] - (usr[4] - usr[3]) * 0.06,
                                                         g$title, adj = c(1, 1), cex = (fs + 1) / 12)
}
xs_of <- function(g, s) if (identical(g$xscale, "date")) as.Date(chr(s$x)) else num(s$x)
lim_of <- function(v, given) if (!is.null(given)) num(given) else range(v, na.rm = TRUE)

draw <- function(g, gi) {
  cats <- chr(g$categories)
  logy <- identical(g$yscale, "log")
  if (kind %in% c("sc", "ln", "lm", "step", "eb", "rast")) {
    left <- Filter(function(s) !isTRUE(s$right), g$series)
    right <- Filter(function(s) isTRUE(s$right), g$series)
    allx <- do.call(c, lapply(g$series, function(s) xs_of(g, s)))
    ally <- unlist(lapply(left, function(s) c(num(s$y), num(s$lo), num(s$hi))))
    plot(allx, rep(NA, length(allx)), ylim = lim_of(ally, if (is.null(g$vlim)) g$ylim else g$vlim), xlim = if (is.null(g$xlim)) range(allx) else num(g$xlim),
         log = if (logy) "y" else "", axes = FALSE, xlab = xt, ylab = yt, type = "n")
    overlay(g); grid_lines()
    for (j in seq_along(left)) {
      s <- left[[j]]; x <- xs_of(g, s); y <- num(s$y); c <- col_of(j)
      if (kind == "sc") points(x, y, pch = pch, cex = cex_pt, col = c)
      if (kind == "ln") lines(x, y, lty = lty, lwd = lwd, col = c)
      if (kind == "lm") { lines(x, y, lty = lty, lwd = lwd, col = c); points(x, y, pch = pch, cex = cex_pt, col = c) }
      if (kind == "step") lines(x, y, type = "s", lty = lty, lwd = lwd, col = c)
      if (kind == "eb") {
        arrows(x, num(s$lo), x, num(s$hi), angle = 90, code = 3, length = if (st$err == "nocaps") 0 else 0.04, col = c)
        points(x, y, pch = pch, cex = cex_pt, col = c)
      }
      if (st$legend == "inline-tag" && kind %in% c("ln", "lm")) {
        # (a word beside the line partway along: roache_fundamentals_2009-266)
        k <- max(1, length(x) %/% 3)
        text(x[k], y[k], s$name, pos = 3, cex = fs / 12, col = c)
      }
      if (st$legend == "inline" && kind %in% c("ln", "lm")) {
        k <- max(which(!is.na(y)))
        text(x[k], y[k], s$name, pos = 4, cex = fs / 12, col = c, xpd = TRUE)
      }
    }
    if (st$ticks == "data") {
      # (a tick at every data x, labels at three of them rounded:
      # BehavioralNetworkScience-059's axis(at = ...))
      ux <- sort(unique(allx))
      at <- sort(unique(round(ux[c(1, (length(ux) %/% 2) + 1, length(ux))], 2)))
      axis(1, at = ux, labels = FALSE, tcl = if (st$axline == "none") 0 else -0.5, lwd = axlwd)
      axis(1, at = at, labels = format(at, trim = TRUE, drop0trailing = TRUE), tcl = if (st$axline == "none") 0 else -0.5,
           lwd = 0)
    } else if (identical(g$xscale, "date")) axis.Date(1, allx, tcl = tcl) else {
      at <- axTicks(1); axis(1, at = at, labels = if (st$decimal == "comma") format(at, decimal.mark = ",", trim = TRUE) else TRUE,
                             tcl = tcl, lwd = axlwd)
    }
    value_axis(if (st$side == "right") 4 else 2, logy)
    if (length(right)) {
      par(new = TRUE)
      ry <- unlist(lapply(right, function(s) num(s$y)))
      plot(allx, rep(NA, length(allx)), ylim = range(ry, na.rm = TRUE), log = if (logy) "y" else "", axes = FALSE,
           xlab = "", ylab = "", type = "n")
      for (j in seq_along(right)) {
        s <- right[[j]]; c <- col_of(length(left) + j)
        if (kind %in% c("sc", "lm", "eb")) points(xs_of(g, s), num(s$y), pch = pch, cex = cex_pt, col = c)
        if (kind %in% c("ln", "lm", "step")) lines(xs_of(g, s), num(s$y), lty = lty, lwd = lwd, col = c,
                                                   type = if (kind == "step") "s" else "l")
      }
      value_axis(4, logy)
    }
    if (kind %in% c("sc", "eb", "rast")) do_legend(chr(lapply(g$series, `[[`, "name")), sapply(seq_along(g$series), col_of), pch_ = pch)
    else do_legend(chr(lapply(g$series, `[[`, "name")), sapply(seq_along(g$series), col_of),
                   pch_ = if (kind == "lm") pch else NA, lty_ = lty)
  } else if (kind %in% c("bar", "hbar", "gbar", "sbar")) {
    m <- do.call(rbind, lapply(g$series, function(s) num(s$y)))
    horiz <- kind == "hbar"
    fills <- if (kind %in% c("bar", "hbar")) col_of(1) else sapply(seq_len(nrow(m)), col_of)
    if (st$overlay == "highlight" && kind == "bar") {
      fills <- rep(col_of(1), ncol(m)); fills[c(ncol(m) %/% 3 + 1, 2 * ncol(m) %/% 3 + 1)] <- "#d62728"
    }
    bp <- barplot(if (kind %in% c("bar", "hbar")) m[1, ] else m, beside = kind == "gbar", horiz = horiz,
                  col = fills, border = NA,
                  log = if (logy) (if (horiz) "x" else "y") else "", axes = FALSE,
                  ylim = if (is.null(g$vlim) || horiz) NULL else num(g$vlim), xlim = if (is.null(g$vlim) || !horiz) NULL else num(g$vlim), names.arg = rep("", ncol(m)),
                  xlab = if (horiz) yt else xt, ylab = if (horiz) xt else yt)
    centres <- if (kind == "gbar") colMeans(bp) else bp
    value_grid(if (horiz) 1 else 2)
    if (horiz) { cat_axis(2, centres, cats); value_axis(1, logy) } else { cat_axis(1, centres, cats); value_axis(if (st$side == "right") 4 else 2, logy) }
    if (st$overlay == "values") {
      # (each value printed on its bar or in its segment)
      vt <- function(v) format(v, trim = TRUE, drop0trailing = TRUE)
      if (kind == "sbar") {
        tops <- apply(m, 2, cumsum)
        if (is.null(dim(tops))) tops <- matrix(tops, nrow = 1)
        mids <- tops - m / 2
        for (r in seq_len(nrow(m))) text(bp, mids[r, ], vt(m[r, ]), cex = fs / 12, srt = if (ang >= 60) 90 else 0)
      } else if (kind == "gbar") {
        text(bp, m, vt(m), pos = 3, cex = fs / 12, xpd = TRUE)
      } else if (horiz) {
        text(m[1, ], bp, vt(m[1, ]), pos = 4, cex = fs / 12, xpd = TRUE)
      } else {
        text(bp, m[1, ], vt(m[1, ]), pos = 3, cex = fs / 12, xpd = TRUE)
      }
    }
    if (bty != "n") box(bty = bty)
    overlay(g)
    if (kind %in% c("gbar", "sbar")) do_legend(chr(lapply(g$series, `[[`, "name")), NA, fill_ = sapply(seq_len(nrow(m)), col_of))
    return(invisible())
  } else if (kind == "fbar") {
    s <- g$series[[1]]; lo <- num(s$lo); hi <- num(s$y); n <- length(cats)
    plot(NA, xlim = c(0.4, n + 0.6), ylim = range(c(lo, hi)), axes = FALSE, xlab = xt, ylab = yt)
    rect(seq_len(n) - 0.4, lo, seq_len(n) + 0.4, hi, col = col_of(1), border = NA)
    cat_axis(1, seq_len(n), cats); value_axis(2)
  } else if (kind == "spike") {
    # (type = "h": BehavioralNetworkScience-059's thin bars)
    s <- g$series[[1]]; x <- num(s$x); y <- num(s$y)
    plot(x, y, type = "h", lwd = 2, col = col_of(1), ylim = c(0, max(y)), axes = FALSE, xlab = xt, ylab = yt)
    if (st$ticks == "data") {
      at <- sort(unique(round(x[c(1, (length(x) %/% 2) + 1, length(x))], 2)))
      axis(1, at = x, labels = FALSE, tcl = if (st$axline == "none") 0 else -0.5, lwd = axlwd)
      axis(1, at = at, labels = format(at, trim = TRUE, drop0trailing = TRUE), tcl = if (st$axline == "none") 0 else -0.5,
           lwd = 0)
    } else axis(1, tcl = tcl, lwd = axlwd)
    value_axis(2)
  } else if (kind == "hist") {
    e <- num(g$edges)
    bars <- rep(col_of(1), length(e) - 1)
    # (two bars in another colour: diss_finalfinal-101's median and mean bins)
    if (st$overlay == "highlight") bars[c(length(bars) %/% 3 + 1, 2 * length(bars) %/% 3 + 1)] <- "#d62728"
    hist(num(g$samples), breaks = e, col = bars, border = "white", main = "", axes = FALSE, xlab = xt, ylab = yt)
    if (st$overlay == "fit") {
      v <- num(g$samples); xx <- seq(min(e), max(e), length.out = 100)
      lines(xx, dnorm(xx, mean(v), sd(v)) * length(v) * (e[2] - e[1]), col = col_of(1), lwd = 2)
    }
    axis(1, tcl = tcl, lwd = axlwd); value_axis(2)
  } else if (kind == "area") {
    x <- num(g$series[[1]]$x); base <- rep(0, length(x))
    tops <- list()
    for (s in g$series) { base <- base + num(s$y); tops[[length(tops) + 1]] <- base }
    plot(NA, xlim = range(x), ylim = c(0, max(base)), axes = FALSE, xlab = xt, ylab = yt)
    prev <- rep(0, length(x))
    for (j in seq_along(tops)) { polygon(c(x, rev(x)), c(tops[[j]], rev(prev)), col = col_of(j), border = NA); prev <- tops[[j]] }
    axis(1, tcl = tcl, lwd = axlwd); value_axis(2)
    do_legend(chr(lapply(g$series, `[[`, "name")), NA, fill_ = sapply(seq_along(tops), col_of))
  } else if (kind == "band") {
    s <- g$series[[1]]; x <- num(s$x)
    plot(NA, xlim = range(x), ylim = range(c(num(s$lo), num(s$hi))), axes = FALSE, xlab = xt, ylab = yt)
    # (postscript has no transparency: R leaves the polygon out with a
    # warning - seed 18's 857ed799c432 drew no band - so there the colour
    # mixed with white as 30% would show it)
    band_col <- if (device == "postscript") {
      cc <- col2rgb(col_of(1)) / 255; rgb(1 - 0.3 * (1 - cc[1]), 1 - 0.3 * (1 - cc[2]), 1 - 0.3 * (1 - cc[3]))
    } else adjustcolor(col_of(1), 0.3)
    polygon(c(x, rev(x)), c(num(s$hi), rev(num(s$lo))), col = band_col, border = NA)
    lines(x, num(s$y), col = col_of(1), lty = lty, lwd = lwd)
    axis(1, tcl = tcl, lwd = axlwd); value_axis(2)
  } else if (kind %in% c("box", "nbox")) {
    data <- lapply(g$series, function(s) num(s$samples))
    boxplot(data, notch = kind == "nbox", axes = FALSE, log = if (logy) "y" else "", xlab = xt, ylab = yt, names = rep("", length(data)),
            ylim = if (is.null(g$ylim)) (if (is.null(g$vlim)) NULL else num(g$vlim)) else num(g$ylim), yaxs = if (is.null(g$ylim)) "r" else "i")
    value_grid()
    cat_axis(1, seq_along(cats), cats); value_axis(2, logy)
  } else if (kind %in% c("heat", "heatp")) {
    rows <- chr(g$rows)
    m <- do.call(rbind, lapply(g$matrix, num))
    pal <- hcl.colors(64, "viridis")
    image(seq_len(ncol(m)), seq_len(nrow(m)), t(m), zlim = c(0, 10), col = pal, axes = FALSE, xlab = xt, ylab = yt,
          useRaster = kind == "heatp")
    cat_axis(1, seq_len(ncol(m)), cats); axis(2, at = seq_len(nrow(m)), labels = rows, las = 1, tcl = tcl, gap.axis = -1,
                                              lwd = axlwd)
    if (st$overlay == "values") {
      for (r in seq_len(nrow(m))) text(seq_len(ncol(m)), r, format(m[r, ], trim = TRUE, drop0trailing = TRUE),
                                       cex = fs / 12, srt = if (st$angle == "45") 45 else 0,
                                       col = ifelse(m[r, ] < 5, "white", "black"))
    }
    box()
    if (st$overlay %in% c("title-in", "title-left", "title-above", "title-same")) overlay(g)    # (the map's own title, before its key)
    op <- par(mar = c(mar[1], 0.2, mar[3], 2))
    image(1, seq(0, 10, length.out = 64), matrix(seq(0, 10, length.out = 64), nrow = 1), col = pal, axes = FALSE,
          xlab = "", ylab = "", useRaster = kind == "heatp")
    axis(4, las = 1, tcl = tcl); box()
    par(op)
    return(invisible())
  } else if (kind == "arrow") {
    tl <- sapply(g$series, function(s) num(s$tail)); hd <- sapply(g$series, function(s) num(s$head)); n <- length(cats)
    plot(NA, xlim = lim_of(c(tl, hd), g$vlim), ylim = c(0.5, n + 0.5), axes = FALSE, xlab = xt, ylab = yt, log = if (logy) "x" else "")
    arrows(tl, seq_len(n), hd, seq_len(n), length = 0.08, lwd = 1.5, col = col_of(1))
    cat_axis(2, seq_len(n), cats); value_axis(1, logy)
  } else if (kind == "dumbbell") {
    a <- num(g$series[[1]]$x); b <- num(g$series[[2]]$x); n <- length(cats)
    plot(NA, xlim = lim_of(c(a, b), g$vlim), ylim = c(0.5, n + 0.5), axes = FALSE, xlab = xt, ylab = yt, log = if (logy) "x" else "")
    segments(a, seq_len(n), b, seq_len(n), col = "grey60", lwd = 1.5)
    points(a, seq_len(n), pch = pch, cex = cex_pt, col = col_of(1)); points(b, seq_len(n), pch = pch, cex = cex_pt, col = col_of(2))
    cat_axis(2, seq_len(n), cats); value_axis(1, logy)
  } else {
    unsupported(paste("base R renderer draws no", kind))
  }
  if (bty != "n") box(bty = bty)
  if (!(kind %in% c("sc", "ln", "lm", "step", "eb"))) overlay(g)
}

for (i in seq_len(ng)) {
  if (st$layout == "inset" && i == 2) {
    par(fig = c(0.58, 0.95, 0.5, 0.92), new = TRUE, mar = c(2, 2, 0.5, 0.5))
  }
  draw(graphs[[i]], i)
}
invisible(dev.off())
