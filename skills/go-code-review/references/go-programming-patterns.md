# Go Programming Patterns Study Note

> Source: local study notes for nine Go programming-pattern lessons  
> Position: background for code review; not a product requirement  
> The notes intentionally avoid copying course text or depending on online articles.

## 1. Lesson Overview

| Lesson | Title | Core idea |
| --- | --- | --- |
| 01 | Slice, interfaces, time, and performance | Treat language details as boundary discipline |
| 02 | Error handling | Errors are values; preserve context and root cause |
| 03 | Functional Options | Express genuinely variable optional construction |
| 04 | Delegation and inversion of control | Separate stable control logic from business logic |
| 05 | Map-Reduce | Separate traversal control from business transformation |
| 06 | Go generation | Trade generated boilerplate for compile-time type safety only when repetition is real |
| 07 | Decorators | Compose wrappers without losing typed contracts |
| 08 | Pipeline | Build single-responsibility stages with explicit failure and cancellation semantics |
| 09 | Kubernetes Visitor | Decouple stable data structures from evolving operations |

## 2. Lesson Summaries

### 2.1 Slice, interfaces, time, and performance

- A slice is a structure containing an array pointer, length, and capacity. Sub-slices can share mutable backing data, and `append` may or may not allocate a new array depending on capacity.
- Full slice expressions can limit capacity when later appends must not overwrite adjacent shared data.
- Deep comparison requires explicit semantics; casual reflection-based comparison can hide differences that matter.
- Interfaces should express the minimum protocol required by the caller, not the full surface of an implementation.
- Compile-time interface assertions make missing methods visible before runtime.
- Use `time.Time`, `time.Duration`, RFC 3339 for external interchange, and UTC for internal cross-timezone storage.
- Performance work needs a measured hot path. Preallocating capacity, reducing conversions, and reusing compiled regular expressions are useful only where they address real cost.

### 2.2 Error handling

- Go separates business results from error values, making control flow explicit.
- `defer` centralizes cleanup, but cleanup errors still need appropriate handling.
- Repeated checks over one object can be grouped into a small helper; unrelated operations should remain separate.
- Wrapped errors should add context while preserving the original error.
- User-facing errors should use stable codes and safe messages rather than leaking internals.

### 2.3 Functional Options

- Configuration objects reduce constructor explosion but can introduce nil-versus-empty ambiguity.
- Builders provide readable chaining but require an extra wrapper type.
- Functional Options use high-order functions to apply optional configuration after required fields and defaults are established.

Use Functional Options only when required inputs are stable and optional combinations are real. Fixed dependency graphs do not need this indirection.

### 2.4 Delegation and inversion of control

- Struct embedding can promote fields and methods and support delegation, but it is not a substitute for a clear protocol.
- Control logic should not depend on specific business types.
- Business implementations should depend on a stable control protocol, making control code reusable and dependency direction explicit.

### 2.5 Map-Reduce

- Map, Reduce, and Filter separate traversal or aggregation control from the business transformation passed as a function.
- Reflection-based generic collection helpers move type checks to runtime and can hurt performance.
- Modern Go generics can provide compile-time safety, but direct loops are often clearer for a small number of concrete cases.

### 2.6 Go generation

- Code generation can remove repetitive typed boilerplate and move type checking to compile time.
- Generated code must be reproducible, reviewable, and guarded by a deterministic check.
- Generation is not justified by speculative reuse.

### 2.7 Decorators

- A decorator wraps one function and returns an enhanced function with the same contract.
- HTTP middleware is the most common Go application: authentication, logging, metrics, and other cross-cutting behavior can compose around handlers.
- Reflection-based generic decorators usually reduce readability and type safety.

### 2.8 Pipeline

- A pipeline divides work into stages with one responsibility each and explicit data contracts.
- Channel pipelines must define ownership, closing, cancellation, backpressure, and fan-in/fan-out behavior.
- Without a real concurrent streaming requirement, ordinary function composition is usually simpler.

### 2.9 Kubernetes Visitor

- Visitor separates a stable data structure from operations that visit it.
- Decorated visitors can compose multiple operations while preserving traversal and error semantics.
- Visitor is useful when operations evolve more often than the structure. A plain interface is better when both are simple.

## 3. Shared Engineering Principles

1. Separate control logic from business logic.
2. Depend on small protocols rather than platform or framework internals.
3. Prefer explicit dependencies over global mutable state.
4. Treat errors as part of the control-flow contract.
5. Use a pattern only when the problem matches its conditions.
