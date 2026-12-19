"""merge_sort.py -- the Python twin of ../merge_sort.mus."""


def merge(a, b):
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        if a[i] <= b[j]:
            out.append(a[i])
            i += 1
        else:
            out.append(b[j])
            j += 1
    out.extend(a[i:])
    out.extend(b[j:])
    return out


def merge_sort(xs):
    if len(xs) <= 1:
        return xs
    mid = len(xs) // 2
    return merge(merge_sort(xs[:mid]), merge_sort(xs[mid:]))


seed = 42
data = []
for _ in range(400):
    seed = (seed * 1103515245 + 12345) % 2147483648
    data.append(seed % 1000)

ordered = merge_sort(data)
print("first ten:", ordered[:10])
print("last five:", ordered[-5:])
ok = all(ordered[i - 1] <= ordered[i] for i in range(1, len(ordered)))
print("length:", len(ordered), "in order:", "true" if ok else "false")  # Mustard spells it true
