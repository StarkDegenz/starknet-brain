"""NumPy integer reference. No PyTorch dependency and no floating activation math.

Every forward derives its states from the exported model and input bytes. A
generation batch owns its temporary KV cache. No hidden-state input is exposed.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from .export import load_integer
else:
    from export import load_integer


CONTEXT = 256
HEADS = 4
DIM = 32
VOCAB = 128
D = HEADS * DIM
_POW4 = np.array([4**n for n in range(1, 32)], dtype=np.int64)


def _check_ids(ids):
    ids = np.asarray(ids)
    if (ids.dtype.kind not in 'iu' or ids.ndim != 2 or ids.shape[0] == 0
            or not 1 <= ids.shape[1] <= CONTEXT
            or ids.min() < 0 or ids.max() >= VOCAB):
        raise ValueError('expected a nonempty integer B x T array, T<=256, IDs 0..127')
    return ids.astype(np.int32, copy=False)


class Reference:
    """The logit of class i is the output integer times 2**logit_exp."""
    logit_exp = -10

    def __init__(self, folder):
        self.config, self.act, parameters, tables = load_integer(Path(folder))
        if self.config not in ('D-S', 'PKM-T'):
            raise ValueError('unsupported architecture')
        self.layers = 4 if self.config == 'D-S' else 2
        self.exp2 = np.array(tables['exp2'], dtype=np.int32)
        self.rsqrt = np.array(tables['rsqrt'], dtype=np.int64)
        self.w = {}
        self.e = {}
        self.mat = {}
        for name, (q, exps) in parameters.items():
            w = np.asarray(q, dtype=np.int32)
            self.w[name] = w
            self.e[name] = np.asarray(exps, dtype=np.int32)
            if w.ndim == 2 and name not in ('position.weight', 'blocks.1.ff.values.weight'):
                self.mat[name] = w.T.copy()
        if self.config == 'PKM-T':
            # A row's aligned representation depends solely on the row, its
            # exponent and the common activation scale. Materialize once on
            # export load. Each generated token gathers exactly 16 value rows.
            keys = 'blocks.1.ff.subkeys'
            vals = 'blocks.1.ff.values'
            shifts = self.e[keys].reshape(2, 256, 1) - self.act[keys]
            self.bank = self._clip(self._shift(self.w[keys], shifts)).swapaxes(-1, -2).copy()
            name = vals + '.weight'
            shifts = self.e[name].reshape(-1, 1) - self.act[vals]
            self.aligned_values = self._clip(self._shift(self.w[name], shifts))

    def logits(self, ids):
        """Integer logits at all positions with causal masking and zero-based positions."""
        ids = _check_ids(ids)
        t = ids.shape[1]
        idx = np.arange(t, dtype=np.int32)
        return self._forward(ids, idx, None, 0, idx[:, None] >= idx[None, :], False)

    def last_logits(self, ids):
        """Only the final position, with identical causal semantics."""
        ids = _check_ids(ids)
        idx = np.arange(ids.shape[1], dtype=np.int32)
        return self._forward(ids, idx, None, 0, idx[:, None] >= idx[None, :], True)[:, 0]

    def _batch(self, prompts, steps):
        count = len(prompts)
        width = max(map(len, prompts))
        # Keep learned absolute positions local to the prompt, never to the pad.
        tokens = np.zeros((count, width + steps), dtype=np.int32)
        starts = np.empty((count, 1), dtype=np.int32)
        for i, prompt in enumerate(prompts):
            begin = width - len(prompt)
            starts[i, 0] = begin
            tokens[i, begin:width] = np.frombuffer(prompt, dtype=np.uint8)
        size = min(width + steps - 1, CONTEXT)
        pos = np.arange(size, dtype=np.int32)[None, :] - starts
        live = (pos >= 0)[:, None, None, :]
        caches = [np.empty((2, count, HEADS, size, DIM), dtype=np.int32)
                  for _ in range(self.layers)]
        causal = np.tri(width, dtype=np.bool_)
        # Every padded query can see its own diagonal, but no real query sees it.
        mask = (live[..., :width] & causal) | np.eye(width, dtype=np.bool_)
        y = self._forward(tokens[:, :width], np.maximum(pos[:, :width], 0), caches, 0,
                          mask, True)
        tokens[:, width] = y[:, 0].argmax(axis=-1)
        for j in range(width, size):
            y = self._forward(tokens[:, j:j+1], pos[:, j:j+1], caches, j,
                              live[..., :j+1], True)
            tokens[:, j+1] = y[:, 0].argmax(axis=-1)
        # Once the context rolls, learned positions change. Recompute the new
        # prefix instead of shifting stale keys and values. Frozen suites fit
        # entirely in the cached path.
        if size < width + steps - 1:
            del caches
            idx = np.arange(CONTEXT, dtype=np.int32)
            for j in range(CONTEXT + 1, width + steps):
                offsets = np.maximum(0, starts - (j - CONTEXT))
                positions = idx[None, :] - offsets
                mask = ((positions >= 0)[:, None, None, :] & np.tri(CONTEXT, dtype=np.bool_))
                mask |= np.eye(CONTEXT, dtype=np.bool_)
                y = self._forward(tokens[:, j-CONTEXT:j], np.maximum(positions, 0),
                                  None, 0, mask, True)
                tokens[:, j] = y[:, 0].argmax(axis=-1)
        return [v.tobytes() for v in tokens[:, width:].astype(np.uint8)]

    def generate_many(self, prompts, steps=160):
        """Greedy bytes in original order. Lower byte wins an exact tie."""
        prompts = tuple(prompts)
        if type(steps) is not int or not 1 <= steps <= CONTEXT:
            raise ValueError('expected 1..256 continuation steps')
        if any(type(q) is not bytes or not 1 <= len(q) <= CONTEXT or not q.isascii()
               for q in prompts):
            raise ValueError('expected ASCII byte prompts of length 1..256')
        if not prompts:
            return []
        width = max(map(len, prompts))
        # Bound prefills and full-width attention without changing predictions.
        chunk = min(800, 24000 // width, 2000000 // (width * width))
        if width + steps - 1 > CONTEXT:
            chunk = min(chunk, 16)
        result = []
        for i in range(0, len(prompts), chunk):
            result.extend(self._batch(prompts[i:i+chunk], steps))
        return result

    def generate(self, prompt, steps=160):
        return self.generate_many((prompt,), steps)[0]

    @staticmethod
    def _shift(values, k):
        """Scale by 2**k, with ties to +infinity on right shifts."""
        if np.isscalar(k):
            k = int(k)
            if k == 0:
                return values
            # The scalar shifts are on bounded values. Widen if left shifting.
            if k > 0:
                return values.astype(np.int64, copy=False) << k
            return (values.astype(np.int64, copy=False) + (1 << (-k - 1))) >> -k
        # The bias is zero for k >= 0. No negative shift operands.
        v = values.astype(np.int64, copy=False)
        r = np.maximum(-k, 0)
        bias = (np.int64(1) << r) >> 1
        return ((v + bias) >> r) << np.maximum(k, 0)

    @staticmethod
    def _clip(values):
        return np.clip(values, -127, 127).astype(np.int32, copy=False)

    def _embed(self, path, ids, dst):
        name = path + '.weight'
        shift = self.e[name].reshape(-1)[ids] - dst
        return self._shift(self.w[name][ids], shift[..., None])

    def _linear(self, path, x, src, *, residual=None, residual_exp=None, readout=False):
        name = path + '.weight'
        dst = self.logit_exp if readout else self.act[path]
        # Both inputs int32, OI weight transposed to contiguous IO once.
        # Absolute bound 512 × 127² = 8,258,048 before per-channel scaling.
        dot = np.einsum('...i,io->...o', x, self.mat[name], dtype=np.int32, optimize=False)
        y = self._shift(dot, self.e[name].reshape(-1) + (src - dst))
        if readout:
            return y.astype(np.int32)
        if residual is not None:
            y += self._shift(residual, residual_exp - dst)
        return self._clip(y)

    def _norm(self, path, x):
        name = path + '.weight'
        z = np.maximum(1, 2 * np.sum(x*x, axis=-1, keepdims=True, dtype=np.int64)
                       + self.act['eps:' + path])
        # Exact floor(log4(z)) using powers of four as integer boundaries.
        s = np.searchsorted(_POW4, z, side='right').astype(np.int32)
        shift = 14 - 2*s
        a = (z << np.maximum(shift, 0)) >> np.maximum(-shift, 0)
        u = self.rsqrt[(a - 16384) // 192]
        # a and u are Q14, so a*u*u is Q42. One fixed-point Newton step.
        v = (u * ((3 << 42) - a*u*u) + (1 << 42)) >> 43
        out_shift = 4 - s - 14 + self.e[name].reshape(-1) - self.act[path]
        return self._clip(self._shift(x * v * self.w[name], out_shift))

    def _prob(self, scores, shift, factor=1, mask=None):
        """Integer base-2 lookup followed by integer Q9 normalization."""
        if mask is None:
            maximum = scores.max(axis=-1, keepdims=True)
        else:
            maximum = scores.max(axis=-1, keepdims=True, where=mask, initial=-2147483648)
        delta = maximum - scores
        if factor != 1:
            delta *= factor
        index = np.clip(self._shift(delta, shift), 0, 255)
        weight = self.exp2[index]
        if mask is not None:
            weight *= mask
        den = weight.sum(axis=-1, keepdims=True, dtype=np.int32)
        return (weight * 512 + den // 2) // den

    def _attention(self, path, x, src, cache, at, mask):
        b, t, _ = x.shape
        y = self._linear(path + '.qkv', x, src)
        eq = self.act[path + '.qkv']
        q, k, v = y.reshape(b, t, 3, HEADS, DIM).transpose(2, 0, 3, 1, 4)
        if cache is not None:
            cache[0, :, :, at:at+t, :] = k
            cache[1, :, :, at:at+t, :] = v
            k, v = cache[:, :, :, :at+t, :]
        dots = np.einsum('bhtd,bhsd->bhts', q, k, dtype=np.int32, optimize=False)
        prob = self._prob(dots, 2*eq + 2, mask=mask)
        mix = np.einsum('bhts,bhsd->bhtd', prob, v, dtype=np.int32, optimize=False)
        mix = self._clip((mix + 256) >> 9)
        return mix.transpose(0, 2, 1, 3).reshape(b, t, D)

    @staticmethod
    def _select(scores):
        # Descending and stable, retaining lower original index for exact ties.
        ids = np.argsort(-scores, axis=-1, kind='stable')[..., :16].copy()
        return np.take_along_axis(scores, ids, axis=-1), ids

    def _memory(self, path, x, src):
        query = self._linear(path + '.query', x, src)
        eq = self.act[path + '.query']
        ek = self.act[path + '.subkeys']
        parts = []
        for bank, q in enumerate(np.split(query, 2, axis=-1)):
            scores = np.einsum('...i,io->...o', q, self.bank[bank], dtype=np.int32,
                               optimize=False)
            parts.append(self._select(scores))
        (a, ia), (b, ib) = parts
        joint = (a[..., :, None] + b[..., None, :]).reshape(*x.shape[:-1], 256)
        best, pair = self._select(joint)
        slots = (256 * np.take_along_axis(ia, pair // 16, axis=-1)
                 + np.take_along_axis(ib, pair % 16, axis=-1))
        prob = self._prob(best, eq + ek, factor=23)
        values = self.aligned_values[slots]
        mix = np.einsum('...i,...id->...d', prob, values, dtype=np.int32, optimize=False)
        return self._clip((mix + 256) >> 9)

    def _forward(self, ids, pos, caches, at, mask, last):
        ex = self.act['embed']
        x = self._clip(self._embed('token', ids, ex) + self._embed('position', pos, ex))
        for i in range(self.layers):
            path = 'blocks.' + str(i)
            n1 = path + '.n1'
            n2 = path + '.n2'
            att = path + '.attn'
            ff = path + '.ff'
            cache = None if caches is None else caches[i]
            y = self._attention(att, self._norm(n1, x), self.act[n1], cache, at, mask)
            x = self._linear(att + '.out', y, self.act[att + '.qkv'],
                             residual=x, residual_exp=ex)
            ex = self.act[att + '.out']
            y = self._norm(n2, x)
            if i == 1 and self.config == 'PKM-T':
                mix = self._memory(ff, y, self.act[n2])
                mid_exp = self.act[ff + '.values']
                out = ff + '.project'
            else:
                up = self._linear(ff + '.up', y, self.act[n2])
                mid_exp = self.act[ff + '.square']
                relu = np.maximum(up, 0)
                # With int8 inputs relu**2 <= 16,129, so int32 saturation
                # cannot be reached before requantizing to signed int8 range.
                mix = self._clip(self._shift(relu * relu, 2*self.act[ff + '.up'] - mid_exp))
                out = ff + '.down'
            x = self._linear(out, mix, mid_exp, residual=x, residual_exp=ex)
            ex = self.act[out]
        tail = self._norm('norm', x[:, -1:] if last else x)
        return self._linear('token', tail, self.act['norm'], readout=True)


def check(manifest):
    """Replay only the fixed synthetic canary. Do not touch the frozen test set."""
    root = Path(__file__).resolve().parents[1]
    entries = json.loads(Path(manifest).read_bytes())['exports']
    if not isinstance(entries, list) or not entries:
        raise ValueError('missing export list')
    seen = set()
    for entry in entries:
        folder = (root / entry['path']).resolve()
        if not folder.is_relative_to(root) or folder in seen:
            raise ValueError('invalid or duplicate export path')
        seen.add(folder)
        ref = Reference(folder)
        digest = hashlib.sha256(ref.generate(b'0123456789')).hexdigest()
        if digest != entry['canary']:
            raise ValueError('integer canary differs')
        print('LOCAL PASS', ref.config, folder.relative_to(root), digest)
    print('LOCAL PASS integer canaries', len(entries))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', required=True, type=Path)
    check(parser.parse_args().check)
