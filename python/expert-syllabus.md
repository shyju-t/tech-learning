# Python Expert Learning Guide

A comprehensive explanation of every topic in the Python Expert Syllabus.

---

# PHASE 1: FOUNDATIONS

---

## 1.1 Variables, Operators, Expressions

### Variables
A variable is a name that refers to a value stored in memory. Python uses dynamic typing — you don't declare a type, it is inferred at runtime.

```python
name = "Alice"
age = 30
pi = 3.14159
is_active = True
```

Variable names follow these rules:
- Must start with a letter or underscore
- Can contain letters, digits, underscores
- Case-sensitive (`name` and `Name` are different)
- Cannot be a reserved keyword (`if`, `for`, `class`, etc.)

### Operators
| Category | Operators | Example |
|----------|-----------|---------|
| Arithmetic | `+`, `-`, `*`, `/`, `//`, `%`, `**` | `7 // 2 = 3` |
| Comparison | `==`, `!=`, `<`, `>`, `<=`, `>=` | `5 > 3` → `True` |
| Logical | `and`, `or`, `not` | `True and False` → `False` |
| Assignment | `=`, `+=`, `-=`, `*=`, `/=` | `x += 1` |
| Bitwise | `&`, `\|`, `^`, `~`, `<<`, `>>` | `5 & 3 = 1` |
| Identity | `is`, `is not` | `x is None` |
| Membership | `in`, `not in` | `"a" in "abc"` |

### Expressions
An expression is any combination of values and operators that evaluates to a result.

```python
result = (10 + 5) * 2 / 3   # arithmetic expression
is_valid = age >= 18 and name != ""  # boolean expression
```

---

## 1.2 Strings, Numbers, Booleans

### Strings
Strings are immutable sequences of Unicode characters.

```python
s = "Hello, World!"
s = 'single quotes work too'
s = """multi
line string"""

# Common operations
len(s)              # length
s.upper()           # "HELLO, WORLD!"
s.lower()           # "hello, world!"
s.strip()           # remove leading/trailing whitespace
s.split(",")        # ['Hello', ' World!']
s.replace("l", "L") # "HeLLo, WorLd!"
s[0]                # "H" (indexing)
s[1:5]              # "ello" (slicing)
s[::-1]             # reverse string

# f-strings (Python 3.6+) — preferred way to format
name = "Alice"
age = 30
print(f"{name} is {age} years old")  # Alice is 30 years old
print(f"{2 ** 10 = }")               # 2 ** 10 = 1024
```

### Numbers
```python
# Integer
x = 42
x = 1_000_000      # underscores for readability

# Float
y = 3.14
y = 1.5e10         # scientific notation

# Complex
z = 2 + 3j

# Decimal (for precise financial calculations)
from decimal import Decimal
d = Decimal("0.1") + Decimal("0.2")  # 0.3 (exact)

# Integer division and modulo
10 // 3   # 3  (floor division)
10 % 3    # 1  (remainder)
divmod(10, 3)  # (3, 1)
```

### Booleans
```python
True and False    # False
True or False     # True
not True          # False

# Falsy values: False, None, 0, 0.0, "", [], {}, set()
# Everything else is truthy
bool(0)     # False
bool("")    # False
bool([])    # False
bool("hi")  # True
bool(1)     # True
```

---

## 1.3 Lists, Tuples, Sets, Dictionaries

### Lists
Ordered, mutable sequences that can hold mixed types.

```python
fruits = ["apple", "banana", "cherry"]

# Access
fruits[0]       # "apple"
fruits[-1]      # "cherry" (last item)
fruits[1:3]     # ["banana", "cherry"]

# Modify
fruits.append("date")         # add to end
fruits.insert(1, "avocado")   # insert at index
fruits.remove("banana")       # remove by value
fruits.pop()                  # remove and return last item
fruits.pop(0)                 # remove and return at index

# Other operations
len(fruits)
fruits.sort()
fruits.reverse()
sorted(fruits)          # returns new sorted list
fruits.count("apple")   # count occurrences
fruits.index("cherry")  # find index
```

### Tuples
Ordered, immutable sequences. Faster than lists, used for fixed data.

```python
point = (3, 5)
rgb = (255, 128, 0)

# Unpacking
x, y = point
r, g, b = rgb

# Single element tuple needs a trailing comma
single = (42,)

# Named tuples — self-documenting tuples
from collections import namedtuple
Point = namedtuple("Point", ["x", "y"])
p = Point(3, 5)
p.x   # 3
p.y   # 5
```

### Sets
Unordered collections of unique elements. Great for membership tests and removing duplicates.

