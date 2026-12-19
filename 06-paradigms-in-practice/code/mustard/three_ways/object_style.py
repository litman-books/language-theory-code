"""object_style.py -- the reorder report, OBJECT style, in Python.

Python has classes, so an item is an instance whose methods read its own fields
through `self`. object_style.mus builds the same objects from Records and closures:
there the data hides in the closure instead of in `self`.
"""

DATA = "widget,4,10,25,125;gadget,15,12,30,899;sprocket,0,5,20,50;gizmo,7,8,16,1999;doohickey,30,10,40,305"


def money(cents):
    rest = cents % 100
    pennies = str(rest)
    if rest < 10:
        pennies = "0" + pennies
    return "$" + str(cents // 100) + "." + pennies


def pad(text, width):
    while len(text) < width:
        text = text + " "
    return text


class Item:
    def __init__(self, name, on_hand, reorder_at, up_to, cost):
        self.name = name
        self._on_hand, self._reorder_at, self._up_to, self._cost = on_hand, reorder_at, up_to, cost

    def needs_reorder(self):
        return self._on_hand < self._reorder_at

    def order_qty(self):
        return self._up_to - self._on_hand

    def order_cost(self):
        return self.order_qty() * self._cost

    def line(self):
        return pad(self.name, 10) + "order " + str(self.order_qty()) + " x " + money(self._cost) + " = " + money(self.order_cost())


class Inventory:
    def __init__(self):
        self._items = []

    def add(self, item):
        self._items.append(item)

    def report(self):
        print("REORDER REPORT")
        count = 0
        total = 0
        for item in self._items:
            if item.needs_reorder():
                print(item.line())
                count = count + 1
                total = total + item.order_cost()
        print("items to reorder: " + str(count))
        print("total cost: " + money(total))


store = Inventory()
for row in DATA.split(";"):
    f = row.split(",")
    store.add(Item(f[0], int(f[1]), int(f[2]), int(f[3]), int(f[4])))
store.report()
