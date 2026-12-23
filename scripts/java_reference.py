"""Fixed java.util.Random comparison streams for statistical screening.

The sequence convention follows Oracle's Java SE specification for Random,
nextDouble and nextGaussian. There is no Java dependency at scan time.
https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/util/Random.html
"""
import numpy as np


UNIFORM = "java.util.Random.nextDouble"
NORMAL = "java.util.Random.nextGaussian"


def draw(seeds, length):
    """Return two seed-by-position arrays, each starting at the given initializer.

    Uniform values use Java's specified pair of draws. Gaussian pairs retain
    their original order, including the cached second variate. NumPy's log can
    differ from StrictMath.log in the last few floating-point bits.
    """
    seeds = tuple(seeds)
    if not seeds or not 1 <= length <= 16384 or len(seeds) * length > 4_000_000:
        raise ValueError("Use a bounded, nonempty statistical reference table")
    multiplier = np.uint64(25214903917)
    mask = np.uint64((1 << 48) - 1)
    state = (np.array([int(s) & int(mask) for s in seeds], dtype=np.uint64) ^ multiplier)

    def uniform_column():
        nonlocal state
        state = (state * multiplier + np.uint64(11)) & mask
        high = state >> 22
        state = (state * multiplier + np.uint64(11)) & mask
        return ((high << 27) + (state >> 21)).astype(np.float64) * (2.0 ** -53)

    pairs = (length + 1) // 2
    uniform = np.empty((len(state), 2 * pairs))
    normal = np.empty_like(uniform)
    filled = np.zeros(len(state), dtype=np.int64)
    j = 0
    while j < pairs or (filled < pairs).any():
        a, b = uniform_column(), uniform_column()
        if j < pairs:
            uniform[:, 2*j] = a
            uniform[:, 2*j + 1] = b
        x, y = 2*a - 1, 2*b - 1
        squared = x*x + y*y
        keep = np.flatnonzero((squared > 0) & (squared < 1) & (filled < pairs))
        radius = squared[keep]
        factor = np.sqrt(-2 * np.log(radius) / radius)
        dest = 2 * filled[keep]
        normal[keep, dest] = x[keep] * factor
        normal[keep, dest + 1] = y[keep] * factor
        filled[keep] += 1
        j += 1
        if j > 8 * pairs + 128:
            raise ArithmeticError("Reference generation exceeded the rejection limit")
    return uniform[:, :length], normal[:, :length]
