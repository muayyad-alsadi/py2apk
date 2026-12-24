# Facts: Detect list field growth in `__init__` and through local aliases

## Measured

2026-12-24, discovered during the `list-iadd-inplace` multi-model critique:
- A class field annotated in `__init__` as `self.items: list[int] = [1]` fails
  to compile when grown via `append()` or `+=`.
- Aliasing a list field to a local and mutating the local (`b = t.items;
  b.append(2)`) fails to mark `items` as growable (`ArrayList`), leaving it as
  a fixed array or breaking aliasing.

## Constraints

- Annotated list fields in `__init__` that are mutated must be typed and
  allocated as `ArrayList`, matching unannotated grown list fields.
- Local aliases of a list field (`b = t.items; b.append(2)`) must propagate
  growth back to the field classification.
- Output matches CPython on `tests/idioms/init_field_list_growth.py`.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
