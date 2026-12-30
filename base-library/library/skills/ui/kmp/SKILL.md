---
name: kmp
description: "Kotlin Multiplatform (Compose Multiplatform Android, iOS, Desktop): Gradle layout, unidirectional UI state, Modifier.testTag semantics, Ktor HTTP + 401 session clearing, dev-only debug bridge, and build gates. Load when building or testing KMP code."
applyTo: '{{ template.app_path | default("composeApp") }}/**,**/*.kt,**/*.kts,**/libs.versions.toml,**/settings.gradle.kts,**/build.gradle.kts'
tags: [ui, kmp, mobile]
---

# Kotlin Multiplatform (Compose Multiplatform)

Build Android, iOS, and optional Desktop targets from one `commonMain` codebase using Compose
Multiplatform, Ktor, and `kotlinx.serialization`. Pair with the shared `ui` contracts when
installed for accessibility, tokens, and async ownership rules.

## 1. Gradle layout and source sets

Keep the multiplatform module under `{{ template.app_path | default("composeApp") }}/` with a
single version catalog at `gradle/libs.versions.toml`:

```text
gradle/libs.versions.toml                 single source of truth for all versions & plugins
settings.gradle.kts
{{ template.app_path | default("composeApp") }}/
  build.gradle.kts
  src/
    commonMain/kotlin/<pkg>/
      app/                                root App(), navigation graph, DI composition root
      data/                               Ktor client, OpenAPI DTOs, repositories, session store
      domain/                             immutable models, use cases, validation rules
      ui/                                 screens, ViewModels/state holders, TestTags, theme
    commonTest/kotlin/<pkg>/              unit tests for state holders, mappers, 401 handling
    androidMain/kotlin/<pkg>/             Android actuals (OkHttp engine, secure storage, activity)
    androidDebug/kotlin/<pkg>/            debug-only debug bridge wiring (excluded from release)
    androidUnitTest/kotlin/<pkg>/         Android-specific unit tests
    iosMain/kotlin/<pkg>/                 iOS actuals (Darwin engine, Keychain, SwiftUI host)
    iosTest/kotlin/<pkg>/                 iOS-specific tests
    desktopMain/kotlin/<pkg>/             optional JVM Desktop entry point and actuals
```

- **Version catalog only:** declare every Kotlin, Compose, Ktor, serialization, coroutine, and
  plugin version once in `gradle/libs.versions.toml`. Never scatter literal version strings across
  `build.gradle.kts` files.
- **Keep `expect`/`actual` thin:** push domain logic, state machines, API clients, and Compose UI
  into `commonMain`. Restrict `expect`/`actual` declarations to platform engines (`OkHttp` vs
  `Darwin`), secure token storage, native OAuth launchers, and platform-specific debug bindings.
- **Build hygiene:** keep `build/`, `.gradle/`, `.kotlin/`, `iosApp/Pods/`, and Xcode user data
  out of git.

## 2. Compose UI architecture and unidirectional state

Every screen follows strict unidirectional data flow (UDF):

- **State holder (`commonMain`):** expose one immutable `StateFlow<ScreenUiState>` covering
  explicit `Loading`, `Empty`, `Error(message, canRetry)`, and `Content(...)` states. Never leave
  empty or error states implicit.
- **Pure `@Composable` screens:** pass `(state: ScreenUiState, onAction: (ScreenAction) -> Unit)`
  into screen composables so they stay deterministic and testable without owning HTTP clients or
  repositories.
- **One-shot effects:** emit navigation, snackbars, and session-expired redirects via a buffered
  `Channel<UiEffect>` (consumed as `Flow` in `LaunchedEffect`), never as mutable booleans stuck
  inside `UiState`.
- **Async ownership:** launch work in the holder's `CoroutineScope`, cancel or ignore stale
  in-flight responses when inputs or sessions change, and prevent duplicate submits while a write
  is in flight.

## 3. Accessibility and `Modifier.testTag` semantics

Stable semantics make screens accessible and directly verifiable by mobile QA plans and service
books across Android, iOS, and Desktop:

- Enable `testTagsAsResourceId = true` on the root container so Android accessibility/UI drivers
  expose `testTag` values as resource IDs:

```kotlin
Box(modifier = Modifier.semantics { testTagsAsResourceId = true }) {
    AppNavHost(...)
}
```

- Centralize tags in a `commonMain` `TestTags` object using hierarchical `<screen>.<element>`
  names (for example `sign-in.email-input`, `sign-in.submit-btn`, `home.empty-state`,
  `profile.save-error`). Never duplicate raw tag strings across UI and tests.
