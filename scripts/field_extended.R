# The reference builder receives a count only. It never sees an article or a cell.
arg <- commandArgs(trailingOnly=TRUE)
N <- as.integer(arg[[1]])
stopifnot(length(N)==1, !is.na(N), N>=1L, N<=1000000L)
RNGkind("Mersenne-Twister","Inversion","Rejection")
stopifnot(length(arg) %in% c(1L, 3L))
first <- if (length(arg)==3L) as.integer(arg[[3]]) else 0L
stopifnot(first >= 0L, first + N <= 1000000L)
dest <- if (length(arg)==3L) arg[[2]] else "/dev/stdout"
if (length(arg)==3L) stopifnot(!file.exists(dest))
out <- file(dest, "wb", raw=TRUE)
for (i in seq(0L,N-1L,by=1024L)) {
  v <- vapply(i:min(N-1L,i+1023L),function(s){set.seed(first+s);runif(512L)},numeric(512L))
  writeBin(as.vector(v),out,size=8L,endian='little')
}
close(out)
