"""Numerical reference for an MT19937 / 256-layer normal generator.

This is a local mathematical implementation, without MATLAB Runtime, exported
tables or vendor code. The 5489 initializer agrees with the published default
randn example at printed precision. This does not identify a package or version.
"""

from functools import lru_cache
from math import copysign, erfc, exp, log, pi, sqrt
import numpy as np
from scipy.optimize import brentq

VERSION = "MT19937, 256 equal-area normal layers, 53-bit signed coordinate, local v1"
NAME = "MT19937.ziggurat256"


def density(x):
    return exp(-x * x / 2)


def layers(radius):
    """Integrate the last rectangle and its right tail. Construct the rest inwards."""
    mass = radius * density(radius) + sqrt(pi / 2) * erfc(radius / sqrt(2))
    widths = [mass / density(radius), radius]
    for _ in range(254):
        last = widths[-1]
        widths.append(sqrt(-2 * log(density(last) + mass / last)))
    return [0.0, *reversed(widths)], mass


@lru_cache(maxsize=1)
def boundaries():
    def closure(radius):
        widths, area = layers(radius)
        return 1 - density(widths[1]) - area / widths[1]

    radius = brentq(closure, 3.654, 3.66, xtol=1.0e-15)
    if abs(closure(radius)) > 1e-11:
        raise ArithmeticError("Normal layer area mismatch")
    return tuple(layers(radius)[0])


def draw(seed, n):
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

    out = np.empty(n)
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
        out[i] = x
        i += 1
    return out
