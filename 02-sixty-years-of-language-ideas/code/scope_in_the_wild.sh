#!/usr/bin/env bash
# scope_in_the_wild.sh -- the scope_demo question, asked of three languages you already have.
#
#   bash scope_in_the_wild.sh
#
# Each block defines a global x, a function show_x that mentions x without declaring it,
# and a caller that declares its own x and then calls show_x. Which x does show_x see?

echo "== bash: 'local' variables are visible to the functions you call"
x="the global x"
show_x() { echo "  show_x sees $x"; }
caller() { local x="caller's own x"; show_x; }
show_x
caller

if command -v perl >/dev/null 2>&1; then
  echo "== perl: 'local' is dynamic, 'my' is lexical"
  perl -e '
    our $x = "the global x";
    sub show_x       { print "  show_x sees $x\n" }
    sub with_local   { local $x = "caller'"'"'s local x"; show_x() }
    sub with_my      { my $x = "caller'"'"'s my x"; show_x() }
    with_local();
    with_my();
  '
else
  echo "== perl: not installed here; skipping"
fi

echo "== python: lexical (the LEGB rule)"
python3 -c '
x = "the global x"
def show_x():
    print("  show_x sees", x)
def caller():
    x = "caller'"'"'s own x"
    show_x()
show_x()
caller()
'
