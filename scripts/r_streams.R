# Generate public deterministic reference streams only. No case material is read.
args <- as.integer(commandArgs(trailingOnly=TRUE))
n <- args[1]
RNGkind("Mersenne-Twister", "Inversion", "Rejection")
cat(R.version.string, "\n", sep="")
for (s in args[-1]) {
  set.seed(s)
  cat(sprintf("%.17g", rnorm(n)), sep=" ")
  cat("\n")
  set.seed(s)
  cat(sprintf("%.17g", runif(n)), sep=" ")
  cat("\n")
}
