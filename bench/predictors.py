"""Page-local empirical predictors. A single suffix automaton indexes training text.
Capped variants use at most k preceding bytes. The unbounded one is retrieval.
"""


class Empirical:
    def __init__(self, pages):
        # A non-ASCII sentinel prevents a text match from spanning a page
        # boundary. Sentinels can never be predicted.
        arcs = [{}]
        link, depth, count, first = [-1], [0], [0], [-1]
        last = 0
        for position, symbol in enumerate(b'\x80'.join(pages)):
            cur = len(arcs)
            arcs.append({})
            link.append(0)
            depth.append(depth[last] + 1)
            count.append(1)
            first.append(position)
            p = last
            last = cur
            while p >= 0 and symbol not in arcs[p]:
                arcs[p][symbol] = cur
                p = link[p]
            if p < 0:
                continue
            q = arcs[p][symbol]
            if depth[q] == depth[p] + 1:
                link[cur] = q
                continue
            clone = len(arcs)
            arcs.append(arcs[q].copy())
            link.append(link[q])
            depth.append(depth[p]+1)
            first.append(first[q])
            count.append(0)
            while p >= 0 and arcs[p].get(symbol) == q:
                arcs[p][symbol] = clone
                p = link[p]
            link[q] = link[cur] = clone

        # A state is an equivalence class of substrings with the same set of
        # ending positions. Propagating occurrences down suffix links counts
        # overlapping matches. Resolve frequency ties by earliest successor.
        ordered = sorted(range(1, len(depth)), key=depth.__getitem__)
        for i in reversed(ordered):
            count[link[i]] += count[i]
        choice = bytearray(len(depth))
        for i in [0, *ordered]:
            valid = ((count[q], -first[q], sym) for sym, q in arcs[i].items() if sym < 128)
            best = max(valid, default=None)
            # When all occurrences end a page there is no valid successor.
            choice[i] = best[2] if best else choice[link[i]]
        self.arcs, self.links, self.depth, self.choice = arcs, link, depth, choice

    def generate(self, prompt, steps, k=None):
        if not prompt or not prompt.isascii() or (k is not None and k <= 0):
            raise ValueError("invalid input")
        state = used = 0
        links, depths, arcs = self.links, self.depth, self.arcs
        def extend(c):
            nonlocal state, used
            while state and c not in arcs[state]:
                state = links[state]
                used = depths[state]
            state = arcs[state].get(c, 0)
            used = used + 1 if state else 0
            if k is not None and used > k:
                used = k
                while state and depths[links[state]] >= k:
                    state = links[state]
        for c in prompt:
            extend(c)
        y = bytearray()
        for _ in range(steps):
            v = self.choice[state]
            y.append(v)
            extend(v)
        return bytes(y)
