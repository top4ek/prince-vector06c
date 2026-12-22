"""Run python -m tools.check_copy_heights before benchmarking copy kernels.

Model one WORLD column after strip clipping. The v6gel reference at 233048d
has entries for 5..20 rows; this checks a proposed dispatch policy, not its
assembly or timing. WORLD stores two 128-byte planes per scratch column.
"""

ROWS = 128
EMPTY = (ROWS, 0)


def span(previous, current, *, erase_pending=False):
    # build_copy_spans: a pending erase has its own previous-band copy.
    if erase_pending:
        previous = current
    start = min(previous[0], current[0]) & ~3
    end = max(previous[1], current[1])
    return start, max(0, (end - start + 3) // 4)


def dispatch(start, groups):
    # Use the existing four-row loop for the only sub-table remainder.
    while groups:
        count = min(groups, 5)
        yield start, count * 4
        start += count * 4
        groups -= count


def check(previous, current, expected, *, erase_pending=False):
    start, groups = span(previous, current, erase_pending=erase_pending)
    copied = []
    for offset, height in dispatch(start, groups):
        if height != 4 and not 5 <= height <= 20:
            raise AssertionError((offset, height))
        copied.extend(range(offset, offset + height))
    # Compare ordered byte addresses, so even duplicate writes are observable.
    if copied != expected:
        raise AssertionError((previous, current, erase_pending, copied, expected))
    return len(copied)


def main():
    heights = set()
    intervals = disjoint = 0
    check(EMPTY, EMPTY, [])
    for lo in range(ROWS):
        for hi in range(lo + 1, ROWS + 1):
            # Include every possible clipped endpoint. Independently enumerate
            # the unrestricted copy's four-byte groups intersecting [lo, hi).
            expected = [row for row in range(ROWS)
                        if row // 4 >= lo // 4 and row // 4 <= (hi - 1) // 4]
            bounds = lo, hi
            heights.add(check(EMPTY, bounds, expected))
            check(bounds, EMPTY, expected)
            check(bounds, EMPTY, [], erase_pending=True)
            intervals += 1
            if hi - lo >= 3:
                left, right = (lo, lo + 1), (hi - 1, hi)
                check(left, right, expected)
                check(right, left, expected)
                check(left, right, expected[-4:], erase_pending=True)
                disjoint += 1

    # Negative control: restore a departed full-height column from a zero
    # underlay. A clamped copy leaves both plane tails on the screen.
    screen = bytearray([255] * (2 * ROWS))
    for base in (0, ROWS):
        screen[base:base + 20] = bytes(20)
    stale = screen.count(255)
    for start, height in dispatch(*span((0, ROWS), EMPTY)):
        for base in (0, ROWS):
            screen[base + start:base + start + height] = bytes(height)
    if stale != 2 * (ROWS - 20) or any(screen):
        raise AssertionError('departure control failed')
    print(f'{intervals} intervals, {disjoint} disjoint envelopes, {len(heights)} heights')
    print(f'First below table: {min(heights)}; first truncated: {min(h for h in heights if h > 20)}')
    print(f'{ROWS}-row departure, stale bytes: clamp={stale}, exact=0')


if __name__ == '__main__':
    main()