```python
s = {1, 2, 3, 3, 2}   # {1, 2, 3}
s = set([1, 2, 3])     # from iterable

s.add(4)
s.remove(2)
s.discard(99)          # no error if not found

# Set operations
a = {1, 2, 3}
b = {2, 3, 4}
a | b    # union:        {1, 2, 3, 4}
a & b    # intersection: {2, 3}
a - b    # difference:   {1}
a ^ b    # symmetric difference: {1, 4}

2 in a   # True — O(1) lookup
```

### Dictionaries
Key-value stores. Keys must be hashable (strings, numbers, tuples). Ordered since Python 3.7.

```python
person = {"name": "Alice", "age": 30}

# Access
person["name"]            # "Alice"
person.get("age")         # 30
person.get("email", "")   # "" (default if key missing)

# Modify
person["email"] = "alice@example.com"
person.update({"age": 31, "city": "NYC"})
del person["city"]
person.pop("email")

# Iteration
for key in person:              # keys
for key, value in person.items():
for value in person.values():

# Useful patterns
d = {}
d.setdefault("count", 0)   # set if not present
d["count"] += 1

# Merging dicts (Python 3.9+)
merged = dict1 | dict2
```

---

## 1.4 Type Casting and type() Introspection

```python
# Casting
int("42")        # 42
float("3.14")    # 3.14
str(100)         # "100"
list("abc")      # ["a", "b", "c"]
tuple([1,2,3])   # (1, 2, 3)
set([1,2,2,3])   # {1, 2, 3}
bool(0)          # False

# type() — returns the type of an object
type(42)         # <class 'int'>
type("hello")    # <class 'str'>
type([])         # <class 'list'>

# isinstance() — preferred for type checking
isinstance(42, int)          # True
isinstance(42, (int, float)) # True — checks multiple types

# __class__ attribute
(42).__class__   # <class 'int'>
```

---

## 1.5 Control Flow

### if / elif / else
```python
score = 85

if score >= 90:
    grade = "A"
elif score >= 80:
    grade = "B"
elif score >= 70:
    grade = "C"
else:
    grade = "F"
```

### match / case (Python 3.10+)
Structural pattern matching — more powerful than a switch statement.

```python
command = "quit"

match command:
    case "quit":
        print("Quitting...")
    case "help":
        print("Showing help...")
    case _:
        print("Unknown command")

# Matching with structure
point = (1, 0)
match point:
    case (0, 0):
        print("Origin")
    case (x, 0):
        print(f"On x-axis at {x}")
    case (0, y):
        print(f"On y-axis at {y}")
    case (x, y):
        print(f"Point at {x}, {y}")
```

### for loops
```python
# Iterating over a sequence
for item in ["a", "b", "c"]:
    print(item)

# Range
for i in range(5):       # 0, 1, 2, 3, 4
for i in range(1, 10, 2): # 1, 3, 5, 7, 9

# enumerate — get index and value
for i, char in enumerate("abc"):
    print(i, char)   # 0 a, 1 b, 2 c

# zip — iterate multiple sequences together
names = ["Alice", "Bob"]
ages = [30, 25]
for name, age in zip(names, ages):
    print(f"{name}: {age}")
```

### while loops
```python
count = 0
while count < 5:
    print(count)
    count += 1

# while with else — else runs if loop completes without break
while count < 5:
    count += 1
else:
    print("Done")
```

### break, continue, pass
```python
# break — exit the loop
for i in range(10):
    if i == 5:
        break    # stops at 5

# continue — skip to next iteration
for i in range(10):
    if i % 2 == 0:
        continue    # skip even numbers
    print(i)        # prints 1, 3, 5, 7, 9

# pass — placeholder that does nothing
def todo_function():
    pass    # implement later
```

### Comprehensions
Concise syntax for creating collections.

```python
# List comprehension
squares = [x**2 for x in range(10)]
evens = [x for x in range(20) if x % 2 == 0]

# Dict comprehension
word_lengths = {word: len(word) for word in ["apple", "banana"]}

# Set comprehension
unique_lengths = {len(word) for word in ["apple", "hi", "cat"]}

# Generator expression (lazy — doesn't create list in memory)
total = sum(x**2 for x in range(1000))

# Nested comprehension
matrix = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
flat = [num for row in matrix for num in row]
```

---

## 1.6 Functions

### Defining Functions
```python
def greet(name):
    """Docstring: explains what the function does."""
    return f"Hello, {name}!"

result = greet("Alice")
```

