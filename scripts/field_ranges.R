# Additional short public reference sequences, without case inputs.
arg <- commandArgs(trailingOnly=TRUE)
N <- as.integer(arg[[1]])
stopifnot(length(N)==1, !is.na(N), N>=1L, N<=10000000L)
RNGkind("Mersenne-Twister","Inversion","Rejection")
stopifnot(length(arg) %in% c(1L, 3L))
first <- if (length(arg)==3L) as.integer(arg[[3]]) else 0L
stopifnot(first >= 0L, first + N <= 10000000L)
dest <- if (length(arg)==3L) arg[[2]] else "/dev/stdout"
if (length(arg)==3L) stopifnot(!file.exists(dest))
out <- file(dest, "wb", raw=TRUE)
for (i in seq(0L,N-1L,by=4096L)) {
  v <- vapply(i:min(N-1L,i+4095L),function(s){set.seed(first+s);runif(96L)},numeric(96L))
  writeBin(as.vector(v),out,size=8L,endian='little')
}
close(out)
