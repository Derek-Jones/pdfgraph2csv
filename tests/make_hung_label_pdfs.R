# Re-creates tests/data/ggplot-hung-numbers.pdf and ggplot-hung-names.pdf
# (needs R and ggplot2): x labels turned without hjust, which ggplot2 hangs
# by the middle of their upper edge, so that half their length rises over
# the axis line; no tick marks.  The values plotted are the ground truth of
# the *.truth.csv files.  Run in the folder tests/data; only needed if the
# files are lost.
library(ggplot2)
look <- function(angle) theme_grey(11) + theme(axis.ticks.x = element_blank(), axis.line = element_line(), panel.grid.major.x = element_blank(),
                                               axis.text.x = element_text(angle = angle))
numbers <- data.frame(x = c(156, 372, 564, 744, 1056), y = c(2, 5, 3, 7, 6))
ggsave("ggplot-hung-numbers.pdf", ggplot(numbers, aes(x, y)) + geom_point() + look(45) +
       scale_x_continuous(limits = c(0, 1200), breaks = seq(0, 1200, 200)), width = 5, height = 4)
words <- c("Go", "Kotlin", "C", "JavaScript", "R", "TypeScript")
names <- data.frame(n = factor(words, levels = words), y = c(3, 5, 2, 7, 4, 6))
ggsave("ggplot-hung-names.pdf", ggplot(names, aes(n, y)) + geom_point() + look(60), width = 5, height = 4)