### Arguments
```python
# Positional arguments
def add(a, b):
    return a + b

# Keyword arguments
def power(base, exponent=2):   # default value
    return base ** exponent

power(3)        # 9  (exponent defaults to 2)
power(3, 3)     # 27
power(base=2, exponent=8)  # 256

# *args — collect extra positional args as a tuple
def sum_all(*args):
    return sum(args)

sum_all(1, 2, 3, 4)   # 10

# **kwargs — collect extra keyword args as a dict
def print_info(**kwargs):
    for key, value in kwargs.items():
        print(f"{key}: {value}")

print_info(name="Alice", age=30)

# Combining all types
def complex_func(a, b, *args, keyword_only, **kwargs):
    pass
```

### Scope — LEGB Rule
Python resolves names in this order:
1. **L**ocal — inside the current function
2. **E**nclosing — in enclosing function (for nested functions)
3. **G**lobal — at module level
4. **B**uilt-in — Python's built-in names

```python
x = "global"

def outer():
    x = "enclosing"
    def inner():
        x = "local"
        print(x)    # "local"
    inner()
    print(x)        # "enclosing"

outer()
print(x)            # "global"

# global and nonlocal keywords
count = 0
def increment():
    global count    # refer to global variable
    count += 1

def make_counter():
    count = 0
    def increment():
        nonlocal count   # refer to enclosing scope
        count += 1
        return count
    return increment
```

### Lambda Functions
Anonymous single-expression functions.

```python
square = lambda x: x ** 2
square(5)   # 25

# Common use with sorted, map, filter
data = [{"name": "Bob", "age": 25}, {"name": "Alice", "age": 30}]
sorted_data = sorted(data, key=lambda d: d["age"])

numbers = [1, 2, 3, 4, 5]
doubled = list(map(lambda x: x * 2, numbers))
evens = list(filter(lambda x: x % 2 == 0, numbers))
```

---

# PHASE 2: INTERMEDIATE

---

## 2.1 Object-Oriented Programming

### Classes and Instances
```python
class Dog:
    species = "Canis familiaris"   # class attribute (shared by all instances)

    def __init__(self, name, breed):
        self.name = name            # instance attribute
        self.breed = breed

    def speak(self):
        return f"{self.name} says Woof!"

    def __repr__(self):
        return f"Dog(name={self.name!r}, breed={self.breed!r})"

dog = Dog("Rex", "German Shepherd")
dog.speak()    # "Rex says Woof!"
dog.species    # "Canis familiaris"
```

### Inheritance
```python
class Animal:
    def __init__(self, name):
        self.name = name

    def speak(self):
        raise NotImplementedError

class Cat(Animal):
    def speak(self):
        return f"{self.name} says Meow!"

class Dog(Animal):
    def speak(self):
        return f"{self.name} says Woof!"

# super() — call parent method
class PoliceDog(Dog):
    def __init__(self, name, badge_number):
        super().__init__(name)        # call Dog.__init__
        self.badge_number = badge_number
```

### Multiple Inheritance and MRO
Python uses the C3 linearization algorithm (MRO) to determine which method to call.

```python
class A:
    def hello(self): return "A"

class B(A):
    def hello(self): return "B"

class C(A):
    def hello(self): return "C"

class D(B, C):
    pass

D().hello()     # "B" — follows MRO: D → B → C → A
D.__mro__       # shows the full resolution order
```

### Dunder / Magic Methods
Special methods that enable operator overloading and Python protocol integration.

```python
class Vector:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def __repr__(self):         # unambiguous representation
        return f"Vector({self.x}, {self.y})"

    def __str__(self):          # human-readable string
        return f"({self.x}, {self.y})"

    def __add__(self, other):   # v1 + v2
        return Vector(self.x + other.x, self.y + other.y)

    def __eq__(self, other):    # v1 == v2
        return self.x == other.x and self.y == other.y

    def __len__(self):          # len(v)
        return 2

    def __iter__(self):         # for item in v
        yield self.x
        yield self.y

    def __getitem__(self, index):  # v[0]
        return (self.x, self.y)[index]
```

### @property, @staticmethod, @classmethod
```python
class Circle:
    PI = 3.14159

    def __init__(self, radius):
        self._radius = radius

    @property
    def radius(self):               # getter
        return self._radius

    @radius.setter
    def radius(self, value):        # setter
        if value < 0:
            raise ValueError("Radius cannot be negative")
        self._radius = value

    @property
    def area(self):                 # computed property
        return self.PI * self._radius ** 2

    @classmethod
    def from_diameter(cls, diameter):   # alternative constructor
        return cls(diameter / 2)

    @staticmethod
    def is_valid_radius(value):     # utility — no access to cls or self
        return value >= 0

c = Circle(5)
c.area          # 78.53...
c.radius = 10
Circle.from_diameter(20)
Circle.is_valid_radius(5)  # True
```