- Apply `Modifier.testTag(TestTags.SIGN_IN_SUBMIT)` to every interactive control, form field, list
  row, loading indicator, empty state, and error banner.
- Provide `contentDescription` on every icon-only button or meaningful image, and explicit
  semantic `Role` (`Role.Button`, `Role.Tab`, `Role.Checkbox`) on custom clickable surfaces.

## 4. Ktor HTTP, `kotlinx.serialization`, OpenAPI, and 401 clearing

Use one shared Ktor `HttpClient` configured in `commonMain` with platform engines (`OkHttp` on
Android/Desktop, `Darwin` on iOS):

- **Serialization:** install `ContentNegotiation` with
  `Json { ignoreUnknownKeys = true; explicitNulls = false }`. Keep DTOs aligned with
  `{{ template.openapi_path | default("api/openapi.yaml") }}` and map wire DTOs to domain types at
  the repository boundary before data reaches UI state.
- **Timeouts and base URL:** configure `HttpTimeout` (`connectTimeoutMillis`,
  `requestTimeoutMillis`, `socketTimeoutMillis`) and inject `backendUrl` from build/runtime config
  (never hardcode `localhost` inside screens; allow `10.0.2.2` on Android emulator and `127.0.0.1`
  on iOS Simulator/Desktop).
- **Centralized 401 session-expiry clearing (mandatory):** handle `HttpStatusCode.Unauthorized`
  (`401`) in one client-level validator/interceptor guarded by a `Mutex` (single-flight) so
  concurrent failing requests trigger cleanup once:
  1. Attempt token refresh once if a refresh token exists; if refresh fails or does not apply,
     proceed to session expiry.
  2. Atomically clear stored credentials (secure platform storage) and reset all in-memory
     user/session `StateFlow` caches.
  3. Emit a single session-expired navigation event that clears the back stack and lands the user
     on `/login`.
- **Cold-start sign-in:** primary user journeys authenticate through the real Sign-In UI against
  the configured auth backend or local emulator over Ktor HTTP — never bypass sign-in with
  backstage state shortcuts.

## 5. Dev-only debug bridge (`GET /debug/state`)

For automated health checks and live QA diagnostics, debug builds may expose a loopback-only
`GET /debug/state` HTTP endpoint returning JSON:

```json
{
  "route": "/home",
  "auth": "signed_in",
  "env": {
    "backendUrl": "http://10.0.2.2:8080"
  }
}
```

- **Required fields:** `route` (active screen/route), `auth` (coarse auth/session state such as
  `signed_out`, `loading`, `signed_in`), and `env.backendUrl`.
- **Zero secrets or PII:** never return bearer tokens, refresh tokens, passwords, emails, or user
  PII from `/debug/state`.
- **Loopback only:** bind exclusively to `127.0.0.1` on a configurable dev port.
- **Strictly stripped from release builds:** wire the server ONLY from debug source sets
  (`androidDebug`, `#if DEBUG` / debug-only bootstrap on iOS) with a no-op stub in release source
  sets so release binaries contain neither the HTTP server nor debug route handlers.

## 6. Standard Gradle check and build gates

- **Non-interactive shells (`SIGTTOU` deadlock prevention):** set `org.gradle.console=plain` in
  `gradle.properties` (or always pass `--console=plain` with `< /dev/null`) whenever invoking
  `./gradlew` from non-interactive tools. Never wrap `./gradlew` in GNU `timeout` without
  `--console=plain < /dev/null` — moving Gradle to a background process group causes its native
  TTY probe to stop with `SIGTTOU` (`STAT=T`) and deadlock even past the timeout.

Run the narrowest failing gate while iterating, and the target platform gates before finishing:

```bash
# Common + unit tests and static checks
./gradlew --console=plain check < /dev/null

# Android debug APK
./gradlew --console=plain :{{ template.app_path | default("composeApp") }}:assembleDebug < /dev/null

# iOS Simulator framework (macOS host)
./gradlew --console=plain :{{ template.app_path | default("composeApp") }}:linkDebugFrameworkIosSimulatorArm64 < /dev/null

# Release build sanity check (verifies debug bridge compiles out cleanly)
./gradlew --console=plain :{{ template.app_path | default("composeApp") }}:assembleRelease < /dev/null
```

When an Xcode wrapper project exists under `iosApp/`, also verify simulator compilation with
`xcodebuild -project iosApp/iosApp.xcodeproj -scheme iosApp -sdk iphonesimulator build`. When a
Desktop JVM target is enabled, run
`./gradlew --console=plain :{{ template.app_path | default("composeApp") }}:desktopTest < /dev/null`.
