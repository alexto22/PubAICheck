# The reference builder receives a count only. It never sees an article or a cell.
arg <- commandArgs(trailingOnly=TRUE)
N <- as.integer(arg[[1]])
stopifnot(length(N)==1, !is.na(N), N>=1L, N<=1000000L)
RNGkind("Mersenne-Twister","Inversion","Rejection")
out <- file("/dev/stdout","wb",raw=TRUE)
for (i in seq(0L,N-1L,by=1024L)) {
  v <- vapply(i:min(N-1L,i+1023L),function(s){set.seed(s);runif(512L)},numeric(512L))
  writeBin(as.vector(v),out,size=8L,endian='little')
}
close(out)
