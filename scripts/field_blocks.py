"""Stream the same numerical reference in bounded blocks."""
from math import copysign,log
from normal_reference import density,boundaries
import numpy as np

def block_draws(seed, n, block_size=1<<18):
    """Start at the explicit MT initializer, independent of session state."""
    rng = np.random.RandomState(seed)
    w = boundaries()

    def words():
        while True:
            yield from rng.randint(0, 2**32, size=4096, dtype=np.uint32).tolist()

    it = words()

    def uniform():
        # Open unit interval from independent 27- and 26-bit portions.
        while True:
            numerator = ((next(it) >> 5) << 26) + (next(it) >> 6)
            if numerator:
                return numerator * 2.0**-53

    out = np.empty(min(n, block_size))
    i = 0
    while i < n:
        first, last = next(it), next(it)
        layer = 1 + (last >> 24)
        fraction = ((first >> 3) << 24) | (last & 0xFFFFFF)
        x = (fraction * 2.0**-52 - 1) * w[layer]
        if abs(x) > w[layer - 1]:
            if layer == 256:
                while True:
                    extension = -log(uniform()) / w[255]
                    if -2 * log(uniform()) > extension * extension:
                        break
                x = copysign(w[255] + extension, x)
            else:
                low = density(w[layer])
                height = low + uniform() * (density(w[layer - 1]) - low)
                if height >= density(x):
                    continue
        out[i % block_size] = x
        i += 1
        if i % block_size == 0:
            yield out
            out = np.empty(min(n-i,block_size))
    if i % block_size:
        yield out
