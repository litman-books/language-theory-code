"""balanced_brackets.py -- the Python twin of ../balanced_brackets.mus (with a real pop)."""

OPENER_OF = {")": "(", "]": "[", "}": "{"}


def balanced(s):
    stack = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif ch in OPENER_OF:
            if not stack or stack.pop() != OPENER_OF[ch]:
                return False
    return not stack


def report(s):
    print('"' + s + '" -> ' + ("balanced" if balanced(s) else "unbalanced"))


for s in ["()", "([]{})", "([)]", "((", "{[()()]}", "", "}{", "f(a[1], {b: 2})"]:
    report(s)

text = "([{" * 100 + "}])" * 100
print("600 brackets:", len(text), str(balanced(text)).lower(), str(balanced(text + ")")).lower())
