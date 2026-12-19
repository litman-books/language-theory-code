"""sieve.py -- the Python twin of ../sieve.mus (same algorithm, same output)."""

N = 20000
is_prime = [True] * N
is_prime[0] = is_prime[1] = False
p = 2
while p * p < N:
    if is_prime[p]:
        for m in range(p * p, N, p):
            is_prime[m] = False
    p += 1
primes = [i for i in range(N) if is_prime[i]]
print("first ten primes:", primes[:10])
print("primes below " + str(N) + ":", len(primes))
print("largest:", primes[-1])
