# Go Pattern Review Reference

This reference distills the nine lessons recorded in the local [Go programming-pattern study note](go-programming-patterns.md). It is a review-oriented summary, not a product requirement. Do not fetch the online course during review.

## Local Lesson Map

| Lesson | Local section | Primary review lens |
| --- | --- | --- |
| 01 | 2.1 Slice, interfaces, time, and performance | Slice aliasing, interface design, time handling, measured performance |
| 02 | 2.2 Error handling | Error values, context, root cause, cleanup |
| 03 | 2.3 Functional Options | Optional construction and default-value semantics |
| 04 | 2.4 Delegation and inversion of control | Control/business separation and dependency direction |
| 05 | 2.5 Map-Reduce | Collection control logic versus business logic; avoid reflective over-generalization |
| 06 | 2.6 Go generation | Compile-time type safety versus generated-code maintenance cost |
| 07 | 2.7 Decorators | Composable wrappers and HTTP middleware |
| 08 | 2.8 Pipeline | Single-responsibility stages, channels, fan-in/fan-out |
| 09 | 2.9 Kubernetes Visitor | Stable data structures with multiple extensible operations |

## Lesson Review Questions

### 01. Slice, interfaces, time, and performance

- Does a sub-slice retain an alias to mutable backing data? If it may be appended later, is a full slice expression required to limit capacity?
- Does code append to a slice whose ownership is unclear, or mutate shared data through two slice views?
- Is equality implemented with the intended semantics? Flag casual `reflect.DeepEqual` use for large or semantically complex types.
- Do interfaces describe the caller's minimum protocol, or do they leak implementation details?
- Is an intended compile-time interface guarantee missing a `var _ Interface = (*Implementation)(nil)` check?
- Are timestamps represented with `time.Time` and durations with `time.Duration`? Is external time formatted as RFC 3339?
- Is a performance claim supported by benchmark, profile, metric, or obvious complexity? Do not demand micro-optimizations without evidence.

### 02. Error handling

- Is every error handled, explicitly ignored, or returned with context? Flag swallowed errors and empty handling.
- Does wrapping preserve the original error for type checks or recovery?
- Are user-facing errors mapped to stable business codes and safe messages, without leaking SQL, file paths, tokens, or provider details?
- Does deferred cleanup handle and report its own error where it matters?
- Would grouping repetitive checks into a small reader or helper improve correctness, or hide unrelated failures? Only recommend the grouping when the operations share one object and one error semantics.

### 03. Functional Options

Use this only when a constructor has stable required inputs and genuinely varying optional configuration. Ask:

- Are there multiple real option combinations, not just one future possibility?
- Are defaults centralized and unambiguous?
- Can options be validated after application?
- Would a configuration struct or direct constructor be simpler?

Flag Functional Options added to a fixed dependency graph for elegance alone.

### 04. Delegation and inversion of control

- Is control logic, such as traversal, authentication, MFA, or lifecycle management, embedded in business implementations?
- Does business code depend on a small protocol instead of a platform type, framework context key, or concrete implementation?
- Could the control logic be reused without changing business types?
- Is a wrapper adding a useful protocol, or only adding indirection?

### 05. Map-Reduce and collection abstractions

- Is traversal or aggregation repeated across multiple concrete types with the same semantics?
- Are control flow and business transformation separated?
- Would Go generics provide compile-time safety, or is the current loop clearer?
- Flag reflective `interface{}` collection helpers: they move type errors to runtime and often hurt performance.

### 06. Go generation

Consider generation only when:

1. The same type-specific logic is repeated across multiple types;
2. Hand-writing is demonstrably error-prone;
3. The template is simple and stable;
4. Generated files are committed and checked by a reproducible command.

Otherwise, direct code is usually easier to review.

### 07. Decorators and middleware

- Does the wrapper preserve the wrapped function's contract, cancellation, and error semantics?
- Is wrapper order explicit and testable?
- Are HTTP middleware concerns kept out of handlers?
- Does a generic reflection-based decorator improve anything over a typed wrapper? Usually it does not.

### 08. Pipeline

- Can each stage be described as one responsibility with a stable input/output protocol?
- Are stage failures, cancellation, and close semantics explicit?
- For channels: who owns closing, how are producers and consumers synchronized, and can a goroutine leak?
- Is a channel needed for concurrency, or would a typed function chain be simpler?

### 09. Visitor

Visitor fits a stable structure visited by multiple evolving operations. Ask:

- Is the data structure stable and the operation set genuinely extensible?
- Does the visitor separate traversal from operation?
- Are error propagation and operation order defined?
- Would a plain interface or strategy be simpler?

## Pattern Adoption Gate

Before recommending a new abstraction, require:

1. At least three concrete current use cases;
2. A clear ownership and failure model;
3. Focused tests;
4. No loss of compile-time type safety;
5. A simpler direct implementation is demonstrably worse.

If these are absent, recommend direct code and defer the abstraction.
