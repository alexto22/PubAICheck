# Emit one local reference stream. No study data, packages or user startup code.
args=commandArgs(trailingOnly=TRUE)
n=as.integer(args[1])
method=args[2]
RNGkind("Mersenne-Twister","Inversion","Rejection")
cat(R.version.string,"\n",sep="")
for (s in as.integer(args[-(1:2)])) {
  set.seed(s)
  if (method=="R.rnorm_after_runif") invisible(runif(1))
  z=if(method=="R.runif")runif(n) else rnorm(n)
  cat(sprintf("%.17g",z),sep=" ")
  cat("\n")
}
