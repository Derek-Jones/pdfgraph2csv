# render_lattice.R: draw a pdf-stress case with R's lattice package.
# Usage: Rscript --vanilla render_lattice.R SPEC.R OUT DEVICE
# DEVICE: pdf.  Exit 3 (UNSUPPORTED) for a value it cannot draw.  One plot
# a page, a frame, no legend (dims.ROUTE_CANNOT keeps the cases to these).
args <- commandArgs(trailingOnly = TRUE)
source(args[1])
out <- args[2]
device <- args[3]
unsupported <- function(why) { cat("UNSUPPORTED:", why, "\n", file = stderr()); quit(status = 3) }
suppressPackageStartupMessages(library(lattice))

st <- S$style
kind <- S$kind
num <- function(v) if (is.null(v)) numeric(0) else as.numeric(unlist(lapply(v, function(x) if (is.null(x)) NA else x)))
chr <- function(v) if (is.null(v)) character(0) else as.character(unlist(v))
if (!(kind %in% c("sc", "ln", "lm", "bar", "hbar", "box"))) unsupported(paste("lattice draws no", kind))
if (length(S$graphs) != 1) unsupported("lattice route draws one plot a page")
g <- S$graphs[[1]]
if (!is.null(g$xlim) || !is.null(g$ylim)) unsupported("axis limits")
fs <- as.numeric(st$font)
cols <- chr(st$colours)
if (!length(cols)) cols <- trellis.par.get("superpose.symbol")$col
pch <- switch(st$shape, circle = if (st$fill == "open") 1 else 16, square = if (st$fill == "open") 0 else 15,
              triangle = if (st$fill == "open") 2 else 17, diamond = if (st$fill == "open") 5 else 18,
              plus = 3, cross = 4, star = 8, 16)
cex <- as.numeric(st$msize) / 5.25
lwd <- as.numeric(st$lw) / 0.75
titles <- chr(S$axis_titles)
xt <- if (length(titles)) titles[1] else NULL
yt <- if (length(titles)) titles[2] else NULL
logy <- identical(g$yscale, "log")
if (!(g$yscale %in% c("lin", "log"))) unsupported(paste("scale", g$yscale))
cats <- gsub("\n", " ", chr(g$categories))

par_set <- list(fontsize = list(text = fs, points = 8), axis.line = list(col = "black"))
if (kind %in% c("sc", "ln", "lm")) {
  d <- do.call(rbind, lapply(seq_along(g$series), function(i) {
    s <- g$series[[i]]
    data.frame(x = num(s$x), y = num(s$y), s = factor(chr(s$name), levels = chr(g$names)))
  }))
  type <- switch(kind, sc = "p", ln = "l", lm = "b")
  p <- xyplot(y ~ x, data = d, groups = s, type = type, pch = pch, cex = cex, lwd = lwd, col = cols,
              xlab = xt, ylab = yt, scales = list(y = list(log = if (logy) 10 else FALSE), tck = c(1, 0)),
              par.settings = par_set)
} else if (kind %in% c("bar", "hbar")) {
  if (logy) unsupported("lattice bars on a log scale")
  v <- num(g$series[[1]]$y)
  d <- data.frame(c = factor(cats, levels = cats), v = v)
  if (kind == "bar") {
    p <- barchart(v ~ c, data = d, col = cols[1], border = NA, origin = 0, horizontal = FALSE,
                  xlab = xt, ylab = yt, scales = list(tck = c(1, 0)), par.settings = par_set)
  } else {
    p <- barchart(c ~ v, data = d, col = cols[1], border = NA, origin = 0, horizontal = TRUE,
                  xlab = xt, ylab = yt, scales = list(tck = c(1, 0)), par.settings = par_set)
  }
} else {
  if (logy) unsupported("lattice box plots on a log scale")
  d <- do.call(rbind, lapply(seq_along(cats), function(i) data.frame(c = cats[i], v = num(g$series[[i]]$samples))))
  d$c <- factor(d$c, levels = cats)
  p <- bwplot(v ~ c, data = d, xlab = xt, ylab = yt, scales = list(tck = c(1, 0)), par.settings = par_set)
}
if (device != "pdf") unsupported(paste("device", device))
pdf(out, width = 4.6, height = 3.3, useDingbats = FALSE)
print(p)
invisible(dev.off())
