"""functional.py -- the reorder report, FUNCTIONAL style, in Python.

No loops and no reassignment: map, filter and reduce build each new list from the
last, exactly as functional.mus does. (Idiomatic Python would usually write the same
pipeline with list comprehensions; map/filter keep the two versions side by side.)
"""

from functools import reduce

DATA = "widget,4,10,25,125;gadget,15,12,30,899;sprocket,0,5,20,50;gizmo,7,8,16,1999;doohickey,30,10,40,305"


def money(cents):
    rest = cents % 100
    pennies = ("0" if rest < 10 else "") + str(rest)
    return "$" + str(cents // 100) + "." + pennies


def pad(text, width):
    if len(text) >= width:
        return text
    return pad(text + " ", width)


def parse_item(row):
    f = row.split(",")
    return {"name": f[0], "on_hand": int(f[1]), "reorder_at": int(f[2]), "up_to": int(f[3]), "cost": int(f[4])}


items = list(map(parse_item, DATA.split(";")))
low = list(filter(lambda it: it["on_hand"] < it["reorder_at"], items))
orders = list(map(lambda it: {"name": it["name"], "qty": it["up_to"] - it["on_hand"], "cost": it["cost"]}, low))
lines = list(map(lambda o: pad(o["name"], 10) + "order " + str(o["qty"]) + " x " + money(o["cost"]) + " = " + money(o["qty"] * o["cost"]), orders))
total = reduce(lambda acc, o: acc + o["qty"] * o["cost"], orders, 0)

print("\n".join(["REORDER REPORT", "\n".join(lines), "items to reorder: " + str(len(orders)), "total cost: " + money(total)]))
