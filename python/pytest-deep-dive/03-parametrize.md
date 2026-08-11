# 03 — Parametrize

**The 60-second version:** `@pytest.mark.parametrize` runs one test function with many input combinations. Each combination becomes a separate test in output. Use `ids` for readable names; use `indirect` to parametrize fixtures. Stack multiple `@parametrize` decorators for cartesian products.

---

## The basics

```python
import pytest

@pytest.mark.parametrize("a,b,expected", [
    (1, 2, 3),
    (-1, 1, 0),
    (0, 0, 0),
    (100, 200, 300),
])
def test_add(a, b, expected):
    assert a + b == expected
```

This runs four times. Output:

```
test_add[1-2-3] PASSED
test_add[-1-1-0] PASSED
test_add[0-0-0] PASSED
test_add[100-200-300] PASSED
```

Each combination is a separate test — counted independently, can be run independently:

```bash
pytest test_x.py::test_add[1-2-3]
```

---

## Parameters as a string vs list of strings

Two forms:

```python
# Comma-separated string
@pytest.mark.parametrize("a,b,expected", [(1, 2, 3), ...])

# List of strings (rarely used)
@pytest.mark.parametrize(["a", "b", "expected"], [(1, 2, 3), ...])
```

Both work; the string form is more common.

---

## `ids` for readable test names

Default IDs are derived from the values:

```python
@pytest.mark.parametrize("email,is_valid", [
    ("alice@example.com", True),
    ("not-an-email", False),
])
def test_email_validation(email, is_valid):
    ...
```

Output:
```
test_email_validation[alice@example.com-True]
test_email_validation[not-an-email-False]
```

For complex values, IDs become opaque. Provide explicit ones:

```python
@pytest.mark.parametrize("email,is_valid", [
    pytest.param("alice@example.com", True, id="valid_simple"),
    pytest.param("alice+tag@example.co.uk", True, id="valid_complex"),
    pytest.param("not-an-email", False, id="invalid_no_at"),
    pytest.param("@example.com", False, id="invalid_no_local"),
])
def test_email_validation(email, is_valid):
    ...
```

Output:
```
test_email_validation[valid_simple]
test_email_validation[valid_complex]
test_email_validation[invalid_no_at]
test_email_validation[invalid_no_local]
```

Much more readable. Use this pattern when:
- Values are dicts or other complex objects.
- Default IDs are confusing.
- You want descriptive test names.

You can also pass a function for IDs:

```python
@pytest.mark.parametrize("config", [
    {"db": "postgres"},
    {"db": "mysql"},
], ids=lambda c: c["db"])
def test_connection(config):
    ...
```

---

## Stacking parametrize for cartesian products

```python
@pytest.mark.parametrize("input_value", [1, 2, 3])
@pytest.mark.parametrize("multiplier", [2, 5, 10])
def test_multiply(input_value, multiplier):
    assert input_value * multiplier > 0
```

This runs 3 × 3 = 9 times. Each test name shows both params:

```
test_multiply[2-1]
test_multiply[2-2]
test_multiply[2-3]
test_multiply[5-1]
...
```

Useful for testing all combinations of orthogonal parameters. But beware of explosion — 5 params × 5 each = 3125 tests.

---

## Mixing parametrize with fixtures

The fixture can use the parameter:

```python
@pytest.fixture
def db_connection():
    return connect()

@pytest.mark.parametrize("query", ["SELECT 1", "SELECT 2", "SELECT 3"])
def test_query(db_connection, query):
    result = db_connection.execute(query)
    assert result is not None
```

`db_connection` is the same fixture for all 3 params. The parametrize affects only `query`.

---

## Indirect parametrization (parametrize the fixture)

Sometimes you want the parameter to drive the fixture's output:

```python
@pytest.fixture
def db_url(request):
    return DB_URLS[request.param]

@pytest.mark.parametrize("db_url", ["postgres", "mysql"], indirect=True)
def test_query(db_url):
    # db_url is now DB_URLS["postgres"] or DB_URLS["mysql"]
    engine = create_engine(db_url)
    ...
```

`indirect=True` says: "the parameter values aren't passed directly to the test; they're passed to the fixture, which uses them via `request.param`."