### Abstract Classes
Enforce that subclasses implement certain methods.

```python
from abc import ABC, abstractmethod

class Shape(ABC):
    @abstractmethod
    def area(self):
        pass

    @abstractmethod
    def perimeter(self):
        pass

class Rectangle(Shape):
    def __init__(self, w, h):
        self.w, self.h = w, h

    def area(self):
        return self.w * self.h

    def perimeter(self):
        return 2 * (self.w + self.h)

# Shape()  # TypeError — cannot instantiate abstract class
```

---

## 2.2 Modules & Packages

### Import System
```python
import math                    # import module
from math import sqrt, pi      # import specific names
from math import sqrt as sq    # alias
import numpy as np             # common alias pattern

# Relative imports (inside packages)
from . import sibling_module
from ..parent import something
```

### Standard Library Highlights

**os & pathlib**
```python
import os
os.getcwd()
os.listdir(".")
os.path.join("folder", "file.txt")

from pathlib import Path
p = Path("folder") / "file.txt"   # path joining
p.exists()
p.read_text()
p.write_text("content")
list(Path(".").glob("**/*.py"))    # find all python files
```

**collections**
```python
from collections import Counter, defaultdict, deque, OrderedDict

# Counter — count occurrences
words = ["apple", "banana", "apple", "cherry"]
Counter(words)    # Counter({'apple': 2, 'banana': 1, 'cherry': 1})

# defaultdict — dict with default values
dd = defaultdict(list)
dd["key"].append(1)    # no KeyError

# deque — double-ended queue, O(1) on both ends
q = deque([1, 2, 3])
q.appendleft(0)    # [0, 1, 2, 3]
q.popleft()        # 0
```

**itertools**
```python
import itertools

list(itertools.chain([1,2], [3,4]))          # [1, 2, 3, 4]
list(itertools.combinations([1,2,3], 2))     # [(1,2), (1,3), (2,3)]
list(itertools.permutations([1,2,3], 2))     # all 2-perms
list(itertools.product([1,2], [3,4]))        # cartesian product
list(itertools.islice(itertools.count(), 5)) # [0, 1, 2, 3, 4]
list(itertools.groupby([1,1,2,2,3], key=lambda x: x))
```

**functools**
```python
from functools import reduce, partial, lru_cache, wraps

# reduce
reduce(lambda acc, x: acc + x, [1,2,3,4])  # 10

# partial — fix some arguments of a function
def power(base, exp): return base ** exp
square = partial(power, exp=2)
square(5)   # 25

# lru_cache — memoize function results
@lru_cache(maxsize=None)
def fibonacci(n):
    if n < 2: return n
    return fibonacci(n-1) + fibonacci(n-2)
```

### Virtual Environments
```bash
python -m venv .venv           # create virtual environment
source .venv/bin/activate      # activate (macOS/Linux)
.venv\Scripts\activate         # activate (Windows)

pip install requests           # install package
pip freeze > requirements.txt  # save dependencies
pip install -r requirements.txt # install from file
```

---

## 2.3 Error Handling

```python
# Basic try/except
try:
    result = 10 / 0
except ZeroDivisionError as e:
    print(f"Error: {e}")

# Multiple exceptions
try:
    value = int(input("Enter a number: "))
except ValueError:
    print("Not a valid number")
except KeyboardInterrupt:
    print("Interrupted")

# else — runs if no exception was raised
try:
    f = open("file.txt")
except FileNotFoundError:
    print("File not found")
else:
    content = f.read()    # only runs if file opened successfully
    f.close()

# finally — always runs (cleanup)
try:
    f = open("file.txt")
    data = f.read()
except FileNotFoundError:
    data = ""
finally:
    f.close()   # always executed

# Custom exceptions
class InsufficientFundsError(Exception):
    def __init__(self, amount, balance):
        self.amount = amount
        self.balance = balance
        super().__init__(f"Cannot withdraw {amount}, balance is {balance}")

# Exception chaining
try:
    open("missing.txt")
except FileNotFoundError as e:
    raise RuntimeError("Config could not be loaded") from e
```

---

## 2.4 File I/O

