"""Count only the existing ambiguous controls from an isolated fixture process."""


def match_counts(nodes, roots, bounds):
    # 9 means nine or more. No accessible text, coordinates, object address or
    # exception message leaves this function. Proxy identity is not node identity.
    selected = nodes[:8]
    rects = []
    for node in selected:
        try:
            rect = tuple(bounds(node))
            if len(rect) == 4 and all(type(v) is int for v in rect):
                rects.append(rect)
        except Exception:
            pass  # The exact original ambiguity remains a failure.
    return (min(9, roots), min(9, len(nodes)), len(selected), len({id(n) for n in selected}),
            len(rects), len(set(rects)), sum(w <= 0 or h <= 0 for _, _, w, h in rects))
