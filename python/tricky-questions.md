# Python Tricky Questions & Answers

A deep-dive into 60 subtle, confusing, and commonly misunderstood Python behaviors. Each question includes an explanation and runnable code.

---

# DATA TYPES & SYNTAX

---

## Q1. `{}` creates a dict, not a set. How do you create an empty set?

`{}` is ambiguous — Python defaults to `dict` because dicts were in the language before sets.

```python
empty_dict = {}
type(empty_dict)   # <class 'dict'>

empty_set = set()
type(empty_set)    # <class 'set'>

# Non-empty set literals use curly braces
s = {1, 2, 3}     # this IS a set (because there are no key:value pairs)
d = {"a": 1}       # this IS a dict

# How Python tells them apart:
# - {key: value, ...} → dict
# - {value, value, ...} → set
# - {} → dict (historical convention)
```

**Takeaway:** Always use `set()` for an empty set. `{}` is always a dict.

---

## Q2. `(1)` is not a tuple — it's just `1`. What makes something a tuple?

The comma makes the tuple, not the parentheses. Parentheses are just for grouping.

```python
a = (1)
type(a)        # <class 'int'> — this is just 1

b = (1,)
type(b)        # <class 'tuple'> — the comma makes it a tuple

c = 1, 2, 3
type(c)        # <class 'tuple'> — parentheses are optional

# This matters in function returns
def f():
    return 1, 2   # returns a tuple (1, 2)

# And in single-element scenarios
x = ("hello")    # just a string
y = ("hello",)   # a tuple containing a string
```

**Takeaway:** A single-element tuple requires a trailing comma: `(42,)`. Without the comma, parentheses are just grouping.

---

## Q3. Both list and tuple support indexing. Why can you use a tuple as a dict key but not a list?

Dictionary keys must be **hashable** — their hash value must never change during their lifetime. Mutable objects like lists can change, so their hash would change, breaking the dict's internal hash table.

```python
# Tuples are immutable → hashable → can be dict keys
locations = {(40.7, -74.0): "New York", (51.5, -0.1): "London"}

# Lists are mutable → unhashable → cannot be dict keys
try:
    d = {[1, 2]: "value"}
except TypeError as e:
    print(e)   # unhashable type: 'list'

# Same rule applies to set elements
s = {(1, 2), (3, 4)}    # OK — tuples are hashable
# s = {[1, 2], [3, 4]}  # TypeError

# GOTCHA: a tuple containing a list is also unhashable
try:
    d = {(1, [2, 3]): "value"}
except TypeError as e:
    print(e)   # unhashable type: 'list'

# Check if something is hashable
hash((1, 2))       # works
# hash([1, 2])     # TypeError
```

**Takeaway:** Hashability requires immutability. Tuples are hashable (unless they contain mutable elements). Lists never are.

---

## Q4. `"abc" * 3` works. `[1,2,3] * 3` works. Why does `{"a":1} * 3` fail?

The `*` operator means "repeat" for sequences (types with an order and indexing). Dicts and sets are **not** sequences — they are **mappings** and **sets** respectively. Repeating them is meaningless.

```python
"abc" * 3         # "abcabcabc"
[1, 2] * 3        # [1, 2, 1, 2, 1, 2]
(1, 2) * 3        # (1, 2, 1, 2, 1, 2)

# Dicts and sets don't implement __mul__
# {"a": 1} * 3    # TypeError: unsupported operand type(s) for *
# {1, 2} * 3      # TypeError
```

**Takeaway:** `*` is defined for sequences (strings, lists, tuples). Dicts and sets are unordered collections — repetition doesn't apply.

---

## Q5. `0 == False` returns True. `0 is False` returns False. Why?

`==` checks **value equality** — whether two objects are considered equal. `is` checks **identity** — whether they are the exact same object in memory.

```python
0 == False       # True  — bool is a subclass of int, False has value 0
0 is False       # False — they are different objects

1 == True        # True  — True has value 1
1 is True        # False — different objects

# But:
False == False   # True
False is False   # True — Python caches small ints and booleans

# The relationship
isinstance(True, int)    # True
isinstance(False, int)   # True
int(True)    # 1
int(False)   # 0
```

**Takeaway:** `==` compares values. `is` compares object identity (memory address). `bool` inherits from `int`, so `False == 0` and `True == 1` by design.

---

## Q6. `1 == True` and `True + True == 2`. Is bool a subclass of int?

**Yes.** This is an explicit design decision in Python (PEP 285).

```python
isinstance(True, int)     # True
issubclass(bool, int)     # True

# Boolean arithmetic works because bool inherits int operations
True + True        # 2
True * 10          # 10
False + 5          # 5
sum([True, True, False, True])  # 3

# This is useful for counting
data = [3, 7, 2, 8, 1, 9]
count_above_5 = sum(x > 5 for x in data)   # 3

# MRO confirms it
bool.__mro__   # (bool, int, object)
```

**Takeaway:** `bool` is a subclass of `int`. `True` is `1` and `False` is `0` in all arithmetic contexts. This is intentional and useful.

---

## Q7. `[1,2] + [3,4]` works. Why does `[1,2] + (3,4)` fail?

Python's `+` operator requires both operands to be the same type for sequences. It doesn't auto-convert because that would be ambiguous — should the result be a list or a tuple?

```python
[1, 2] + [3, 4]     # [1, 2, 3, 4] — list + list → list
(1, 2) + (3, 4)     # (1, 2, 3, 4) — tuple + tuple → tuple

# [1, 2] + (3, 4)   # TypeError: can only concatenate list to list
# (1, 2) + [3, 4]   # TypeError: can only concatenate tuple to tuple

# To combine different types, convert explicitly
[1, 2] + list((3, 4))    # [1, 2, 3, 4]
tuple([1, 2]) + (3, 4)   # (1, 2, 3, 4)

# Or use unpacking (Python 3.5+)
[*[1, 2], *(3, 4)]       # [1, 2, 3, 4]

# extend() is more flexible — accepts any iterable
a = [1, 2]
a.extend((3, 4))    # a is now [1, 2, 3, 4]
```

**Takeaway:** `+` requires matching types for safety. Use `list()`, `tuple()`, or `extend()` to combine different sequence types.

---

## Q8. What is the difference between `is` and `==`? When can they give different results?

```python
# == calls __eq__ — checks if values are logically equal
# is checks if two references point to the same object in memory

a = [1, 2, 3]
b = [1, 2, 3]
a == b    # True  — same contents
a is b    # False — different objects in memory

c = a
a is c    # True — c points to the same object as a

# Gotcha with small integers: Python caches integers -5 to 256
x = 256
y = 256
x is y    # True — same cached object

x = 257
y = 257
x is y    # False (in most contexts — may be True in REPL due to optimizations)

# Always use `is` for None checks
if x is None:       # correct
    pass
if x == None:       # works but bad practice — a class could override __eq__
    pass
```

**Takeaway:** Use `==` for value comparison. Use `is` only for identity checks — primarily `is None`, `is True`, `is False`.

---

## Q9. Why does `x = []; x.append(x); print(x)` print `[[...]]` and not crash?

Python handles circular references gracefully in `__repr__`. When it detects that printing an object would cause infinite recursion, it replaces the recursive part with `...`.

```python
x = []
x.append(x)     # x now contains a reference to itself

print(x)         # [[...]]
x[0] is x        # True — the first element IS x itself
x[0][0][0] is x  # True — you can go infinitely deep

# This works because lists store references, not copies.
# Appending x to x doesn't copy x — it stores a pointer to itself.

# The same works with dicts
d = {}
d["self"] = d
print(d)   # {'self': {...}}

# Python's garbage collector handles circular references
# using reference counting + a cycle detector
```

**Takeaway:** Python detects circular references during printing and displays `...`. Lists store references, so a list can contain itself without crashing.

---

# MUTABILITY & REFERENCES

---

## Q10. `a = [1,2,3]; b = a; b.append(4)` — what is `a` now, and why?

`a` is `[1, 2, 3, 4]`. Assignment with `=` doesn't copy — it creates a second reference to the same object.

```python
a = [1, 2, 3]
b = a            # b and a point to the SAME list

b.append(4)
print(a)         # [1, 2, 3, 4] — a was modified too!
print(a is b)    # True — same object

# To make a copy:
b = a.copy()          # shallow copy
b = a[:]              # shallow copy via slicing
b = list(a)           # shallow copy via constructor

import copy
b = copy.deepcopy(a)  # deep copy (for nested structures)
```

**Takeaway:** `b = a` creates an alias, not a copy. Both names refer to the same object. Use `.copy()` or `[:]` to make an independent copy.

---

