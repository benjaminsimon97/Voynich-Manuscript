"""The key search: numba code for a language model, a score in bits, and simulated annealing.

A key sends every written sign (or sign group) to one letter, or to nothing. Several
signs may share a letter. The score is the number of bits needed to write down the
cipher text if the key were true:

    bits for the letters under the language model
  + bits for choosing which of a letter's signs was written
  + bits for saying where the meaningless signs are.

The second term is what stops the search from sending everything to a few common letters.
"""
import math

import numpy as np
from numba import njit

CTX = 3                         # letters of context (a four-letter model)


class Model:
    """Interpolated four-letter model. The last symbol is the space."""

    def __init__(self, words, alphabet, spaces=True):
        self.alphabet = alphabet
        index = {c: i for i, c in enumerate(alphabet)}
        k = len(alphabet) + 1
        text = []
        for w in words:
            text += [index[c] for c in w]
            if spaces:
                text.append(k - 1)
        s = np.array(text, dtype=np.int64)
        p = np.full(k, 1.0 / k)
        for order in range(1, CTX + 2):                 # Witten-Bell smoothing, order by order
            code = np.zeros(len(s) - order + 1, dtype=np.int64)
            for j in range(order):
                code = code * k + s[j:len(s) - order + 1 + j]
            count = np.bincount(code, minlength=k**order).reshape(-1, k).astype(float)
            total, kinds = count.sum(1, keepdims=True), (count > 0).sum(1, keepdims=True)
            lower = np.tile(p, (k, 1)) if order > 1 else p[None]
            if order > 1:
                lower = np.tile(p.reshape(-1, k), (k, 1))
            p = (count + kinds * lower) / np.maximum(total + kinds, 1)
            p = np.where(total + kinds > 0, p, lower)
        self.cost = (-np.log2(np.maximum(p, 1e-7))).astype(np.float32).ravel()
        self.k = k
        self.spaces = spaces


@njit(cache=True)
def stream_bits(text, key, cost, k):
    """Language bits for the whole text. key[u] = letter, -1 = no meaning."""
    a = b = c = k - 1
    total = 0.0
    for u in text:
        x = key[u]
        if x < 0:
            continue
        total += cost[((a * k + b) * k + c) * k + x]
        a, b, c = b, c, x
    return total


@njit(cache=True)
def channel_bits(key, counts, k):
    """Bits for choosing signs, given the letters, and for placing the meaningless signs."""
    letter = np.zeros(k + 1)
    n = 0.0
    for u in range(len(key)):
        letter[key[u]] += counts[u]                     # -1 is the last cell
        n += counts[u]
    total = 0.0
    for u in range(len(key)):
        if counts[u] > 0:
            total += counts[u] * math.log2(letter[key[u]] / counts[u])
    nulls = letter[k]
    if nulls > 0:
        total += nulls * math.log2(n / nulls)
        if n > nulls:
            total += (n - nulls) * math.log2(n / (n - nulls))
    return total


@njit(cache=True)
def _change(text, key, new, cost, k, starts, places, u, v):
    """Change in language bits if signs u and v take the letters in new[]."""
    n = len(text)
    i, iend = starts[u], starts[u + 1]
    j, jend = (starts[v], starts[v + 1]) if v != u else (0, 0)
    done = -1                                            # last position already rescored
    diff = 0.0
    while i < iend or j < jend:
        if j >= jend or (i < iend and places[i] < places[j]):
            p = places[i]
            i += 1
        else:
            p = places[j]
            j += 1
        if p <= done:
            continue
        # letters before p, under both keys (they agree on the last CTX letters unless a changed sign is near)
        a0 = b0 = c0 = a1 = b1 = c1 = k - 1
        got = 0
        q = p - 1
        while q >= 0 and got < 3:
            x = key[text[q]]
            if x >= 0:
                if got == 0:
                    c0 = x
                elif got == 1:
                    b0 = x
                else:
                    a0 = x
                got += 1
            q -= 1
        got = 0
        q = p - 1
        while q >= 0 and got < 3:
            x = new[text[q]]
            if x >= 0:
                if got == 0:
                    c1 = x
                elif got == 1:
                    b1 = x
                else:
                    a1 = x
                got += 1
            q -= 1
        q = p
        same = 0
        while q < n and same < 3:
            t = text[q]
            x0, x1 = key[t], new[t]
            if x0 >= 0:
                diff -= cost[((a0 * k + b0) * k + c0) * k + x0]
                a0, b0, c0 = b0, c0, x0
            if x1 >= 0:
                diff += cost[((a1 * k + b1) * k + c1) * k + x1]
                a1, b1, c1 = b1, c1, x1
            if t == u or t == v:
                same = 0
            elif x0 >= 0:
                same += 1
            q += 1
        done = q - 1
    return diff


