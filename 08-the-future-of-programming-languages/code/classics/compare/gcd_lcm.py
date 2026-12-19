"""gcd_lcm.py -- the Python twin of ../gcd_lcm.mus."""


def gcd(a, b):
    if b == 0:
        return a
    return gcd(b, a % b)


def lcm(a, b):
    return a // gcd(a, b) * b


print("gcd:", gcd(48, 18), gcd(17, 5), gcd(0, 9), gcd(1071, 462))
print("lcm:", lcm(4, 6), lcm(21, 6))
acc = 1
for k in range(1, 21):
    acc = lcm(acc, k)
print("lcm(1..20) =", acc)