## Q11. `a = [1,2,3]; b = a[:]` — does modifying `b` affect `a`? What about nested lists?

For a flat list, `b` is independent. For nested lists, the inner objects are still shared.

```python
# Flat list — shallow copy is fine
a = [1, 2, 3]
b = a[:]
b.append(4)
print(a)    # [1, 2, 3] — unaffected

# Nested list — shallow copy only copies the outer list
a = [[1, 2], [3, 4]]
b = a[:]
b[0].append(99)
print(a)    # [[1, 2, 99], [3, 4]] — inner list was shared!

# Why? a[:] copies the list of references, not the objects referenced.
# a[0] and b[0] point to the SAME inner list.

# Fix: deep copy
import copy
a = [[1, 2], [3, 4]]
b = copy.deepcopy(a)
b[0].append(99)
print(a)    # [[1, 2], [3, 4]] — truly independent
```

**Takeaway:** Shallow copy (`[:]`, `.copy()`, `list()`) only copies one level deep. For nested mutable structures, use `copy.deepcopy()`.

---

## Q12. `def f(x=[]): x.append(1); return x` — what happens when you call `f()` three times?

The default `[]` is created **once** when the function is defined, not on each call. Every call without arguments shares and mutates that same list.

```python
def f(x=[]):
    x.append(1)
    return x

f()    # [1]
f()    # [1, 1]
f()    # [1, 1, 1]

# The default object persists between calls:
f.__defaults__   # ([1, 1, 1],) — the shared default

# Fix: use None as sentinel
def f(x=None):
    if x is None:
        x = []       # new list each call
    x.append(1)
    return x

f()    # [1]
f()    # [1]
f()    # [1]
```

**Takeaway:** Never use mutable objects (lists, dicts, sets) as default arguments. Use `None` and create the object inside the function.

---

## Q13. `a = (1, [2, 3]); a[1].append(4)` — tuples are immutable, so why does this work?

A tuple's immutability means you cannot change **which objects** it contains — but the contained objects themselves can still mutate if they are mutable.

```python
a = (1, [2, 3])

# This fails — can't replace an element
try:
    a[0] = 99
except TypeError as e:
    print(e)   # 'tuple' object does not support item assignment

# This succeeds — the list inside the tuple is still mutable
a[1].append(4)
print(a)   # (1, [2, 3, 4])

# The tuple still holds the same list object (same id)
# It's the list's CONTENTS that changed, not the tuple's reference

# GOTCHA: += on a list inside a tuple
try:
    a[1] += [5, 6]
except TypeError:
    pass
print(a)   # (1, [2, 3, 4, 5, 6]) — it DID mutate, but ALSO raised TypeError!
# Why? += first calls __iadd__ (which mutates the list in-place, succeeding),
# then tries to assign the result back to a[1] (which fails on tuple).
```

**Takeaway:** Tuple immutability is shallow — it protects the references, not the referenced objects. A list inside a tuple can still be modified.

---

## Q14. `a = b = []` vs `a = []; b = []` — are these the same?

No. The first creates one list with two names. The second creates two separate lists.

```python
# One list, two names
a = b = []
a.append(1)
print(b)       # [1] — same object
a is b         # True

# Two separate lists
a = []
b = []
a.append(1)
print(b)       # [] — independent
a is b         # False

# This applies to all mutable objects
a = b = {}
a["key"] = "value"
print(b)       # {'key': 'value'}

# But for immutable objects, it doesn't matter functionally
a = b = 42
a = a + 1      # creates a NEW int, rebinds a
print(b)       # 42 — unaffected
```

**Takeaway:** `a = b = mutable_object` creates one object with two references — they share mutations. For immutable objects it's harmless since you can't mutate in place.

---

# NUMBERS & COMPARISONS

---

## Q15. `0.1 + 0.2 == 0.3` returns False. Why, and how do you fix it?

Floating-point numbers are stored in binary (IEEE 754), and `0.1` has no exact binary representation — just like `1/3` has no exact decimal representation.

```python
0.1 + 0.2          # 0.30000000000000004
0.1 + 0.2 == 0.3   # False

# See the actual stored value
f"{0.1:.25f}"   # '0.1000000000000000055511151'
f"{0.3:.25f}"   # '0.2999999999999999888977698'

# Fix 1: Use math.isclose for comparisons
import math
math.isclose(0.1 + 0.2, 0.3)   # True
math.isclose(0.1 + 0.2, 0.3, rel_tol=1e-9)

# Fix 2: Use Decimal for exact decimal arithmetic
from decimal import Decimal
Decimal("0.1") + Decimal("0.2") == Decimal("0.3")   # True
# NOTE: Decimal("0.1") not Decimal(0.1) — the string avoids the float issue

# Fix 3: Use fractions for exact rational arithmetic
from fractions import Fraction
Fraction(1, 10) + Fraction(2, 10) == Fraction(3, 10)   # True
```

**Takeaway:** Never compare floats with `==`. Use `math.isclose()` for general code, `Decimal` for financial/monetary calculations.

---

## Q16. `1000 is 1000` may return True or False depending on context. Why?

Python caches ("interns") small integers from **-5 to 256** as a performance optimization. For integers outside this range, Python may or may not reuse objects depending on the execution context.

```python
# Small integers are cached
a = 256
b = 256
a is b    # True — same cached object

a = 257
b = 257
a is b    # Could be True or False!

# In the REPL: Python often compiles each line separately
# → 257 and 257 may be different objects → False

# In a .py file: the compiler sees both 257s in the same code block
# → optimizes to reuse the same object → True

# This also applies to short strings
a = "hello"
b = "hello"
a is b    # True — Python interns simple strings

a = "hello world!"
b = "hello world!"
a is b    # May be False — strings with spaces/special chars may not be interned
```

**Takeaway:** Never rely on `is` for comparing integers or strings. Always use `==`. The `is` behavior depends on Python's internal caching, which is an implementation detail.

---

## Q17. `True + True + False` — what does this return and why?

It returns `2`. Since `bool` is a subclass of `int`, `True` is `1` and `False` is `0` in arithmetic.

```python
True + True + False     # 2  (1 + 1 + 0)
True * 5                # 5
False * 100             # 0
True / True             # 1.0

# This is by design and very useful
# Count how many conditions are true:
conditions = [True, False, True, True, False]
sum(conditions)    # 3

# Count elements matching a criteria
numbers = [1, 5, 3, 8, 2, 9, 4]
count_over_4 = sum(n > 4 for n in numbers)   # 3
```

**Takeaway:** `bool` inherits from `int`. `True == 1`, `False == 0`. This enables the `sum(condition for ...)` pattern for counting.

---

## Q18. `round(0.5)` returns 0, not 1. Why?

Python uses **banker's rounding** (round half to even) — when a number is exactly halfway, it rounds to the nearest even number.

```python
round(0.5)     # 0  (rounds to even)
round(1.5)     # 2  (rounds to even)
round(2.5)     # 2  (rounds to even)
round(3.5)     # 4  (rounds to even)
round(4.5)     # 4  (rounds to even)

# Why? Traditional rounding (always round 0.5 up) introduces upward bias
# when rounding many numbers. Banker's rounding eliminates this bias
# by rounding to even half the time and odd half the time.

# If you want traditional rounding:
import math
math.floor(0.5 + 0.5)    # 1  — add 0.5 then floor
# Or use Decimal
from decimal import Decimal, ROUND_HALF_UP
Decimal("0.5").quantize(Decimal("1"), rounding=ROUND_HALF_UP)   # 1

# GOTCHA: floating-point representation can surprise you
round(2.675, 2)   # 2.67, NOT 2.68!
# Because 2.675 is stored as 2.6749999... in binary
```

**Takeaway:** Python's `round()` uses banker's rounding (round half to even). Use `decimal.Decimal` with `ROUND_HALF_UP` if you need traditional rounding.

---

## Q19. `float("inf") > 10**1000` — what does this return?

`True`. Infinity is larger than any finite number, no matter how large.

```python
inf = float("inf")
neg_inf = float("-inf")

inf > 10**1000          # True
inf > 999999999999      # True
inf + 1 == inf          # True — can't go higher than infinity
inf + inf               # inf
inf - inf               # nan (not a number)

# nan is strange
nan = float("nan")
nan == nan              # False!  (nan is never equal to anything, including itself)
nan != nan              # True
math.isnan(nan)         # True — this is how you check for nan

# Practical use: infinity as a default bound
def find_min(items):
    result = float("inf")
    for item in items:
        if item < result:
            result = item
    return result
```

**Takeaway:** `float("inf")` is a valid float that is greater than all finite numbers. `float("nan")` is not equal to anything, not even itself.