@njit(cache=True)
def anneal(text, counts, starts, places, fixed, start_key, cost, k, letters, nulls, steps, hot, cold, seed):
    """One run. Returns the best key and its score in bits.

    fixed[u] = 1 keeps a sign as it is (the written space). letters = how many symbols a
    sign may become. nulls = 1 lets signs mean nothing.
    """
    np.random.seed(seed)
    key = start_key.copy()
    new = key.copy()
    free = np.where(fixed == 0)[0]
    if len(free) < 2:
        return key, 0.0
    lang, chan = stream_bits(text, key, cost, k), channel_bits(key, counts, k)
    best, best_key = lang + chan, key.copy()
    for step in range(steps):
        temp = hot * (cold / hot) ** (step / steps)
        u = free[np.random.randint(len(free))]
        v = u
        r = np.random.random()
        if r < 0.3:                                      # two signs trade letters
            v = free[np.random.randint(len(free))]
            if key[v] == key[u]:
                continue
            new[u], new[v] = key[v], key[u]
        elif r < 0.33:                                   # two letters trade all their signs
            x, y = np.random.randint(letters), np.random.randint(letters)
            if x == y:
                continue
            for w in free:
                if key[w] == x:
                    new[w] = y
                elif key[w] == y:
                    new[w] = x
            l2 = stream_bits(text, new, cost, k)
            c2 = channel_bits(new, counts, k)
            if l2 + c2 < lang + chan or np.random.random() < math.exp((lang + chan - l2 - c2) / temp):
                lang, chan = l2, c2
                key[:] = new
                if lang + chan < best:
                    best = lang + chan
                    best_key[:] = key
            else:
                new[:] = key
            continue
        else:                                            # one sign takes another letter
            x = np.random.randint(letters + nulls)
            if x == letters:
                x = -1
            if x == key[u]:
                continue
            new[u] = x
        d = _change(text, key, new, cost, k, starts, places, u, v)
        c2 = channel_bits(new, counts, k)
        total = d + c2 - chan
        if total < 0 or np.random.random() < math.exp(-total / temp):
            key[u], key[v] = new[u], new[v]
            lang += d
            chan = c2
            if lang + chan < best - 1e-6:
                best = lang + chan
                best_key[:] = key
        else:
            new[u], new[v] = key[u], key[v]
    return best_key, stream_bits(text, best_key, cost, k) + channel_bits(best_key, counts, k)


class Coded:
    """A text as sign numbers, with the lookup tables the search needs."""

    def __init__(self, text, size):
        self.text = np.asarray(text, dtype=np.int32)
        self.size = size
        self.counts = np.bincount(self.text, minlength=size).astype(np.float64)
        self.places = np.argsort(self.text, kind="stable").astype(np.int32)
        self.starts = np.concatenate([[0], np.cumsum(self.counts)]).astype(np.int64)


def solve(coded, model, fixed_space, may_be_space, nulls, steps, seed, restarts=1):
    """Best key of several runs. fixed_space: number of the sign that is the space, or -1."""
    rng = np.random.default_rng(seed)
    letters = model.k if may_be_space else model.k - 1
    fixed = np.zeros(coded.size, dtype=np.int8)
    best = (math.inf, None)
    n = len(coded.text)
    for _ in range(restarts):
        key = rng.integers(0, letters, coded.size).astype(np.int64)
        if fixed_space >= 0:
            key[fixed_space], fixed[fixed_space] = model.k - 1, 1
        key, bits = anneal(coded.text, coded.counts, coded.starts, coded.places, fixed, key, model.cost, model.k,
                           letters, int(nulls), steps, 0.02 * n, 0.0002 * n, int(rng.integers(2**31)))
        if bits < best[0]:
            best = (bits, key)
    return best[1], best[0]