```python
# Reading a file
with open("data.txt", "r") as f:
    content = f.read()        # entire file as string
    lines = f.readlines()     # list of lines
    for line in f:            # iterate line by line (memory efficient)
        print(line.strip())

# Writing a file
with open("output.txt", "w") as f:    # "w" overwrites
    f.write("Hello\n")

with open("log.txt", "a") as f:       # "a" appends
    f.write("New entry\n")

# Binary files
with open("image.png", "rb") as f:
    data = f.read()

# JSON
import json
data = {"name": "Alice", "age": 30}
with open("data.json", "w") as f:
    json.dump(data, f, indent=2)

with open("data.json") as f:
    loaded = json.load(f)

# From/to string
json_str = json.dumps(data)
data = json.loads(json_str)

# CSV
import csv
with open("data.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["name", "age"])
    writer.writeheader()
    writer.writerow({"name": "Alice", "age": 30})

with open("data.csv") as f:
    reader = csv.DictReader(f)
    for row in reader:
        print(row)
```

### Custom Context Managers
```python
# Using __enter__ and __exit__
class Timer:
    import time
    def __enter__(self):
        self.start = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.elapsed = time.time() - self.start
        return False  # don't suppress exceptions

with Timer() as t:
    # do work
    pass
print(f"Elapsed: {t.elapsed:.2f}s")

# Using contextlib
from contextlib import contextmanager

@contextmanager
def managed_resource():
    resource = acquire_resource()
    try:
        yield resource
    finally:
        release_resource(resource)
```

---

# PHASE 3: ADVANCED PYTHON

---

## 3.1 Functional Programming

### Higher-Order Functions
Functions that take or return other functions.

```python
# map — apply function to each element
numbers = [1, 2, 3, 4, 5]
squared = list(map(lambda x: x**2, numbers))

# filter — keep elements where function returns True
evens = list(filter(lambda x: x % 2 == 0, numbers))

# reduce — accumulate a result
from functools import reduce
product = reduce(lambda acc, x: acc * x, numbers)   # 120

# Prefer comprehensions over map/filter for readability
squared = [x**2 for x in numbers]
evens = [x for x in numbers if x % 2 == 0]
```

### Closures
A closure is a function that retains access to variables from its enclosing scope even after that scope has finished.

```python
def make_multiplier(n):
    def multiplier(x):
        return x * n    # n is "closed over"
    return multiplier

double = make_multiplier(2)
triple = make_multiplier(3)

double(5)   # 10
triple(5)   # 15
```

### Decorators
A decorator is a function that wraps another function to modify or extend its behavior.

```python
import functools
import time

def timer(func):
    @functools.wraps(func)   # preserve original function metadata
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        print(f"{func.__name__} took {time.time() - start:.4f}s")
        return result
    return wrapper

@timer
def slow_function():
    time.sleep(1)

slow_function()   # "slow_function took 1.0002s"

# Decorator with arguments
def repeat(n):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for _ in range(n):
                result = func(*args, **kwargs)
            return result
        return wrapper
    return decorator

@repeat(3)
def greet(name):
    print(f"Hello, {name}!")

greet("Alice")   # prints 3 times
```

---

## 3.2 Generators & Iterators

### Iterators
Any object with `__iter__` and `__next__` methods.

```python
class CountUp:
    def __init__(self, start, stop):
        self.current = start
        self.stop = stop

    def __iter__(self):
        return self

    def __next__(self):
        if self.current >= self.stop:
            raise StopIteration
        value = self.current
        self.current += 1
        return value

for n in CountUp(1, 5):
    print(n)    # 1, 2, 3, 4
```

### Generators
A simpler way to create iterators using `yield`. They produce values lazily (one at a time), saving memory.

```python
def count_up(start, stop):
    current = start
    while current < stop:
        yield current
        current += 1

gen = count_up(1, 5)
next(gen)   # 1
next(gen)   # 2

# Generator expression (like list comprehension but lazy)
squares = (x**2 for x in range(1_000_000))  # no memory spike
total = sum(squares)

# yield from — delegate to another generator
def chain(*iterables):
    for iterable in iterables:
        yield from iterable

# Practical example: reading large files
def read_large_file(path):
    with open(path) as f:
        for line in f:
            yield line.strip()

for line in read_large_file("big.log"):
    process(line)
```

### itertools Mastery
```python
import itertools

# Infinite iterators
itertools.count(start=0, step=1)     # 0, 1, 2, 3, ...
itertools.cycle([1, 2, 3])           # 1, 2, 3, 1, 2, 3, ...
itertools.repeat(10, times=3)        # 10, 10, 10

# Combining iterators
itertools.chain("ABC", "DEF")        # A B C D E F
itertools.chain.from_iterable(["AB", "CD"])

# Filtering
itertools.islice(range(100), 5, 15)  # elements 5..14
itertools.takewhile(lambda x: x < 5, [1,3,5,7])  # 1, 3
itertools.dropwhile(lambda x: x < 5, [1,3,5,7])  # 5, 7

# Combinatorics
itertools.combinations("ABCD", 2)
itertools.combinations_with_replacement("AB", 3)
itertools.permutations("ABC", 2)
itertools.product([0,1], repeat=3)   # binary numbers 000..111

# Grouping
data = sorted([("a", 1), ("b", 2), ("a", 3)], key=lambda x: x[0])
for key, group in itertools.groupby(data, key=lambda x: x[0]):
    print(key, list(group))
```

