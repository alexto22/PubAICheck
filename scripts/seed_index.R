# Inputs contain strictly integer reference seeds. No scientific data are read.
a <- commandArgs(trailingOnly=TRUE)
keys <- scan(a[1],what=integer(),quiet=TRUE)
width <- as.integer(a[3])
stopifnot(width==12, length(keys)<=25000)
RNGkind("Mersenne-Twister","Inversion","Rejection")
m <- matrix(0,ncol=length(keys),nrow=2L*width)
for(j in seq_along(keys)){
  set.seed(keys[j])
  u <- runif(width)
  set.seed(keys[j])
  m[,j] <- c(u,rnorm(width))
}
con <- file(a[2],"wb")
writeBin(as.vector(m),con,size=8L,endian="little")
close(con)
cat(R.version.string)