Useful when the parameter requires fixture-style processing (cleanup, derived values).

You can do partial indirection:

```python
@pytest.mark.parametrize("db_url,query", [
    ("postgres", "SELECT 1"),
    ("mysql", "SELECT 2"),
], indirect=["db_url"])    # only db_url is indirect; query is direct
def test_query(db_url, query):
    ...
```

---

## Advanced parametrization

### Using `pytest.param` for skip/xfail

```python
@pytest.mark.parametrize("value,expected", [
    (1, 1),
    (2, 4),
    pytest.param(3, 9, marks=pytest.mark.skip(reason="known broken")),
    pytest.param(0, 0, marks=pytest.mark.xfail(reason="edge case")),
])
def test_square(value, expected):
    assert value ** 2 == expected
```

`pytest.param(values..., marks=..., id=...)` lets you mark individual rows.

### Lazy parametrize values

```python
@pytest.mark.parametrize("n", [pytest.param(2 ** i, id=f"2^{i}") for i in range(10)])
def test_powers(n):
    ...
```

Comprehensions work for generating many cases.

### Computed IDs

```python
def make_id(case):
    return f"{case['kind']}_{case['expected']}"

CASES = [
    {"kind": "happy", "input": [1], "expected": 1},
    {"kind": "edge", "input": [], "expected": 0},
]

@pytest.mark.parametrize("case", CASES, ids=make_id)
def test_handles(case):
    assert process(case["input"]) == case["expected"]
```

---

## Parametrize a fixture itself

Apply `params=` to the fixture; it runs once per param value:

```python
@pytest.fixture(params=["postgres", "mysql", "sqlite"])
def db_engine(request):
    url = DB_URLS[request.param]
    engine = create_engine(url)
    yield engine
    engine.dispose()

def test_query(db_engine):
    # Runs three times — once per param
    ...
```

When tests use `db_engine`, they automatically run once per fixture param. Useful for cross-database compatibility tests.

`ids=` works on fixtures too:

```python
@pytest.fixture(params=["postgres", "mysql"], ids=["pg", "my"])
def db_engine(request):
    ...
```

---

## Parametrize at the class level

```python
@pytest.mark.parametrize("size", [10, 100, 1000])
class TestPerformance:
    def test_speed(self, size):
        ...
    
    def test_memory(self, size):
        ...
```

Every method gets parametrized. 2 methods × 3 sizes = 6 tests.

Useful when many tests share the same parameter set.

---

## A worked example: testing a HTTP API

```python
import pytest
from fastapi.testclient import TestClient

@pytest.mark.parametrize("payload,expected_status", [
    pytest.param({"name": "Alice", "email": "a@b.com"}, 201, id="valid"),
    pytest.param({"name": "Alice"}, 422, id="missing_email"),
    pytest.param({"email": "a@b.com"}, 422, id="missing_name"),
    pytest.param({}, 422, id="empty"),
    pytest.param({"name": "Alice", "email": "not-an-email"}, 422, id="invalid_email"),
    pytest.param({"name": "", "email": "a@b.com"}, 422, id="empty_name"),
])
def test_create_user(client: TestClient, payload, expected_status):
    response = client.post("/users", json=payload)
    assert response.status_code == expected_status
```

One test definition; six cases, each named. The output reads:

```
test_create_user[valid]
test_create_user[missing_email]
test_create_user[missing_name]
test_create_user[empty]
test_create_user[invalid_email]
test_create_user[empty_name]
```

Failed tests give specific names — easy to debug.

---

## Parametrize with `hypothesis` (property testing)

For checking properties across many random inputs:

```python
import pytest
from hypothesis import given, strategies as st

@given(st.integers(), st.integers())
def test_addition_commutative(a: int, b: int):
    assert a + b == b + a
```

`hypothesis` generates many random inputs (default 100). If a property fails, it shrinks the failing input to the minimum reproducer.

When to use:
- Mathematical/algorithmic properties (commutativity, associativity).
- Round-trip tests (`encode(decode(x)) == x`).
- Invariants (output always in valid range).

When NOT to:
- Specific edge cases (just write them).
- Slow operations (random inputs can be expensive).

