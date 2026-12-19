"""procedural.py -- the reorder report, PROCEDURAL style, in Python.

Line for line the same plan as procedural.mus: loops, counters and running totals.
Money is kept in whole cents (int); money() formats it only for printing.
"""

DATA = "widget,4,10,25,125;gadget,15,12,30,899;sprocket,0,5,20,50;gizmo,7,8,16,1999;doohickey,30,10,40,305"


def money(cents):
    rest = cents % 100
    pennies = str(rest)
    if rest < 10:
        pennies = "0" + pennies
    return "$" + str(cents // 100) + "." + pennies  # // is Mustard's Int / Int


def pad(text, width):
    while len(text) < width:
        text = text + " "
    return text


print("REORDER REPORT")
count = 0
total = 0
for row in DATA.split(";"):
    f = row.split(",")
    name = f[0]
    on_hand, reorder_at, up_to, cost = int(f[1]), int(f[2]), int(f[3]), int(f[4])
    if on_hand < reorder_at:
        qty = up_to - on_hand
        print(pad(name, 10) + "order " + str(qty) + " x " + money(cost) + " = " + money(qty * cost))
        count = count + 1
        total = total + qty * cost
print("items to reorder: " + str(count))
print("total cost: " + money(total))
