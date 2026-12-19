# Additional short public reference sequences, without case inputs.
arg <- commandArgs(trailingOnly=TRUE)
N <- as.integer(arg[[1]])
stopifnot(length(N)==1, !is.na(N), N>=1L, N<=10000000L)
RNGkind("Mersenne-Twister","Inversion","Rejection")
out <- file("/dev/stdout","wb",raw=TRUE)
for (i in seq(0L,N-1L,by=4096L)) {
  v <- vapply(i:min(N-1L,i+4095L),function(s){set.seed(s);runif(96L)},numeric(96L))
  writeBin(as.vector(v),out,size=8L,endian='little')
}
close(out)