---

## 3.3 Concurrency

### Threading
Multiple threads share memory space. Useful for I/O-bound tasks. The GIL prevents true parallel CPU execution.

```python
import threading

def download(url):
    # simulate I/O work
    pass

threads = []
for url in urls:
    t = threading.Thread(target=download, args=(url,))
    threads.append(t)
    t.start()

for t in threads:
    t.join()    # wait for all threads to finish

# Thread safety with Lock
counter = 0
lock = threading.Lock()

def increment():
    global counter
    with lock:
        counter += 1
```

### Multiprocessing
Each process has its own memory space. Bypasses the GIL — true parallelism for CPU-bound tasks.

```python
from multiprocessing import Pool, Process

def cpu_heavy(n):
    return sum(i**2 for i in range(n))

# Process pool — distribute work across cores
with Pool(processes=4) as pool:
    results = pool.map(cpu_heavy, [100_000, 200_000, 300_000])

# Individual processes
def worker(data):
    print(f"Processing {data}")

p = Process(target=worker, args=("task",))
p.start()
p.join()
```

### asyncio
Single-threaded concurrency using an event loop. Ideal for I/O-bound tasks with many concurrent operations (web requests, databases).

```python
import asyncio
import aiohttp    # async HTTP client

async def fetch(session, url):
    async with session.get(url) as response:
        return await response.text()

async def main():
    async with aiohttp.ClientSession() as session:
        tasks = [fetch(session, url) for url in urls]
        results = await asyncio.gather(*tasks)
    return results

asyncio.run(main())

# async generators
async def async_range(n):
    for i in range(n):
        await asyncio.sleep(0)
        yield i

async def consume():
    async for value in async_range(5):
        print(value)
```

### When to Use Which
| Scenario | Use |
|----------|-----|
| Many I/O operations (HTTP, DB, disk) | `asyncio` |
| CPU-intensive computation | `multiprocessing` |
| Simple concurrent I/O without async | `threading` |
| Mixing CPU + I/O | `multiprocessing` + `asyncio` per process |

---

## 3.4 Metaprogramming

### Metaclasses
A metaclass is the class of a class. It controls how classes are created.

```python
class Meta(type):
    def __new__(mcs, name, bases, namespace):
        # Add validation or transformation when class is defined
        for key, val in namespace.items():
            if callable(val) and not key.startswith("_"):
                namespace[key] = staticmethod(val)
        return super().__new__(mcs, name, bases, namespace)

class MyClass(metaclass=Meta):
    def method(self):
        pass
```

### Descriptors
Objects that define how attribute access works.

```python
class Validator:
    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return obj.__dict__.get(self.name)

    def __set__(self, obj, value):
        if not isinstance(value, int):
            raise TypeError(f"{self.name} must be an int")
        obj.__dict__[self.name] = value

class Person:
    age = Validator()    # descriptor protocol
```

### type() as a Class Factory
```python
# Dynamically create a class
Dog = type("Dog", (object,), {
    "species": "Canis familiaris",
    "speak": lambda self: "Woof!"
})

dog = Dog()
dog.speak()   # "Woof!"
```

### Class Decorators
```python
def add_repr(cls):
    def __repr__(self):
        attrs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{cls.__name__}({attrs})"
    cls.__repr__ = __repr__
    return cls

@add_repr
class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y

Point(1, 2)   # Point(x=1, y=2)
```

---

## 3.5 Memory & Performance

### __slots__
Prevents creation of `__dict__` per instance — reduces memory significantly for many objects.

```python
class PointNoSlots:
    def __init__(self, x, y):
        self.x, self.y = x, y

class PointWithSlots:
    __slots__ = ("x", "y")
    def __init__(self, x, y):
        self.x, self.y = x, y

# PointWithSlots uses ~40% less memory per instance
```

