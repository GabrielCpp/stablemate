# Decorator

**Family**: Structure. **Owner**: the Component.

**Applies when** behaviour is added around a role's operations, it is optional, and several
additions stack, such as a cache, a log or a limit.

**Use the cheaper thing when** the behaviour is always wanted and there is one implementation.
Put it there.

## Roles

- **Component**: the role being decorated.
- **Decorator**: each part that wraps a component and fills the same role.
- **Assembler**: the one part that stacks decorators, usually the composition root.

## Rules

- **DC1.** A decorator fills the component role and takes the part it wraps as an argument typed
  as that role. Check: mechanical, over the decorator's bases and constructor.
- **DC2.** A decorator forwards every operation. It acts before or after the call and keeps the
  meaning of the result. Check: judged, per method.
- **DC3.** Only the assembler names a decorator. Check: mechanical, over the imports of every
  other module.
- **DC4.** The stack is built in one place, in the order the design states. Check: judged, per
  module.

## Example

A weather lookup can be cached, logged, or both.

```mermaid
classDiagram
    class Weather {
        <<interface>>
        +forecast(city) Forecast
    }
    class CachedWeather {
        +forecast(city) Forecast
    }
    class LoggedWeather {
        +forecast(city) Forecast
    }
    Weather <|.. StationWeather
    Weather <|.. CachedWeather
    Weather <|.. LoggedWeather
    CachedWeather o-- Weather : wraps
    LoggedWeather o-- Weather : wraps
    Main ..> StationWeather : creates
    Main ..> CachedWeather : creates
    Main ..> LoggedWeather : creates
```

Each decorator fills the role and wraps the same role, so they stack (DC1). Each one has the same
operation as the part it wraps (DC2). Only Main names a decorator (DC3), and it builds the stack:
the log around the cache, the cache around the station (DC4).

## Claim

```markdown
- **Structure**: decorator, per `design-patterns` "Decorator".
  - Component: Weather
  - Decorator: Cached Weather, Logged Weather
  - Assembler: Main
```
