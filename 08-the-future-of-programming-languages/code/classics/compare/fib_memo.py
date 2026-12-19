"""fib_memo.py -- the Python twin of ../fib_memo.mus."""

calls = 0


def slow_fib(n):
    global calls
    calls += 1
    if n < 2:
        return n
    return slow_fib(n - 1) + slow_fib(n - 2)


memo = {}


def fast_fib(n):
    global calls
    calls += 1
    if n in memo:
        return memo[n]
    value = n if n < 2 else fast_fib(n - 1) + fast_fib(n - 2)
    memo[n] = value
    return value


print("slow fib(20) =", slow_fib(20), "with", calls, "calls")
calls = 0
print("fast fib(80) =", fast_fib(80), "with", calls, "calls")
print("fib(0..14):", [fast_fib(n) for n in range(15)])