### Profiling
```python
# timeit — measure small code snippets
import timeit
timeit.timeit("sum(range(1000))", number=10_000)

# cProfile — find which functions are slowest
import cProfile
cProfile.run("my_slow_function()")

# line_profiler — line-by-line profiling
# pip install line_profiler
@profile
def my_function():
    # run with: kernprof -l script.py
    pass

# Memory profiling
import sys
sys.getsizeof([1, 2, 3])   # bytes used by object

# memory_profiler — pip install memory_profiler
@profile
def memory_hungry():
    data = [i for i in range(1_000_000)]
```

### Bytecode
```python
import dis

def add(a, b):
    return a + b

dis.dis(add)
# Shows Python bytecode instructions
# LOAD_FAST, BINARY_OP, RETURN_VALUE, etc.
```

---

# PHASE 4: ECOSYSTEM & TOOLING

---

## 4.1 Testing

### unittest
Python's built-in testing framework.

```python
import unittest

class TestMath(unittest.TestCase):

    def setUp(self):
        """Runs before each test."""
        self.data = [1, 2, 3]

    def test_addition(self):
        self.assertEqual(1 + 1, 2)
        self.assertNotEqual(1 + 1, 3)

    def test_types(self):
        self.assertIsInstance("hello", str)
        self.assertIsNone(None)
        self.assertTrue(5 > 3)

    def test_exceptions(self):
        with self.assertRaises(ZeroDivisionError):
            1 / 0

    def tearDown(self):
        """Runs after each test."""
        pass

if __name__ == "__main__":
    unittest.main()
```

### pytest
The de facto standard. More concise and powerful than unittest.

```python
# test_math.py
def add(a, b):
    return a + b

def test_add():
    assert add(1, 2) == 3

def test_add_negative():
    assert add(-1, -1) == -2

# Fixtures
import pytest

@pytest.fixture
def database():
    db = create_db()
    yield db          # setup above, teardown below
    db.close()

def test_query(database):
    result = database.query("SELECT 1")
    assert result == 1

# Parametrize — run one test with multiple inputs
@pytest.mark.parametrize("a, b, expected", [
    (1, 2, 3),
    (-1, 1, 0),
    (0, 0, 0),
])
def test_add_cases(a, b, expected):
    assert add(a, b) == expected
```

### Mocking
```python
from unittest.mock import Mock, patch, MagicMock

# Mock an object
mock_db = Mock()
mock_db.query.return_value = [1, 2, 3]
mock_db.query("SELECT 1")   # returns [1, 2, 3]

# patch — temporarily replace an object in a module
with patch("mymodule.requests.get") as mock_get:
    mock_get.return_value.json.return_value = {"key": "value"}
    result = my_function_that_calls_requests()

# As decorator
@patch("mymodule.open", create=True)
def test_read_file(mock_open):
    mock_open.return_value.__enter__.return_value.read.return_value = "data"
    result = read_file("path.txt")
    assert result == "data"
```

---

## 4.2 Type System

### typing Module
```python
from typing import (
    List, Dict, Tuple, Set,
    Optional, Union,
    Callable, TypeVar, Generic,
    Any, Final, Literal
)

# Basic annotations
def greet(name: str) -> str:
    return f"Hello, {name}"

def process(items: List[int]) -> Dict[str, int]:
    return {"sum": sum(items)}

# Optional — value or None
def find_user(id: int) -> Optional[str]:
    return users.get(id)

# Union — one of several types (Python 3.10+: use X | Y)
def parse(value: Union[str, int]) -> str:
    return str(value)

# TypeVar — generic type variable
T = TypeVar("T")

def first(items: List[T]) -> T:
    return items[0]

# Callable
from typing import Callable
def apply(func: Callable[[int], int], value: int) -> int:
    return func(value)
```

### Python 3.10+ Syntax
```python
# Use | instead of Union
def parse(value: str | int) -> str: ...

# Use list/dict/etc directly (Python 3.9+)
def process(items: list[int]) -> dict[str, int]: ...
```

### mypy
Static type checker — catches type errors before runtime.

```bash
pip install mypy
mypy my_script.py
```

```python
def add(a: int, b: int) -> int:
    return a + b

add("hello", "world")   # mypy error: Argument 1 has type "str"; expected "int"
```

### Dataclasses
Automatically generate `__init__`, `__repr__`, `__eq__`, etc.

```python
from dataclasses import dataclass, field

@dataclass
class Person:
    name: str
    age: int
    hobbies: list[str] = field(default_factory=list)
    _id: int = field(default=0, repr=False)

    def is_adult(self) -> bool:
        return self.age >= 18

@dataclass(frozen=True)   # immutable — can be used as dict key
class Point:
    x: float
    y: float

p = Person("Alice", 30)
p.name    # "Alice"
p         # Person(name='Alice', age=30, hobbies=[])
```

---

## 4.3 Packaging & Distribution