For ranking: `hypothesis` works great for testing scheduler / interval libraries (see [`../phone-assistant-interview/05-scheduling-domain-primitives.md`](../phone-assistant-interview/05-scheduling-domain-primitives.md) for examples).

---

## Common pitfalls

### Mutable parameter values

```python
@pytest.mark.parametrize("data", [
    {"value": 1},
    {"value": 2},
])
def test_modify(data):
    data["modified"] = True   # later tests see modified data!
```

Don't mutate parametrize values. They're shared across tests.

Either deep-copy in the test or use a factory fixture:

```python
@pytest.fixture
def data_factory():
    def make(value):
        return {"value": value}
    return make

@pytest.mark.parametrize("value", [1, 2])
def test_modify(data_factory, value):
    data = data_factory(value)
    data["modified"] = True   # safe — fresh dict per test
```

### Too many cases

```python
@pytest.mark.parametrize("a", range(100))
@pytest.mark.parametrize("b", range(100))
def test_combinations(a, b):
    ...   # 10,000 tests!
```

Cartesian explosion. Either pick representative cases, or use `hypothesis`:

```python
@given(st.integers(min_value=0, max_value=99), st.integers(min_value=0, max_value=99))
def test_combinations(a, b):
    ...
```

Hypothesis runs a configurable number of cases (default 100) instead of all combinations.

### Confusing parametrize IDs

```python
@pytest.mark.parametrize("config", [
    {"db_url": "postgres://...", "timeout": 5, "pool_size": 20},
    {"db_url": "postgres://...", "timeout": 30, "pool_size": 10},
])
def test_config(config):
    ...
```

The default ID is the dict's repr — long and ugly. Use explicit IDs:

```python
@pytest.mark.parametrize("config", [...], ids=["fast", "slow"])
```

### Parametrize with non-deterministic values

```python
@pytest.mark.parametrize("ts", [datetime.now()])    # different each run!
def test_x(ts):
    ...
```

Computed values are evaluated at decoration time (at import). Some test runs may use one value; some another. Use fixed values:

```python
@pytest.mark.parametrize("ts", [datetime(2026, 1, 1)])
def test_x(ts):
    ...
```

### Assuming parametrize order

```python
@pytest.mark.parametrize("x", [1, 2, 3])
def test_x(x):
    print(x)   # prints 1, 2, 3 — but plugins like pytest-randomly can reorder
```

Don't depend on parametrize order. Tests should be independent.

---

## When NOT to parametrize

Some cases are clearer without parametrize:

### When the bodies differ significantly

```python
# parametrized — confusing because the two cases test different things
@pytest.mark.parametrize("kind,expected", [
    ("regular", "Hello"),
    ("admin", "Hello, admin!"),
])
def test_greeting(kind, expected):
    if kind == "admin":
        user = User(role="admin")
    else:
        user = User(role="regular")
    assert greet(user) == expected
```

vs:

```python
# Two distinct tests
def test_greeting_for_regular():
    assert greet(User(role="regular")) == "Hello"

def test_greeting_for_admin():
    assert greet(User(role="admin")) == "Hello, admin!"
```

If the cases require different setup or have different shapes, separate tests are clearer.

### When you want different debug behavior

```python
# parametrized — failure shows which case failed
@pytest.mark.parametrize("x", [1, 2, 3])
def test_x(x):
    assert x > 0

# distinct — easier to set breakpoints in specific cases
def test_x_one():
    assert 1 > 0

def test_x_two():
    assert 2 > 0
```

If you need fine-grained control or specific debugging, distinct tests work better.

---

## Interview-ready checklist

- [ ] You can write `@pytest.mark.parametrize("a,b,c", [...])`.
- [ ] You use `pytest.param(values..., id="name", marks=...)` for named cases.
- [ ] You stack parametrize decorators for cartesian products.
- [ ] You use `indirect=True` to parametrize fixtures.
- [ ] You know `params=` on a `@pytest.fixture` parametrizes the fixture itself.
- [ ] You don't mutate parametrize values.
- [ ] You use Hypothesis for property-based testing.
- [ ] You know when distinct tests are clearer than parametrize.

---

**Next up:** [`04-markers-and-selection.md`](04-markers-and-selection.md) — markers and test selection.
