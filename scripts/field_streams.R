# Deterministic public reference grid only. This process never receives study measurements.
args <- commandArgs(trailingOnly=TRUE)
keys <- scan(args[1],what=integer(),quiet=TRUE)
n <- as.integer(args[3])
stopifnot(n>0,n<=16384,length(keys)*n<=4000000)
RNGkind("Mersenne-Twister","Inversion","Rejection")
out <- file(args[2],"wb")
for(s in keys){
  set.seed(s)
  writeBin(runif(n),out,size=8L,endian="little")
  set.seed(s)
  writeBin(rnorm(n),out,size=8L,endian="little")
  set.seed(s)
  invisible(runif(1))
  writeBin(rnorm(n),out,size=8L,endian="little")
}
close(out)
