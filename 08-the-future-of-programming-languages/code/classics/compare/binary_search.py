"""binary_search.py -- the Python twin of ../binary_search.mus."""


def binary_search(xs, target):
    lo, hi, steps = 0, len(xs) - 1, 0
    while lo <= hi:
        steps += 1
        mid = (lo + hi) // 2  # Mustard's Int / Int is floor division
        if xs[mid] == target:
            return [mid, steps]
        if xs[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return [-1, steps]


xs = [i * 3 for i in range(1000)]
for t in [0, 3, 2997, 1500, 1501, 42, -5, 3000]:
    found = binary_search(xs, t)
    print("find " + str(t) + ": index " + str(found[0]) + " after " + str(found[1]) + " steps")
