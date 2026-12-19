"""word_frequency.py -- the Python twin of ../word_frequency.mus."""

TEXT = ("The lexer reads characters and makes tokens. The parser reads the tokens and builds a tree. "
        "The checker walks the tree, and the interpreter walks the tree again. A compiler turns the tree "
        "into code, and the machine runs the code. Tokens, trees, code: the parts of a language.")


def words_of(s):
    words, word = [], ""
    for ch in s.lower():
        if "a" <= ch <= "z":
            word += ch
        elif word:
            words.append(word)
            word = ""
    if word:
        words.append(word)
    return words


words = words_of(TEXT)
counts = {}
for w in words:
    counts[w] = counts.get(w, 0) + 1
print("words:", len(words), "distinct:", len(counts))
top = sorted(counts, key=lambda w: (-counts[w], w))[:5]  # most frequent first, ties alphabetical
for rank, w in enumerate(top, start=1):
    print(str(rank) + ". " + w + " " + str(counts[w]))