---

## Q20. `int(2.9)` returns 2, not 3. What's the difference between int(), round(), floor(), ceil()?

```python
import math

# int() — truncates toward zero (removes the decimal part)
int(2.9)      # 2
int(-2.9)     # -2  (toward zero, NOT toward negative infinity)

# math.floor() — rounds toward negative infinity
math.floor(2.9)     # 2
math.floor(-2.9)    # -3  (toward negative infinity)

# math.ceil() — rounds toward positive infinity
math.ceil(2.1)      # 3
math.ceil(-2.1)     # -2  (toward positive infinity)

# round() — rounds to nearest, with banker's rounding for ties
round(2.5)    # 2
round(2.6)    # 3
round(-2.5)   # -2

# Summary:
#          int()   floor()   ceil()   round()
# 2.3  →   2       2         3        2
# 2.7  →   2       2         3        3
# -2.3 →  -2      -3        -2       -2
# -2.7 →  -2      -3        -2       -3
# 2.5  →   2       2         3        2
```

**Takeaway:** `int()` truncates toward zero. `floor()` toward negative infinity. `ceil()` toward positive infinity. `round()` to nearest (banker's). They only differ for negatives and ties.

---

# FUNCTIONS & SCOPE

---

## Q21. What is the LEGB rule? In what order does Python look up variable names?

Python resolves variable names by searching four scopes in order:

```python
# B — Built-in: Python's built-in names (print, len, int, etc.)
# G — Global: module-level variables
# E — Enclosing: variables in enclosing (outer) function scopes
# L — Local: variables in the current function

x = "global"          # G

def outer():
    x = "enclosing"   # E
    def inner():
        x = "local"   # L
        print(x)       # "local" — found at L, stops searching
    inner()

outer()

# If x is not in L, Python checks E, then G, then B:
y = "global"
def outer():
    def inner():
        print(y)       # found at G → "global"
    inner()

# Built-in scope
def f():
    print(len([1,2,3]))   # len found at B → 3

# Shadowing built-ins is legal but dangerous
def bad():
    list = [1, 2, 3]     # shadows built-in list()
    # list("abc")          # TypeError — list is now [1,2,3], not the constructor
```

**Takeaway:** Python searches Local → Enclosing → Global → Built-in. The first match wins. Avoid shadowing built-in names.

---

## Q22. `x = 10; def f(): print(x); x = 20; f()` — does this print 10, 20, or raise an error?

It raises `UnboundLocalError`. Python decides at **compile time** whether a variable is local or global — not at runtime.

```python
x = 10

def f():
    print(x)    # UnboundLocalError: cannot access local variable 'x'
    x = 20      # This assignment makes x local to the ENTIRE function

f()

# Why? Python's compiler sees `x = 20` inside f, so it marks x as a local
# variable for the entire function body. When print(x) runs, the local x
# hasn't been assigned yet → error.

# Fix 1: read the global, then use a different local name
x = 10
def f():
    print(x)          # 10 — no assignment to x in this function
    local_x = 20      # different name

# Fix 2: explicitly declare global
x = 10
def f():
    global x
    print(x)    # 10
    x = 20
```

**Takeaway:** If any assignment to a variable exists anywhere in a function, Python treats that variable as local for the **entire** function. This is decided at compile time, not runtime.

---

## Q23. `def f(): x = 1` vs `def f(): global x; x = 1` — what is the difference?

```python
x = 100

# Without global — x is local, doesn't affect the module-level x
def f():
    x = 1       # creates a local x, module-level x is unchanged

f()
print(x)    # 100

# With global — x refers to the module-level variable
def g():
    global x
    x = 1       # modifies the module-level x

g()
print(x)    # 1

# nonlocal — for enclosing (not global) scope
def outer():
    x = 10
    def inner():
        nonlocal x   # refers to outer's x
        x = 20
    inner()
    print(x)         # 20

# Without nonlocal:
def outer():
    x = 10
    def inner():
        x = 20       # creates a NEW local x in inner
    inner()
    print(x)         # 10 — outer's x is unchanged
```

**Takeaway:** `global` reaches the module scope. `nonlocal` reaches the nearest enclosing function scope. Without either keyword, assignments create local variables.

---

## Q24. `lambda x: x * 2` — what's different from def? What can def do that lambda cannot?

```python
# Lambda: anonymous, single expression, returns result implicitly
double = lambda x: x * 2

# Equivalent def:
def double(x):
    return x * 2

# What lambda CANNOT do:
# - Multiple statements
# - Assignments (no =)
# - if/for/while blocks (only ternary expressions)
# - Docstrings
# - Type annotations
# - Complex logic

# Lambda CAN use:
# - Ternary expressions
classify = lambda x: "positive" if x > 0 else "non-positive"

# - Multiple arguments
add = lambda a, b: a + b

# - Default arguments
greet = lambda name="World": f"Hello, {name}"

# Where lambda is useful: short callbacks
data = [{"name": "Bob", "age": 25}, {"name": "Alice", "age": 30}]
sorted(data, key=lambda d: d["age"])

# Where lambda is NOT useful: anything complex
# If you need to name it, just use def — lambda assigned to a variable
# is strictly worse than def (no docstring, no name in tracebacks)
```

**Takeaway:** Lambda is for simple, one-expression functions used inline (as arguments). If you're assigning a lambda to a variable, just use `def` instead.

---

## Q25. `def f(a, b=[], c={})` — what are the dangers of mutable default arguments?

The mutable default is created once at function definition time and shared across all calls.

```python
# Dangerous
def add_item(item, items=[]):
    items.append(item)
    return items

add_item("a")   # ["a"]
add_item("b")   # ["a", "b"]  — accumulated!
add_item("c")   # ["a", "b", "c"]

# The default list object is stored in the function
add_item.__defaults__   # (['a', 'b', 'c'],)

# Safe pattern: use None sentinel
def add_item(item, items=None):
    if items is None:
        items = []
    items.append(item)
    return items

add_item("a")   # ["a"]
add_item("b")   # ["b"]  — independent!

# This applies to all mutable types: list, dict, set, bytearray
# Immutable defaults (int, str, tuple, frozenset, None) are safe
```

**Takeaway:** Mutable defaults are evaluated once and shared. Always use `None` as the default and create the mutable object inside the function.

---

## Q26. `f(*args, **kwargs)` — what do `*` and `*`* do when calling vs defining?

They have mirror behaviors: in definitions they **pack**, in calls they **unpack**.

```python
# In DEFINITION: * packs positional args into a tuple
def f(*args):
    print(args)    # (1, 2, 3)
f(1, 2, 3)

# In DEFINITION: ** packs keyword args into a dict
def f(**kwargs):
    print(kwargs)  # {"a": 1, "b": 2}
f(a=1, b=2)

# In CALL: * unpacks an iterable into positional args
args = [1, 2, 3]
print(*args)       # same as print(1, 2, 3)

# In CALL: ** unpacks a dict into keyword args
config = {"sep": "-", "end": "\n\n"}
print("a", "b", **config)   # same as print("a", "b", sep="-", end="\n\n")

# Combined
def f(a, b, *args, **kwargs):
    print(a, b, args, kwargs)

f(1, 2, 3, 4, x=5, y=6)
# a=1, b=2, args=(3, 4), kwargs={"x": 5, "y": 6}

# Keyword-only arguments: anything after * must be passed by name
def f(a, b, *, keyword_only):
    pass
f(1, 2, keyword_only=3)   # OK
# f(1, 2, 3)              # TypeError
```

**Takeaway:** `*` and `*`* are dual operators: packing in definitions, unpacking in calls. `*` after regular params forces keyword-only arguments.

---

## Q27. Can a function return multiple values? What is actually being returned?

Functions always return a single object. "Multiple return values" is actually returning a **tuple**.

```python
def min_max(numbers):
    return min(numbers), max(numbers)   # returns a tuple

result = min_max([3, 1, 4, 1, 5])
print(result)        # (1, 5)
print(type(result))  # <class 'tuple'>

# Tuple unpacking makes it look like multiple returns
lo, hi = min_max([3, 1, 4, 1, 5])
print(lo)   # 1
print(hi)   # 5

# You can also return other collection types
def get_stats(numbers):
    return {"mean": sum(numbers) / len(numbers), "count": len(numbers)}

# Or use a named tuple / dataclass for clarity
from collections import namedtuple
Stats = namedtuple("Stats", ["lo", "hi"])

def min_max(numbers):
    return Stats(min(numbers), max(numbers))

s = min_max([3, 1, 4, 1, 5])
s.lo   # 1
s.hi   # 5
```

**Takeaway:** Python functions return one object. Comma-separated returns create a tuple. Tuple unpacking at the call site makes it feel like multiple returns.

---

# ITERABLES & LOOPS

---

## Q28. `range(10)` — is this a list? What type is it?

`range` is a **lazy sequence** — it generates numbers on demand instead of storing them all in memory.

```python
r = range(10)
type(r)          # <class 'range'>

# It is NOT a list
r == [0,1,2,3,4,5,6,7,8,9]   # False (different types)

# But it supports sequence operations
len(r)           # 10
r[5]             # 5
r[2:5]           # range(2, 5)
3 in r           # True — O(1) membership test!

# Memory comparison
import sys
sys.getsizeof(range(10))             # 48 bytes
sys.getsizeof(range(10_000_000))     # 48 bytes!  same memory!
sys.getsizeof(list(range(10_000_000)))  # ~80 million bytes

# range computes values mathematically, stores only start/stop/step
# It never generates the full list unless you ask with list()

# Convert to list if needed
list(range(5))   # [0, 1, 2, 3, 4]
```

**Takeaway:** `range` is a lazy, memory-efficient sequence object. It stores only start/stop/step and computes values on demand. `range(10_000_000)` uses the same memory as `range(10)`.

---

## Q29. You call `next()` on a list and it fails. Why? What is the difference between iterable and iterator?

An **iterable** is anything you can loop over (has `__iter__`). An **iterator** is the object that actually tracks position (has `__next__`).

```python
my_list = [1, 2, 3]

# A list is an iterable, NOT an iterator
# next(my_list)   # TypeError: 'list' object is not an iterator

# To get an iterator from an iterable, call iter()
it = iter(my_list)
next(it)   # 1
next(it)   # 2
next(it)   # 3
# next(it) # StopIteration — exhausted

# What a for loop actually does:
# for item in my_list:
#     ...
# Is equivalent to:
it = iter(my_list)
while True:
    try:
        item = next(it)
        # ... loop body ...
    except StopIteration:
        break

# Iterable: has __iter__() → returns an iterator
# Iterator: has __iter__() AND __next__() → returns values one at a time

# Examples:
# Iterables (not iterators): list, tuple, dict, str, set, range
# Iterators: file objects, generators, map/filter/zip objects
```

**Takeaway:** Iterable = "can be looped over" (`__iter__`). Iterator = "knows current position and can give next value" (`__next__`). Call `iter()` on an iterable to get an iterator.

---

## Q30. A generator can only be iterated once. Why?

A generator is an **iterator** — it produces values on the fly and doesn't store them. Once a value is yielded and consumed, it's gone.

```python
def count_up(n):
    for i in range(n):
        yield i

gen = count_up(3)

# First iteration: works
list(gen)   # [0, 1, 2]

# Second iteration: empty!
list(gen)   # []

# Why? The generator has already reached StopIteration.
# There's no way to "rewind" — it doesn't store previous values.

# Contrast with a list:
my_list = [0, 1, 2]
list(my_list)   # [0, 1, 2] — can iterate again
list(my_list)   # [0, 1, 2] — still works

# If you need to iterate a generator multiple times:
# Option 1: Convert to list (loses memory benefit)
values = list(count_up(3))

# Option 2: Create a new generator each time
for _ in range(3):
    for val in count_up(3):
        print(val)

# Option 3: Use itertools.tee (careful — stores values in memory)
import itertools
gen1, gen2 = itertools.tee(count_up(3), 2)
```

**Takeaway:** Generators are single-use iterators. They produce values lazily and discard them after yielding. To reuse, create a new generator or convert to a list.

---

## Q31. `for i in range(5): i = 10` — does this affect the loop?

No. Reassigning the loop variable inside the loop body does **not** affect the iteration.

```python
for i in range(5):
    print(i, end=" ")
    i = 10         # this has NO effect on the loop
# Output: 0 1 2 3 4

# Why? On each iteration, the for loop fetches the NEXT value from the
# iterator and assigns it to i, overwriting whatever i currently holds.

# This is different from C where `for(int i=0; i<5; i++)` checks i each iteration.
# Python's for loop is: "for each value in this iterable, bind it to this name."

# However, mutating the object i points to DOES persist:
rows = [[1], [2], [3]]
for row in rows:
    row.append(99)      # mutates the actual list object
print(rows)             # [[1, 99], [2, 99], [3, 99]]
```

**Takeaway:** Python's `for` loop rebinds the variable on each iteration. Reassigning it inside the loop is overwritten on the next iteration. But mutating the object it refers to does persist.

---

## Q32. `enumerate([a,b,c])` vs `zip(range(3), [a,b,c])` — are they equivalent?

Functionally similar, but not identical. `enumerate` is purpose-built and preferred.

```python
items = ["a", "b", "c"]

# enumerate: yields (index, value) pairs
list(enumerate(items))          # [(0, 'a'), (1, 'b'), (2, 'c')]
list(enumerate(items, start=1)) # [(1, 'a'), (2, 'b'), (3, 'c')]

# zip + range: yields the same pairs
list(zip(range(3), items))      # [(0, 'a'), (1, 'b'), (2, 'c')]

# Differences:
# 1. enumerate doesn't need you to know the length
# 2. enumerate has a start parameter
# 3. enumerate is more readable and idiomatic
# 4. zip(range(len(items)), items) is considered un-Pythonic

# When to use each:
# enumerate — when you need index + value from ONE iterable
for i, item in enumerate(items):
    print(f"{i}: {item}")

# zip — when pairing values from TWO OR MORE iterables
names = ["Alice", "Bob"]
ages = [30, 25]
for name, age in zip(names, ages):
    print(f"{name}: {age}")
```

**Takeaway:** Use `enumerate` when you need indices. Use `zip` when pairing multiple iterables. Never write `zip(range(len(x)), x)` — that's what `enumerate` is for.

---

## Q33. `list(zip([1,2,3], [4,5]))` — what happens when lists are different lengths?

`zip` stops at the **shortest** iterable. The extra elements from longer iterables are silently discarded.

```python
list(zip([1, 2, 3], [4, 5]))   # [(1, 4), (2, 5)] — 3 is dropped!

# This can cause silent data loss. Two safer alternatives:

# 1. itertools.zip_longest — pads with a fill value
from itertools import zip_longest
list(zip_longest([1, 2, 3], [4, 5], fillvalue=None))
# [(1, 4), (2, 5), (3, None)]

# 2. strict=True (Python 3.10+) — raises error on length mismatch
try:
    list(zip([1, 2, 3], [4, 5], strict=True))
except ValueError as e:
    print(e)   # zip() has arguments with different lengths
```

**Takeaway:** `zip` silently truncates to the shortest iterable. Use `zip_longest` to keep all values, or `strict=True` (3.10+) to catch mismatches.

---

## Q34. `sorted()` returns a list. `.sort()` returns None. Why this design?

This follows Python's convention: methods that **mutate in place** return `None` to remind you that no new object was created.

```python
numbers = [3, 1, 4, 1, 5]

# .sort() — mutates the list in place, returns None
result = numbers.sort()
print(result)     # None
print(numbers)    # [1, 1, 3, 4, 5] — modified

# sorted() — creates and returns a new sorted list
numbers = [3, 1, 4, 1, 5]
result = sorted(numbers)
print(result)     # [1, 1, 3, 4, 5] — new list
print(numbers)    # [3, 1, 4, 1, 5] — original unchanged

# This pattern is consistent across Python:
a = [1, 2]
a.append(3)       # returns None — mutates in place
a.reverse()       # returns None — mutates in place
a.extend([4])     # returns None — mutates in place

# Functions that return new objects:
sorted(a)         # returns new list
reversed(a)       # returns iterator
list(reversed(a)) # returns new list

# The pattern prevents bugs like:
# WRONG — .sort() returns None, you lose the list:
# result = numbers.sort()   # result is None!
# RIGHT:
# result = sorted(numbers)  # result is the sorted list
```

**Takeaway:** In Python, methods that mutate in place return `None` (`.sort()`, `.append()`, `.reverse()`). Standalone functions return new objects (`sorted()`, `reversed()`). This prevents you from accidentally discarding the original.

---

# CLASSES & OOP

---

## Q35. What is the difference between a class attribute and an instance attribute? What happens when they share a name?

```python
class Dog:
    species = "Canis familiaris"   # class attribute — shared by all instances

    def __init__(self, name):
        self.name = name           # instance attribute — unique per instance

d1 = Dog("Rex")
d2 = Dog("Buddy")

# Both share the class attribute
d1.species   # "Canis familiaris"
d2.species   # "Canis familiaris"

# Each has its own instance attribute
d1.name      # "Rex"
d2.name      # "Buddy"

# What happens when they share a name?
d1.species = "Wolf"   # creates an INSTANCE attribute on d1, shadows class attr
d1.species   # "Wolf"  — instance attribute (found first)
d2.species   # "Canis familiaris" — still reads from class
Dog.species  # "Canis familiaris" — class attribute unchanged

# GOTCHA with mutable class attributes:
class Team:
    members = []    # shared mutable list — dangerous!

t1 = Team()
t2 = Team()
t1.members.append("Alice")
print(t2.members)   # ["Alice"] — t1 and t2 share the SAME list!

# Fix: initialize mutable attributes in __init__
class Team:
    def __init__(self):
        self.members = []   # each instance gets its own list
```

**Takeaway:** Class attributes are shared. Instance attributes are per-object. Assigning to `self.x` creates an instance attribute that shadows the class attribute. Mutable class attributes are shared and dangerous.

---

## Q36. `__repr__` vs `__str__` — when is each called?

```python
class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def __repr__(self):   # for developers — unambiguous
        return f"Point({self.x}, {self.y})"

    def __str__(self):    # for users — readable
        return f"({self.x}, {self.y})"

p = Point(3, 5)

repr(p)     # "Point(3, 5)"    — calls __repr__
str(p)      # "(3, 5)"         — calls __str__
print(p)    # (3, 5)           — calls __str__
f"{p}"      # "(3, 5)"         — calls __str__
f"{p!r}"    # "Point(3, 5)"    — forces __repr__
[p]         # [Point(3, 5)]    — containers call __repr__ on elements

# If only __repr__ is defined:
class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y
    def __repr__(self):
        return f"Point({self.x}, {self.y})"

p = Point(3, 5)
str(p)      # "Point(3, 5)" — falls back to __repr__
print(p)    # Point(3, 5)   — falls back to __repr__

# If only __str__ is defined:
# repr(p)  — uses default: <__main__.Point object at 0x...>
# str(p)   — uses __str__
```

**Takeaway:** Always implement `__repr__` first — it's used as the fallback for `__str__`. `__repr__` should be unambiguous (ideally valid Python). `__str__` should be human-readable.

---

## Q37. `__eq__` vs `is` — if you define `__eq__`, does `is` behavior change?

No. `is` **always** compares object identity (memory addresses). It never calls `__eq__`.

```python
class AlwaysEqual:
    def __eq__(self, other):
        return True

a = AlwaysEqual()
b = AlwaysEqual()

a == b   # True  — calls __eq__
a == 42  # True  — __eq__ always returns True
a is b   # False — different objects, __eq__ is irrelevant

# is checks id() — the object's memory address
id(a)    # e.g., 140234567890
id(b)    # e.g., 140234567920 — different

# You CANNOT override the behavior of `is` — it's a language primitive
```

**Takeaway:** `is` is a language-level identity check that cannot be overridden. Defining `__eq__` only affects `==`. Use `is` only for `None`/`True`/`False` checks.

---

## Q38. If you define `__eq__`, Python automatically makes your object unhashable. Why? How do you fix it?

If two objects are equal (`a == b`), they **must** have the same hash. When you customize `__eq__`, Python can no longer guarantee this, so it removes the default `__hash__`.

```python
class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y
    def __eq__(self, other):
        return self.x == other.x and self.y == other.y

p = Point(1, 2)
# hash(p)                    # TypeError: unhashable type: 'Point'
# {p: "value"}               # TypeError
# {p}                        # TypeError

# Fix: define __hash__ consistent with __eq__
class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y
    def __eq__(self, other):
        return self.x == other.x and self.y == other.y
    def __hash__(self):
        return hash((self.x, self.y))

p = Point(1, 2)
hash(p)                      # works
{p: "value"}                 # works
{p}                          # works

# THE RULE:
# If a == b, then hash(a) MUST equal hash(b)
# If hash(a) == hash(b), a and b are NOT necessarily equal (hash collision is OK)
# If a != b, hash(a) MAY or MAY NOT equal hash(b)

# WARNING: if you make a mutable object hashable, and then mutate it
# while it's in a dict/set, the hash changes and the object becomes "lost"
```

**Takeaway:** Defining `__eq__` removes `__hash__` because the invariant `a == b → hash(a) == hash(b)` can no longer be guaranteed. Define `__hash__` based on the same fields used in `__eq__`.

---

## Q39. `@staticmethod` vs `@classmethod` — what's the difference?

```python
class Pizza:
    base_price = 10

    def __init__(self, toppings):
        self.toppings = toppings

    # Regular method: receives instance (self)
    def price(self):
        return self.base_price + len(self.toppings) * 2

    # Class method: receives the class (cls), not an instance
    @classmethod
    def margherita(cls):
        return cls(["mozzarella", "tomato"])   # alternative constructor

    # Static method: receives nothing — just a function in the class namespace
    @staticmethod
    def validate_topping(topping):
        return topping in ["mozzarella", "pepperoni", "mushroom", "tomato"]

# Usage
p = Pizza.margherita()       # classmethod — creates instance
Pizza.validate_topping("mushroom")  # staticmethod — utility function

# Key difference: classmethod gets cls, so it works with inheritance
class FancyPizza(Pizza):
    base_price = 20

fp = FancyPizza.margherita()    # cls is FancyPizza, returns FancyPizza instance
type(fp)                         # FancyPizza — not Pizza!

# If margherita were a staticmethod calling Pizza(...), it would always
# return Pizza, even when called on FancyPizza. Classmethod is inheritance-aware.
```

**Takeaway:** Use `@classmethod` for alternative constructors and anything that needs the class itself (inheritance-aware). Use `@staticmethod` for utility functions that don't need `self` or `cls`.

---

## Q40. `super()` in multiple inheritance — which parent does it call?

`super()` follows the **Method Resolution Order (MRO)**, not just the "parent." In multiple inheritance, MRO is determined by C3 linearization.

```python
class A:
    def greet(self):
        print("A")

class B(A):
    def greet(self):
        print("B")
        super().greet()    # calls next in MRO, not necessarily A

class C(A):
    def greet(self):
        print("C")
        super().greet()    # calls next in MRO

class D(B, C):
    def greet(self):
        print("D")
        super().greet()    # calls B (next in MRO)

D().greet()
# Output:
# D
# B
# C    ← B's super() calls C, not A!
# A

# Check the MRO
D.__mro__   # (D, B, C, A, object)

# super() means "next in the MRO" — not "my parent class"
# This is why cooperative multiple inheritance works:
# each class calls super(), and the MRO ensures every class
# in the chain gets called exactly once.
```

**Takeaway:** `super()` follows the MRO, not the immediate parent. In `D(B, C)`, `B.super()` calls `C`, not `A`. Always use `super()` in cooperative inheritance to ensure all classes in the chain are called.

---

## Q41. What happens if you forget `super().__init__()` in a subclass?

The parent's `__init__` doesn't run, so parent attributes are never set.

```python
class Animal:
    def __init__(self, name):
        self.name = name
        self.alive = True

class Dog(Animal):
    def __init__(self, name, breed):
        # forgot super().__init__(name)
        self.breed = breed

d = Dog("Rex", "Labrador")
d.breed     # "Labrador"
# d.name    # AttributeError: 'Dog' object has no attribute 'name'
# d.alive   # AttributeError

# Fix:
class Dog(Animal):
    def __init__(self, name, breed):
        super().__init__(name)      # sets self.name and self.alive
        self.breed = breed

d = Dog("Rex", "Labrador")
d.name      # "Rex"
d.alive     # True
d.breed     # "Labrador"

# If you don't define __init__ at all, the parent's __init__ is inherited:
class Cat(Animal):
    pass   # no __init__ → uses Animal.__init__

c = Cat("Whiskers")
c.name     # "Whiskers"
c.alive    # True
```

**Takeaway:** If you define `__init__` in a subclass, you must call `super().__init__()` to initialize parent attributes. If you don't define `__init__`, the parent's is inherited automatically.

---

# TRICKY PYTHON BEHAVIORS

---

## Q42. `"" or "default"` returns `"default"`. `"" and "default"` returns `""`. How do `and`/`or` actually work?

`and` and `or` don't return `True`/`False` — they return one of their operands. This is called **short-circuit evaluation**.

```python
# or: returns the FIRST truthy value, or the last value if all are falsy
"" or "default"        # "default" — "" is falsy, so check next
"hello" or "default"   # "hello"   — "hello" is truthy, return it immediately
0 or "" or [] or "found"  # "found" — first truthy value
0 or "" or []          # []        — all falsy, return last

# and: returns the FIRST falsy value, or the last value if all are truthy
"" and "default"       # ""        — "" is falsy, return it immediately
"hello" and "default"  # "default" — "hello" is truthy, so check next
"a" and "b" and "c"    # "c"       — all truthy, return last
"a" and "" and "c"     # ""        — first falsy value

# Practical uses:
# Default values (but see Q43 for the trap)
name = user_input or "Anonymous"

# Guard clauses
result = data and data[0]    # returns data (falsy) if empty, data[0] if not
```

**Takeaway:** `or` returns the first truthy operand (or the last). `and` returns the first falsy operand (or the last). They short-circuit — they stop evaluating as soon as the result is determined.

---

## Q43. `x = None; x or []` vs `x if x is not None else []` — are these always equivalent?

No. `or` treats **all falsy values** as "missing." The ternary only checks for `None`.

```python
# They differ when x is falsy but not None
x = 0
x or []                        # []  — 0 is falsy, so returns []
x if x is not None else []     # 0   — 0 is not None, so returns 0

x = ""
x or []                        # []  — "" is falsy
x if x is not None else []     # ""  — "" is not None

x = False
x or []                        # []  — False is falsy
x if x is not None else []     # False

x = None
x or []                        # []  — same behavior
x if x is not None else []     # []  — same behavior

# When this matters:
# A function that returns 0 as a valid result
def get_count():
    return 0

count = get_count() or 10     # 10 — BUG! 0 was a valid value
count = get_count() if get_count() is not None else 10  # 0 — correct
```

**Takeaway:** `x or default` replaces all falsy values (`0`, `""`, `False`, `[]`, `None`). Use `x if x is not None else default` when you specifically want to replace only `None`.

---

## Q44. `del x` — does this delete the object? Or just the reference?

`del` removes the **name binding**, not the object itself. The object is garbage-collected only when no references remain.

```python
a = [1, 2, 3]
b = a          # b also references the same list

del a          # removes the name 'a'
# print(a)    # NameError: name 'a' is not defined
print(b)       # [1, 2, 3] — the list still exists because b references it

# The object is garbage-collected when reference count drops to 0
import sys
x = [1, 2, 3]
sys.getrefcount(x)   # 2 (x + the temporary reference in getrefcount)
y = x
sys.getrefcount(x)   # 3
del y
sys.getrefcount(x)   # 2

# del can also remove from containers
d = {"a": 1, "b": 2}
del d["a"]             # removes key "a"

lst = [1, 2, 3, 4]
del lst[1]             # removes element at index 1 → [1, 3, 4]
del lst[1:3]           # removes slice → [1]

# del on an attribute
class Foo:
    x = 10
f = Foo()
f.y = 20
del f.y
# f.y  # AttributeError
```

**Takeaway:** `del` removes a name/reference, not the underlying object. The object lives on if other references exist. Python's garbage collector frees memory when no references remain.

---

## Q45. `a = [1,2,3]; a[1:2] = [10,20,30]` — what does `a` look like?

Slice assignment replaces the slice with the new elements, regardless of length.

```python
a = [1, 2, 3]
a[1:2] = [10, 20, 30]   # replace index 1 with three elements
print(a)                  # [1, 10, 20, 30, 3]

# The slice [1:2] is just the element at index 1 (which is 2).
# It gets replaced by [10, 20, 30], so the list grows.

# More examples:
a = [1, 2, 3, 4, 5]
a[1:4] = [99]         # replace 3 elements with 1
print(a)               # [1, 99, 5]

a = [1, 2, 3]
a[1:1] = [10, 20]     # insert at index 1 (replace nothing)
print(a)               # [1, 10, 20, 2, 3]

a = [1, 2, 3, 4, 5]
a[1:4] = []            # delete elements 1-3
print(a)               # [1, 5]

# Slice assignment works with any iterable on the right
a = [1, 2, 3]
a[1:2] = "abc"         # strings are iterable
print(a)               # [1, 'a', 'b', 'c', 3]
```

**Takeaway:** Slice assignment replaces a range of elements with new elements. The replacement can be longer, shorter, or empty — the list resizes accordingly.

---

## Q46. `[0] * 3` creates `[0, 0, 0]`. `[[]] * 3` creates three references to the SAME list. Why?

The `*` operator copies **references**, not objects. For immutable objects this doesn't matter. For mutable objects, all copies point to the same object.

```python
# Immutable — safe
a = [0] * 3
a[0] = 99
print(a)       # [99, 0, 0] — only index 0 changed

# Mutable — dangerous!
b = [[]] * 3
print(b)       # [[], [], []]
b[0].append(1)
print(b)       # [[1], [1], [1]] — ALL three changed!

# Why? b contains three references to the SAME list object
b[0] is b[1]   # True
b[1] is b[2]   # True

# Same problem with dicts
c = [{}] * 3
c[0]["key"] = "value"
print(c)       # [{'key': 'value'}, {'key': 'value'}, {'key': 'value'}]

# Fix: use a list comprehension to create independent objects
b = [[] for _ in range(3)]
b[0].append(1)
print(b)       # [[1], [], []] — independent!

# 2D grid:
# WRONG: grid = [[0] * 3] * 3    — 3 references to same row
# RIGHT: grid = [[0] * 3 for _ in range(3)]  — 3 independent rows
```

**Takeaway:** `[mutable] * n` creates `n` references to the **same** mutable object. Use `[mutable_expr for _ in range(n)]` to create independent copies.

---

## Q47. `dict.keys()`, `.values()`, `.items()` — are these lists? What happens if you modify the dict during iteration?

They are **view objects** — live windows into the dict that update automatically.

```python
d = {"a": 1, "b": 2, "c": 3}

keys = d.keys()
values = d.values()
items = d.items()

type(keys)      # <class 'dict_keys'> — not a list!

# Views reflect changes to the dict
d["d"] = 4
print(keys)     # dict_keys(['a', 'b', 'c', 'd']) — updated automatically!

# Views support set operations (keys and items)
d1 = {"a": 1, "b": 2}
d2 = {"b": 2, "c": 3}
d1.keys() & d2.keys()     # {'b'} — intersection
d1.keys() | d2.keys()     # {'a', 'b', 'c'} — union
d1.items() & d2.items()   # {('b', 2)} — shared key-value pairs

# DANGER: modifying dict size during iteration raises RuntimeError
d = {"a": 1, "b": 2, "c": 3}
try:
    for key in d:
        if key == "b":
            del d[key]     # RuntimeError: dictionary changed size during iteration
except RuntimeError as e:
    print(e)

# Fix: iterate over a copy of the keys
for key in list(d.keys()):   # list() creates a snapshot
    if key == "b":
        del d[key]           # safe — iterating over the snapshot
```

**Takeaway:** `.keys()`, `.values()`, `.items()` return live view objects, not lists. Never add or remove dict entries while iterating over it — iterate over `list(d.keys())` instead.

---

## Q48. `try/except/else/finally` — in what order do they run? What is `else` for?

```python
# Order of execution:
# 1. try block runs
# 2. If exception → except block runs
#    If no exception → else block runs
# 3. finally block ALWAYS runs (even if return/break in try or except)

# else runs ONLY if no exception was raised in try
def safe_divide(a, b):
    try:
        result = a / b
    except ZeroDivisionError:
        print("Cannot divide by zero")
        return None
    else:
        print("Division successful")    # only if no exception
        return result
    finally:
        print("Cleanup: always runs")   # always

safe_divide(10, 2)
# "Division successful"
# "Cleanup: always runs"
# returns 5.0

safe_divide(10, 0)
# "Cannot divide by zero"
# "Cleanup: always runs"
# returns None

# Why else exists: it separates "protected code" from "code that should
# only run if the protected code succeeded"
# Without else, you might accidentally catch exceptions from the success path:

# BAD:
try:
    data = json.loads(text)
    process(data)              # if process() raises, you catch it too!
except json.JSONDecodeError:
    handle_error()

# GOOD:
try:
    data = json.loads(text)
except json.JSONDecodeError:
    handle_error()
else:
    process(data)              # exceptions here are NOT caught

# finally gotcha: it can swallow return values
def f():
    try:
        return 1
    finally:
        return 2       # this overwrites the return from try!
f()   # 2
```

**Takeaway:** `else` runs only on success (no exception). `finally` always runs. Use `else` to keep post-success code outside the `try` block so you don't accidentally catch its exceptions.

---

## Q49. `with open(...) as f` — what happens if an exception is raised inside the block?

The file is **still properly closed**. That's the whole point of context managers.

```python
# The with statement guarantees that __exit__ is called,
# even if an exception occurs inside the block.

try:
    with open("file.txt", "w") as f:
        f.write("hello")
        raise ValueError("something went wrong")
        f.write("this never runs")
except ValueError:
    pass

# f is closed at this point, even though an exception was raised.
f.closed   # True

# Equivalent code without with:
f = open("file.txt", "w")
try:
    f.write("hello")
    raise ValueError("something went wrong")
finally:
    f.close()    # guaranteed to run

# Context managers can optionally suppress exceptions
from contextlib import suppress
with suppress(FileNotFoundError):
    os.remove("nonexistent.txt")    # no error raised

# Multiple context managers (Python 3.10+)
with (
    open("input.txt") as fin,
    open("output.txt", "w") as fout,
):
    fout.write(fin.read())
```

**Takeaway:** `with` guarantees `__exit__` is called even during exceptions. Files, locks, database connections — always use `with` for automatic cleanup.

---

## Q50. Decorators are resolved at definition time, not call time. What does that mean?

When Python encounters `@decorator`, it immediately calls the decorator function and replaces the original function. This happens once, when the module is loaded.

```python
def my_decorator(func):
    print(f"Decorating {func.__name__}")   # runs at DEFINITION time
    def wrapper(*args, **kwargs):
        print(f"Calling {func.__name__}")  # runs at CALL time
        return func(*args, **kwargs)
    return wrapper

@my_decorator
def greet(name):       # "Decorating greet" prints HERE, when this line runs
    return f"Hello, {name}"

# At this point, "Decorating greet" has already been printed,
# even though greet() has never been called.

greet("Alice")   # "Calling greet" prints now

# Practical implication: decorators that register functions
registry = []

def register(func):
    registry.append(func)   # happens at import time
    return func

@register
def handler_a(): pass

@register
def handler_b(): pass

print(registry)   # [handler_a, handler_b] — registered at definition time

# This is how frameworks like Flask work:
# @app.route("/") registers the route when the module loads,
# not when a request comes in.
```

**Takeaway:** `@decorator` runs immediately when the function is defined (at import time). The wrapper it returns is what gets called later. This is why frameworks use decorators for registration.

---

# IMPORTS & MODULES

---

## Q51. `import module` vs `from module import name` — is there a performance difference? Which is preferred?

No meaningful performance difference. The entire module is loaded either way. The difference is namespace and readability.

```python
# import module — loads module, access via module.name
import os
os.path.join("a", "b")    # explicit — you know where join comes from

# from module import name — loads module, binds name directly
from os.path import join
join("a", "b")             # shorter — but less clear where join came from

# from module import * — loads everything into your namespace
from os.path import *      # BAD — pollutes namespace, hard to track origins

# Performance: both forms import the entire module.
# `from X import Y` just adds Y to your local namespace.
# The module is cached in sys.modules after first import — subsequent
# imports are nearly free regardless of form.

import sys
"os" in sys.modules       # True — module is cached

# Guidelines:
# 1. Use `import module` for standard library (import os, import sys)
# 2. Use `from module import name` when you use the name frequently
# 3. Never use `from module import `* in production code
# 4. Alias long names: import numpy as np, import pandas as pd
```

**Takeaway:** Both forms load the entire module. `import module` is more explicit. `from module import name` is more concise. Avoid `import `*. No real performance difference.

---

## Q52. What happens if two modules import each other (circular imports)?

Python handles it by returning a **partially loaded** module, which can lead to `ImportError` or `AttributeError`.

```python
# a.py
from b import func_b    # tries to load b, which tries to load a...

def func_a():
    return "A"

# b.py
from a import func_a    # tries to load a, which is partially loaded

def func_b():
    return "B"

# Running a.py:
# 1. Python starts loading a.py
# 2. Hits `from b import func_b` → starts loading b.py
# 3. b.py hits `from a import func_a`
# 4. a.py is partially loaded — func_a hasn't been defined yet!
# 5. ImportError: cannot import name 'func_a'

# Fix 1: Move import inside the function (lazy import)
# a.py
def func_a():
    from b import func_b   # import happens at call time, not load time
    return func_b()

# Fix 2: Use import module instead of from module import name
# a.py
import b
def func_a():
    return b.func_b()      # b is fully loaded by the time this runs

# Fix 3: Restructure to eliminate the cycle
# Move shared code to a third module that both import
```

**Takeaway:** Circular imports cause partially-loaded modules. Fix by using lazy imports (import inside functions), `import module` style, or restructuring to eliminate the cycle.

---

## Q53. `if __name__ == "__main__"` — what is `__name__` and why is this pattern used?

`__name__` is a special variable Python sets automatically. When a file is run directly, `__name__` is `"__main__"`. When it's imported, `__name__` is the module name.

```python
# mymodule.py
print(f"__name__ is: {__name__}")

def greet(name):
    return f"Hello, {name}"

if __name__ == "__main__":
    # This block runs ONLY when the file is executed directly
    print(greet("World"))

# Running directly:
# $ python mymodule.py
# __name__ is: __main__
# Hello, World

# Importing from another file:
# >>> import mymodule
# __name__ is: mymodule
# (the if block does NOT run)

# Why this matters:
# - You can have a module that's both importable AND runnable
# - Tests and utilities can be in the same file as library code
# - Prevents side effects when importing
```

**Takeaway:** `__name__ == "__main__"` is `True` only when the file is run directly, not when imported. It lets a file serve as both a library module and a standalone script.

---

## Q54. You modify a list inside an imported module. Does the change persist across imports?

Yes. Modules are cached in `sys.modules` after the first import. All subsequent imports get the same module object.

```python
# config.py
settings = {"debug": False, "items": [1, 2, 3]}

# a.py
import config
config.settings["debug"] = True
config.settings["items"].append(4)

# b.py (imported AFTER a.py runs)
import config
print(config.settings["debug"])   # True — sees a.py's change!
print(config.settings["items"])   # [1, 2, 3, 4] — sees a.py's mutation!

# Why? Both a.py and b.py get the SAME module object from sys.modules.
# Module-level mutable objects are effectively global singletons.

import sys
id(sys.modules["config"]) == id(config)   # True — same object

# This is sometimes used intentionally for shared state (module-level config).
# But it can cause surprising bugs when modules have side effects on import.

# To get a fresh module (rarely needed):
import importlib
importlib.reload(config)   # re-executes config.py
```

**Takeaway:** Modules are singletons — imported once and cached. Mutating module-level objects is visible to all importers. This is by design but can be surprising.

---

# ADVANCED

---

## Q55. `x = 5` stores the value. `x = [1,2,3]` stores a reference. Is this distinction true?

No — in Python, **everything is a reference**. Variables are names that refer to objects. Even `x = 5` binds the name `x` to an integer object.

```python
# ALL variables in Python are references to objects
x = 5
id(x)           # memory address of the integer object 5

y = 5
id(y)           # same address! Python caches small ints
x is y          # True — same object

# The difference is mutability:
# Immutable (int, str, tuple, float, bool, frozenset):
a = 5
b = a
a = a + 1       # creates a NEW int object 6, rebinds a
print(b)        # 5 — unchanged (b still references the old object)

# Mutable (list, dict, set, custom objects):
a = [1, 2, 3]
b = a
a.append(4)     # mutates the SAME object that b references
print(b)        # [1, 2, 3, 4] — changed!

# Key insight:
# Assignment (=) always rebinds the name to a new object.
# Mutation (.append, []=, etc.) modifies the existing object.
# For immutable objects, there ARE no mutation operations, so
# it looks like "storing a value" — but it's still a reference.
```

**Takeaway:** Every Python variable is a reference (pointer) to an object. The practical difference is mutability: immutable objects can't be changed in place, so rebinding a name doesn't affect other references.

---

## Q56. What is the GIL? Does it mean Python is always single-threaded?

The **Global Interpreter Lock (GIL)** is a mutex that allows only one thread to execute Python bytecode at a time. But Python is not always single-threaded.

```python
# The GIL prevents true parallel execution of PYTHON CODE in threads.
# But it does NOT prevent parallelism in these cases:

# 1. I/O operations release the GIL
import threading
import urllib.request

# These threads run concurrently because network I/O releases the GIL
def fetch(url):
    urllib.request.urlopen(url).read()

threads = [threading.Thread(target=fetch, args=(url,)) for url in urls]

# 2. C extensions can release the GIL
# NumPy, pandas, scikit-learn release the GIL during computation
# So numpy matrix multiplication IS parallel across threads

# 3. multiprocessing bypasses the GIL entirely
from multiprocessing import Pool
# Each process has its own GIL → true parallelism

# 4. Free-threaded Python (PEP 703, Python 3.13+)
# Experimental build with no GIL at all

# When the GIL matters:
# - CPU-bound Python code in threads → NO speedup, use multiprocessing
# - I/O-bound code in threads → DOES speed up, GIL is released during I/O
# - C extensions that release the GIL → DOES speed up

import threading
# CPU-bound: threading gives NO speedup
def count():
    i = 0
    while i < 10_000_000:
        i += 1

# This is NOT faster than running sequentially:
t1 = threading.Thread(target=count)
t2 = threading.Thread(target=count)
```

**Takeaway:** The GIL prevents parallel Python bytecode execution in threads. It does NOT affect I/O-bound threading, C extensions, or multiprocessing. For CPU-bound parallelism, use `multiprocessing`.

---

## Q57. `async def f()` defines a coroutine. Calling `f()` does NOT run it. Why?

Calling a coroutine function returns a **coroutine object** — a suspended computation that must be driven by an event loop.

```python
import asyncio

async def greet():
    print("Hello!")
    return 42

# Calling the function does NOT execute it
result = greet()
print(type(result))   # <class 'coroutine'>
print(result)          # <coroutine object greet at 0x...>
# "Hello!" was NOT printed!

# You get a RuntimeWarning: coroutine 'greet' was never awaited

# To actually run it, you need an event loop:

# Option 1: asyncio.run() — creates event loop and runs until complete
result = asyncio.run(greet())   # prints "Hello!", result is 42

# Option 2: await inside another coroutine
async def main():
    result = await greet()       # drives the coroutine to completion
    print(result)                # 42

asyncio.run(main())

# Why this design?
# Coroutines are LAZY — they let the event loop decide WHEN to run them.
# This enables concurrency: multiple coroutines can be interleaved.

async def main():
    # These run concurrently, not sequentially
    results = await asyncio.gather(
        fetch("url1"),
        fetch("url2"),
        fetch("url3"),
    )
```

**Takeaway:** `async def` creates a coroutine function. Calling it returns a coroutine object (a suspended computation). You must `await` it or pass it to `asyncio.run()`/`asyncio.gather()` to actually execute it.

---

## Q58. `@property` lets you access a method like an attribute. How is this different from just using an attribute?

`@property` lets you add logic (validation, computation, laziness) while keeping the clean `obj.attr` syntax.

```python
# Plain attribute — no control
class Circle:
    def __init__(self, radius):
        self.radius = radius

c = Circle(-5)     # no validation — -5 is accepted

# With @property — you get control
class Circle:
    def __init__(self, radius):
        self.radius = radius     # calls the setter!

    @property
    def radius(self):
        return self._radius

    @radius.setter
    def radius(self, value):
        if value < 0:
            raise ValueError("Radius cannot be negative")
        self._radius = value

    @property
    def area(self):               # computed property — no storage
        return 3.14159 * self._radius ** 2

c = Circle(5)
c.radius         # 5 — looks like an attribute, calls getter
c.area           # 78.5... — computed on access, not stored

c.radius = 10    # looks like assignment, calls setter with validation
# c.radius = -1  # ValueError!

# Read-only property (no setter)
# c.area = 100   # AttributeError: can't set attribute

# Key differences from plain attributes:
# 1. Validation on set
# 2. Computed values on get
# 3. Read-only attributes (no setter)
# 4. API stability — you can change from attribute to property
#    without changing how callers use it (no parentheses needed)
```

**Takeaway:** `@property` adds getter/setter logic behind attribute-like syntax. Use it for validation, computed values, and read-only attributes — all without changing the caller's API.

---

## Q59. `__slots__` prevents adding new attributes. How does it reduce memory?

Normally, each instance has a `__dict__` (a hash table) for storing attributes. `__slots__` replaces it with a fixed-size array, eliminating the per-instance dict overhead.

```python
import sys

class WithoutSlots:
    def __init__(self, x, y):
        self.x = x
        self.y = y

class WithSlots:
    __slots__ = ("x", "y")
    def __init__(self, x, y):
        self.x = x
        self.y = y

a = WithoutSlots(1, 2)
b = WithSlots(1, 2)

# Memory comparison
sys.getsizeof(a) + sys.getsizeof(a.__dict__)   # ~152 bytes (approx)
sys.getsizeof(b)                                  # ~56 bytes (approx)

# Why? __dict__ is a hash table with overhead:
# - The dict object itself (~64 bytes)
# - Key storage, hash values, etc.
# __slots__ uses a compact struct — just pointers to values

# Tradeoffs:
# Cannot add arbitrary attributes
b.z = 3   # AttributeError: 'WithSlots' object has no attribute 'z'

# Cannot use __dict__
# b.__dict__   # AttributeError

# When to use __slots__:
# - Many instances (thousands/millions) where memory matters
# - Data-heavy classes like ORM rows, data points, game entities
# - Slightly faster attribute access (direct offset vs dict lookup)

# When NOT to use __slots__:
# - Prototyping / exploratory code
# - Classes that need dynamic attributes
# - When you don't have memory pressure

# Can combine with inheritance (both classes need __slots__)
class Point3D(WithSlots):
    __slots__ = ("z",)    # adds z to x, y from parent
```

**Takeaway:** `__slots__` replaces the per-instance `__dict__` with a fixed-size structure, saving ~40-60% memory. Use it for classes with many instances. The tradeoff is no dynamic attribute creation.

---

## Q60. `deepcopy` vs `copy` — when does shallow copy fail?

Shallow copy copies only the top level. Deep copy recursively copies everything. Shallow copy fails when you have nested mutable objects.

```python
import copy

# Shallow copy — copies the outer object, but inner objects are shared
original = {"name": "Alice", "scores": [90, 85, 95]}

shallow = copy.copy(original)
shallow["name"] = "Bob"          # doesn't affect original (rebinding)
shallow["scores"].append(100)    # DOES affect original (mutating shared list)

print(original["scores"])  # [90, 85, 95, 100] — mutated!

# Deep copy — recursively copies everything
original = {"name": "Alice", "scores": [90, 85, 95]}

deep = copy.deepcopy(original)
deep["scores"].append(100)

print(original["scores"])  # [90, 85, 95] — unaffected!

# When shallow copy is fine:
# - Flat structures (no nested mutables)
# - When you intentionally want shared inner objects

# When you need deep copy:
# - Nested lists/dicts that you'll mutate independently
# - Trees, graphs, any recursive data structure
# - When you're unsure — deep copy is always safe (but slower)

# Visual summary:
# original = [1, [2, 3], {4: 5}]
#
# shallow = copy.copy(original)
# original[0]  and  shallow[0]  → same 1 (immutable, doesn't matter)
# original[1]  and  shallow[1]  → same [2, 3] object (SHARED!)
# original[2]  and  shallow[2]  → same {4: 5} object (SHARED!)
#
# deep = copy.deepcopy(original)
# original[1]  and  deep[1]  → different [2, 3] objects (INDEPENDENT)
# original[2]  and  deep[2]  → different {4: 5} objects (INDEPENDENT)

# Deep copy handles circular references
a = []
a.append(a)
b = copy.deepcopy(a)   # works! b is a self-referencing list, independent of a
b is a         # False
b[0] is b      # True — preserved the structure
```

**Takeaway:** Shallow copy shares nested mutable objects — mutations propagate. Deep copy creates fully independent copies at every level. Use deep copy when you have nested mutables you'll modify independently.

---

# QUICK REFERENCE: COMMON GOTCHAS SUMMARY


| Gotcha                       | What Happens                  | Fix                                   |
| ---------------------------- | ----------------------------- | ------------------------------------- |
| `{}`                         | Creates dict, not set         | Use `set()` for empty set             |
| `(1)`                        | Just integer 1, not tuple     | Use `(1,)` with trailing comma        |
| `b = a` (mutable)            | Shared reference              | Use `.copy()` or `copy.deepcopy()`    |
| `def f(x=[])`                | Shared mutable default        | Use `def f(x=None)`                   |
| `0.1 + 0.2`                  | Not exactly 0.3               | Use `math.isclose()` or `Decimal`     |
| `round(0.5)`                 | Returns 0 (banker's rounding) | Use `Decimal` with `ROUND_HALF_UP`    |
| `[[]] * 3`                   | Three refs to same list       | Use `[[] for _ in range(3)]`          |
| `x is 257`                   | May be True or False          | Always use `==` for values            |
| `del x`                      | Removes name, not object      | Object lives until no refs remain     |
| Circular imports             | Partially loaded modules      | Lazy imports or restructure           |
| Modify dict during iteration | RuntimeError                  | Iterate over `list(d.keys())`         |
| `or` for defaults            | Replaces all falsy values     | Use `x if x is not None else default` |


---

*60 questions, 60 answers. Run the code examples to internalize the concepts.*