### Project Structure
```
my_package/
├── pyproject.toml         # project metadata and build config
├── README.md
├── src/
│   └── my_package/
│       ├── __init__.py
│       └── core.py
└── tests/
    └── test_core.py
```

### pyproject.toml
```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "my-package"
version = "0.1.0"
description = "A short description"
requires-python = ">=3.10"
dependencies = [
    "requests>=2.28",
    "pydantic>=2.0",
]

[project.optional-dependencies]
dev = ["pytest", "mypy", "ruff"]
```

### Publishing to PyPI
```bash
pip install build twine
python -m build                           # creates dist/
twine upload dist/*                       # upload to PyPI
twine upload --repository testpypi dist/* # upload to test PyPI
```

### Dependency Management with uv
```bash
pip install uv
uv init my_project     # create new project
uv add requests        # add dependency
uv run python app.py   # run in project environment
uv sync                # install all dependencies
```

---

## 4.4 Code Quality

### ruff — Fast Linter and Formatter
```bash
pip install ruff
ruff check .           # lint
ruff check --fix .     # auto-fix safe issues
ruff format .          # format code
```

```toml
# In pyproject.toml
[tool.ruff]
line-length = 88
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W"]
```

### Pre-commit Hooks
Automatically run checks before every commit.

```bash
pip install pre-commit
```

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.3.0
    hooks:
      - id: ruff
      - id: ruff-format
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.8.0
    hooks:
      - id: mypy
```

```bash
pre-commit install          # install hooks into git
pre-commit run --all-files  # run manually
```

---

# PHASE 5: SPECIALIZATION TRACKS

---

## 5.1 Data Science Track

**NumPy** — numerical computing with N-dimensional arrays
```python
import numpy as np

a = np.array([1, 2, 3, 4])
a * 2              # [2, 4, 6, 8] — vectorized operation
a.mean()           # 2.5
a.std()            # std deviation

matrix = np.zeros((3, 3))
np.random.rand(4, 4)
np.dot(A, B)       # matrix multiplication
```

**Pandas** — data manipulation and analysis
```python
import pandas as pd

df = pd.read_csv("data.csv")
df.head()
df.describe()
df["age"].mean()
df[df["age"] > 30]
df.groupby("city")["salary"].mean()
df.fillna(0)
df.dropna()
```

---

## 5.2 Web Backend Track

**FastAPI** — modern, fast, async web framework
```python
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

class User(BaseModel):
    name: str
    age: int

@app.get("/users/{user_id}")
async def get_user(user_id: int):
    return {"id": user_id}

@app.post("/users")
async def create_user(user: User):
    return user

# Run: uvicorn main:app --reload
```

---

## 5.3 CLI Tools Track

**typer** — build CLI apps using type hints
```python
import typer

app = typer.Typer()

@app.command()
def greet(name: str, count: int = 1):
    for _ in range(count):
        typer.echo(f"Hello, {name}!")

if __name__ == "__main__":
    app()

# Usage: python app.py Alice --count 3
```

**rich** — beautiful terminal output
```python
from rich import print
from rich.table import Table
from rich.progress import track

print("[bold red]Alert![/bold red] Something happened")

table = Table(title="Users")
table.add_column("Name")
table.add_column("Age")
table.add_row("Alice", "30")

for item in track(items, description="Processing..."):
    process(item)
```

---

# APPENDIX: Key Milestones Checklist

## You Are Intermediate When You Can:
- [ ] Explain and use list/dict/set comprehensions fluently
- [ ] Write and use decorators without looking up the syntax
- [ ] Implement a class with `__repr__`, `__eq__`, and custom operators
- [ ] Handle exceptions correctly with `try/except/else/finally`
- [ ] Read and write files, JSON, and CSV safely using context managers

## You Are Advanced When You Can:
- [ ] Explain the GIL and choose correctly between threading/multiprocessing/asyncio
- [ ] Write a working decorator that takes arguments
- [ ] Implement a custom iterator and a generator
- [ ] Explain the MRO and debug multiple inheritance issues
- [ ] Profile a slow script and identify the bottleneck
- [ ] Write typed code and run mypy without errors

## You Are Expert When You Can:
- [ ] Write a metaclass that enforces an interface
- [ ] Implement a descriptor that validates attribute access
- [ ] Build, package, and publish a Python library to PyPI
- [ ] Optimize memory usage using `__slots__`, generators, and appropriate data structures
- [ ] Design and implement a concurrent system choosing the right concurrency model
- [ ] Contribute to an open-source Python project

---

*Document covers Python 3.10+. Last updated: March 2026.*
