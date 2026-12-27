# One Tap Manager Android App — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a native Android app that runs the existing Python analytics modules on-device via Chaquopy, with a Jetpack Compose UI, starting with the Home screen and Today strip.

**Architecture:** Kotlin/Jetpack Compose UI layer talks to existing Python `backend/core/*.py` modules through a `PythonBridge.kt` singleton that calls Chaquopy's `Python.getInstance().getModule()`. Data lives in Android's app-private `filesDir` as JSON + pickles (same format as the web app). WorkManager handles daily background sync for cloud-connected stores.

**Tech Stack:** Kotlin, Jetpack Compose, Chaquopy 15+, Python 3.12, pandas, numpy, Material 3, WorkManager, Android Keystore, OkHttp

**Spec:** `docs/designs/android-conversion.md`

## Global Constraints

- Min SDK: API 26 (Android 8.0)
- Target SDK: API 34 (Android 14)
- Chaquopy Python version: 3.12 (match web app)
- All Python computation runs on `Dispatchers.IO`, never main thread
- No network calls for core features (offline-first after initial data load)
- `user_store` storage root: `context.filesDir` (not `getExternalFilesDir`)
- Package name: `com.onetapmanager.app`
- No Supabase dependency on Android — `db.SUPABASE_ENABLED` forced `False`

## Review Focus

1. **Chaquopy module resolution**: Python `import backend.core.today` must resolve inside the APK's bundled `python/` directory. If the `__init__.py` files are missing, imports fail silently and `getModule()` returns `null`. Pin test: import the module and call `build()` with an empty email.
2. **Main-thread Python calls**: Any `PythonBridge` call on the main thread blocks the UI for seconds (pandas init alone is ~2s). Every bridge call must be wrapped in `withContext(Dispatchers.IO)`. Pin test: call bridge from main, assert ANR detector would fire.
3. **Pickle compatibility**: DataFrames pickled by pandas 2.x on CPython 3.12 (desktop) must unpickle on Chaquopy's pandas. If Chaquopy ships an older pandas, the pickle protocol or internal format may differ. Pin test: pickle a sample DataFrame on the host, include it as an asset, unpickle it in an instrumented test.
4. **Empty-state crash path**: `today.build(email)` with no data loaded calls `storefront.get_orders()`, `supply.compute_inventory()`, etc., each of which calls `user_store.load_df()` which returns `None`. Every source function handles `None`, but a future source might not. Pin test: call `build("fresh@test.com")` with zero data, assert it returns `[]` without raising.
5. **filesDir thread safety**: Multiple coroutines writing JSON state concurrently via `user_store.save_state()` could corrupt `state.json`. The web app handles this with `_lock` (threading.Lock). On Android, coroutines on `Dispatchers.IO` run on a thread pool, so the same lock protects them — but only within the Python process. WorkManager runs in a separate process by default; if it calls PythonBridge, the lock is separate. Pin test: configure WorkManager as single-process (`setDefaultProcessName`).

---

### Task 1: Android Project Scaffold

Create the Gradle project with Chaquopy plugin, Compose dependencies, and the Python module tree.

**Files:**
- Create: `OneTapManager/settings.gradle.kts`
- Create: `OneTapManager/build.gradle.kts`
- Create: `OneTapManager/gradle.properties`
- Create: `OneTapManager/app/build.gradle.kts`
- Create: `OneTapManager/app/src/main/AndroidManifest.xml`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/OneTapApp.kt`
- Create: `OneTapManager/app/src/main/python/backend/__init__.py`
- Create: `OneTapManager/app/src/main/python/backend/core/__init__.py`
- Create: `OneTapManager/app/src/main/python/android_bootstrap.py`

**Interfaces:**
- Consumes: nothing (first task)
- Produces: A buildable Android project with Chaquopy configured. `android_bootstrap.py` exposes `init(files_dir: str)` that patches `os.environ["CAFEX_DATA_DIR"]` and forces `db.SUPABASE_ENABLED = False`.

- [ ] **Step 1: Create `OneTapManager/settings.gradle.kts`**

```kotlin
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
        maven { url = uri("https://chaquo.com/maven") }
    }
}
dependencyResolution {
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "OneTapManager"
include(":app")
```

- [ ] **Step 2: Create `OneTapManager/build.gradle.kts`**

Top-level build file with Compose compiler and Chaquopy plugin declarations. AGP 8.2+, Kotlin 2.0+, Chaquopy 15+.

- [ ] **Step 3: Create `OneTapManager/app/build.gradle.kts`**

App module build file. Key sections:
- `chaquopy {}` block: `version = "3.12"`, `pip { install("pandas", "numpy", "requests", "cryptography", "Pillow") }`, `pyc { src = false }` (keep .py for debugging)
- `defaultConfig`: `minSdk = 26`, `targetSdk = 34`, `applicationId = "com.onetapmanager.app"`
- Compose dependencies: `material3`, `navigation-compose`, `lifecycle-viewmodel-compose`
- WorkManager dependency

- [ ] **Step 4: Create `OneTapManager/gradle.properties`**

```properties
android.useAndroidX=true
kotlin.code.style=official
org.gradle.jvmargs=-Xmx4096m
```

- [ ] **Step 5: Create `AndroidManifest.xml`**

Declare `OneTapApp` as `android:name`, single activity (`MainActivity`), `INTERNET` and `ACCESS_NETWORK_STATE` permissions.

- [ ] **Step 6: Create `OneTapApp.kt`**

Application subclass. In `onCreate()`: initialize Chaquopy with `Python.start(new AndroidPlatform(this))`, then call `android_bootstrap.init(filesDir.absolutePath)`.

- [ ] **Step 7: Create `android_bootstrap.py`**

```python
def init(files_dir: str):
    import os
    os.environ["CAFEX_DATA_DIR"] = files_dir
    os.makedirs(os.path.join(files_dir, "user_data"), exist_ok=True)
    import backend.core.db as db
    db.SUPABASE_ENABLED = False
    db._URL = ""
    db._KEY = ""
```

- [ ] **Step 8: Create `__init__.py` files for `backend/` and `backend/core/`**

Empty files so Python treats them as packages.

- [ ] **Step 9: Copy `backend/core/*.py` modules into `OneTapManager/app/src/main/python/backend/core/`**

Copy all `.py` files from `D:\Claude\Art\backend\core\` to the Android project's Python source directory. These run unmodified.

- [ ] **Step 10: Verify the project structure compiles**

The project should sync in Android Studio without errors. Run `./gradlew assembleDebug` to verify Chaquopy downloads Python and pip packages.

- [ ] **Step 11: Commit**

```bash
git add OneTapManager/
git commit -m "feat: Android project scaffold with Chaquopy + Compose"
```

---

### Task 2: PythonBridge

The Kotlin singleton that initializes Chaquopy and exposes typed suspend functions for each Python module call.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/bridge/PythonBridge.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/bridge/BridgeModels.kt`

**Interfaces:**
- Consumes: `OneTapApp` has called `Python.start()` and `android_bootstrap.init()`
- Produces: `PythonBridge.todayBuild(email: String, limit: Int = 3): List<TodayItem>`, `PythonBridge.todayEmptyState(email: String): EmptyState`, `PythonBridge.dataStatus(email: String): DataStatus`, `PythonBridge.salesAnalytics(email: String): SalesResult?`

- [ ] **Step 1: Create `BridgeModels.kt`**

Data classes that mirror the Python dicts:

```kotlin
data class TodayItem(
    val id: String, val title: String, val detail: String,
    val module: String, val severity: String, val route: String,
    val value: Double?, val weight: Int
)

data class EmptyState(
    val title: String, val detail: String,
    val module: String, val cta: String
)

data class DataStatus(
    val salesReady: Boolean, val salesSource: String,
    val salesRows: Int, val reviewReady: Boolean
)
```

- [ ] **Step 2: Create `PythonBridge.kt`**

Singleton object. Each method:
1. Gets the Python module via `Python.getInstance().getModule("backend.core.<name>")`
2. Calls the function with `.callAttr("<fn>", ...)`
3. Parses the returned `PyObject` (a Python dict/list) into the Kotlin data class
4. Runs on `Dispatchers.IO` via `withContext`

Key methods: `todayBuild`, `todayEmptyState`, `dataStatus`. Use `PyObject.toJava(Map::class.java)` for dict conversion, `PyObject.asList()` for lists.

- [ ] **Step 3: Add a `parseTodayItem(map: Map<*, *>): TodayItem` helper**

Extracts keys from the Python dict with null-safe casts. `value` is `(map["value"] as? Number)?.toDouble()`.

- [ ] **Step 4: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/bridge/
git commit -m "feat: PythonBridge with today + data_status calls"
```

---

### Task 3: App Shell — MainActivity, Navigation, Theme

The Compose activity with bottom navigation (Home, Approvals, Account) and Material 3 theme with light/dark support.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/MainActivity.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/theme/Theme.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/theme/Color.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/nav/AppNav.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/nav/BottomBar.kt`

**Interfaces:**
- Consumes: `OneTapApp` initialized Python
- Produces: `MainActivity` sets Compose content to `AppNav()`. `AppNav` provides a `NavHostController` with routes: `"home"`, `"approvals"`, `"account"`, `"login"`. `BottomBar` renders three tabs with icons and badge (approvals count).

- [ ] **Step 1: Create `Color.kt`**

Define the color palette matching the web app's CSS variables. Primary blue `#2563EB`, surface/background, error red, etc. Both `LightColorScheme` and `DarkColorScheme`.

- [ ] **Step 2: Create `Theme.kt`**

`OneTapTheme` composable wrapping `MaterialTheme` with the color schemes and typography. Follow system dark mode via `isSystemInDarkTheme()`.

- [ ] **Step 3: Create `BottomBar.kt`**

Three `NavigationBarItem`s: Home (house icon), Approvals (checkmark icon, with numeric badge), Account (person icon). Current route highlighted.

- [ ] **Step 4: Create `AppNav.kt`**

`NavHost` with composable routes. Home shows `HomeScreen`, others show placeholder `Text("Coming soon")` for now. Bottom bar visible on all routes except `"login"`.

- [ ] **Step 5: Create `MainActivity.kt`**

`ComponentActivity` with `setContent { OneTapTheme { AppNav() } }`. Edge-to-edge with `enableEdgeToEdge()`.

- [ ] **Step 6: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/
git commit -m "feat: app shell with bottom nav and Material 3 theme"
```

---

### Task 4: Home Screen with Today Strip

The main screen sellers see: Today strip (ranked actionable items) + module tiles + empty state handling.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/home/HomeViewModel.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/home/HomeScreen.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/home/TodayStrip.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/home/ModuleTiles.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/data/PrefsStore.kt`

**Interfaces:**
- Consumes: `PythonBridge.todayBuild(email, limit)`, `PythonBridge.todayEmptyState(email)`, `PythonBridge.dataStatus(email)`
- Produces: `HomeScreen(email: String, onNavigateToModule: (String) -> Unit)` composable. `HomeViewModel` exposes `todayItems: StateFlow<List<TodayItem>>`, `emptyState: StateFlow<EmptyState?>`, `isLoading: StateFlow<Boolean>`, `refresh()`.

- [ ] **Step 1: Create `PrefsStore.kt`**

Wraps `EncryptedSharedPreferences` for auth token, email, theme, remember-device flag.

```kotlin
class PrefsStore(context: Context) {
    fun getEmail(): String?
    fun setEmail(email: String)
    fun getToken(): String?
    fun setToken(token: String)
    fun isRemembered(): Boolean
    fun setRemembered(value: Boolean)
    fun clear()
}
```

- [ ] **Step 2: Create `HomeViewModel.kt`**

```kotlin
class HomeViewModel(private val email: String) : ViewModel() {
    val todayItems: StateFlow<List<TodayItem>>
    val emptyState: StateFlow<EmptyState?>
    val isLoading: StateFlow<Boolean>

    fun refresh()   // re-runs PythonBridge.todayBuild on IO
    fun loadHome()  // initial load
}
```

`loadHome()` launches a coroutine on `viewModelScope` that calls `PythonBridge.todayBuild(email, 4)`. If the result is empty, calls `PythonBridge.todayEmptyState(email)`. Updates `StateFlow`s.

- [ ] **Step 3: Create `TodayStrip.kt`**

A `LazyColumn` section rendering `TodayItem` cards. Each card shows:
- Severity indicator (colored dot: red=urgent, orange=attention, blue=opportunity, gray=setup)
- Title (bold)
- Detail (body text)
- Tap navigates to `item.route`

Empty state: single card with `emptyState.title`, `emptyState.detail`, and a CTA button.

- [ ] **Step 4: Create `ModuleTiles.kt`**

A grid of module tiles below the Today strip: Sales, Supply, Products, Orders, Complaints, Marketing. Each tile is a `Card` with an icon and label. Tap calls `onNavigateToModule(moduleName)`.

- [ ] **Step 5: Create `HomeScreen.kt`**

Assembles the screen:
1. Top bar with app name + manual refresh `IconButton` (circular arrow)
2. `TodayStrip` section with "Today" header
3. `ModuleTiles` grid
4. Pull-to-refresh via `pullRefresh` modifier

Observes `HomeViewModel` state. Shows a loading spinner during `isLoading`.

- [ ] **Step 6: Wire `HomeScreen` into `AppNav`**

Replace the placeholder home route with `HomeScreen(email = prefsStore.getEmail() ?: "")`.

- [ ] **Step 7: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/ui/home/
git add OneTapManager/app/src/main/java/com/onetapmanager/app/data/
git commit -m "feat: home screen with Today strip and module tiles"
```

---

### Task 5: Login Screen + Auth Flow

One-time login against the existing backend, with "remember this device" toggle.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/login/LoginScreen.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/login/LoginViewModel.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/data/AuthRepository.kt`

**Interfaces:**
- Consumes: `PrefsStore.getToken()`, `PrefsStore.isRemembered()`
- Produces: `AuthRepository.login(email: String, password: String): Result<String>` (returns token), `AuthRepository.isLoggedIn(): Boolean`. `LoginScreen` navigates to `"home"` on success.

- [ ] **Step 1: Create `AuthRepository.kt`**

```kotlin
class AuthRepository(
    private val prefs: PrefsStore
) {
    suspend fun login(email: String, password: String): Result<String>
    fun isLoggedIn(): Boolean  // prefs.getToken() != null && prefs.isRemembered()
    fun logout()               // prefs.clear()
    fun getEmail(): String?    // prefs.getEmail()
}
```

`login()` makes an HTTPS POST to the existing backend's `/api/login` endpoint using OkHttp. Stores token + email in `PrefsStore` on success.

- [ ] **Step 2: Create `LoginViewModel.kt`**

Exposes `email`, `password` (mutable state), `rememberDevice` (boolean), `isLoading`, `error`. `onLogin()` calls `AuthRepository.login()` and navigates on success.

- [ ] **Step 3: Create `LoginScreen.kt`**

- Email `TextField`
- Password `TextField` (visual transformation)
- "Remember this device" `Switch`
- "Sign in" `Button`
- Error text below button
- Matches the web app's login card layout

- [ ] **Step 4: Wire auth flow into `AppNav`**

On app launch: if `AuthRepository.isLoggedIn()`, start at `"home"`. Otherwise start at `"login"`. After login success, navigate to `"home"` and clear back stack.

- [ ] **Step 5: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/ui/login/
git add OneTapManager/app/src/main/java/com/onetapmanager/app/data/AuthRepository.kt
git commit -m "feat: login screen with remember-device and auth flow"
```

---

### Task 6: CSV Import Flow

Let sellers import their sales CSV from the phone's storage, parsed by the existing `joiner.py` module.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/import/ImportViewModel.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/import/ImportSheet.kt`
- Modify: `OneTapManager/app/src/main/java/com/onetapmanager/app/bridge/PythonBridge.kt` — add `importCsv(email: String, csvPath: String): ImportResult`

**Interfaces:**
- Consumes: `PythonBridge`, Android SAF file picker
- Produces: `PythonBridge.importCsv(email: String, csvPath: String): ImportResult` which calls `smart.ingest_upload(email, path)`. `ImportSheet` is a bottom sheet triggered from `HomeScreen` or `ModuleTiles`.

- [ ] **Step 1: Add `importCsv` to `PythonBridge.kt`**

Calls the Python `smart.ingest_upload(email, path)` function. The CSV file is first copied from the SAF URI to a temp file in `cacheDir`, then its absolute path is passed to Python.

```kotlin
suspend fun importCsv(email: String, csvPath: String): ImportResult
```

- [ ] **Step 2: Create `ImportSheet.kt`**

A `ModalBottomSheet` with:
- "Import sales data" header
- "Choose CSV file" button that launches `ActivityResultContracts.OpenDocument` for `text/csv` and `text/*`
- Progress indicator during import
- Success/error message
- After success, calls `HomeViewModel.refresh()`

- [ ] **Step 3: Create `ImportViewModel.kt`**

Handles the SAF URI -> temp file copy -> `PythonBridge.importCsv()` pipeline. Exposes `importState: StateFlow<ImportState>` (idle, importing, success, error).

- [ ] **Step 4: Wire import trigger into `HomeScreen`**

Add a FAB or "Import data" card in the empty state that opens the `ImportSheet`.

- [ ] **Step 5: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/ui/import/
git commit -m "feat: CSV import via SAF file picker + joiner.py"
```

---

### Task 7: WorkManager Daily Sync + Manual Refresh

Background daily refresh for connected cloud stores, and manual refresh button behavior.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/worker/DailyRefreshWorker.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/worker/WorkScheduler.kt`
- Modify: `OneTapManager/app/src/main/java/com/onetapmanager/app/OneTapApp.kt` — schedule daily work on first launch

**Interfaces:**
- Consumes: `PythonBridge.todayBuild()`, `PythonBridge.syncConnectors(email: String)`
- Produces: `DailyRefreshWorker` runs at the user's configured hour (default 7 AM). `WorkScheduler.scheduleDailyRefresh(context, hour)` and `WorkScheduler.triggerImmediateRefresh(context)`.

- [ ] **Step 1: Create `DailyRefreshWorker.kt`**

Extends `CoroutineWorker`. `doWork()`:
1. Gets email from `PrefsStore`
2. Calls `PythonBridge.syncConnectors(email)` (if any connectors configured)
3. Calls `PythonBridge.todayBuild(email, 0)` to recompute
4. If urgent items found, posts a notification via `NotificationCompat`
5. Returns `Result.success()`

Constraints: `NetworkType.CONNECTED` for sync, `BatteryNotLow`.

- [ ] **Step 2: Create `WorkScheduler.kt`**

```kotlin
object WorkScheduler {
    fun scheduleDailyRefresh(context: Context, hour: Int = 7)
    fun triggerImmediateRefresh(context: Context)
    fun cancelDailyRefresh(context: Context)
}
```

Uses `PeriodicWorkRequestBuilder<DailyRefreshWorker>(1, TimeUnit.DAYS)` with initial delay calculated to hit the target hour.

`triggerImmediateRefresh` enqueues a `OneTimeWorkRequest`.

- [ ] **Step 3: Add `syncConnectors` to `PythonBridge.kt`**

Calls `backend.core.connectors.sync_all(email)` if the account has connected stores. For v1, this is a no-op if no stores are connected — the function exists so the Worker can call it.

- [ ] **Step 4: Schedule daily work in `OneTapApp.onCreate()`**

After Python init, call `WorkScheduler.scheduleDailyRefresh(this)`. Use `ExistingPeriodicWorkPolicy.KEEP` so it doesn't re-schedule on every app launch.

- [ ] **Step 5: Wire manual refresh in `HomeScreen`**

The refresh icon in the top bar calls `HomeViewModel.refresh()`, which:
1. Sets `isLoading = true`
2. Calls `WorkScheduler.triggerImmediateRefresh(context)` for connectors
3. Calls `PythonBridge.todayBuild()` for fresh Today items
4. Updates UI

- [ ] **Step 6: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/worker/
git commit -m "feat: WorkManager daily sync + manual refresh"
```

---

### Task 8: Sales Analytics Screen

The first full module screen, proving the pattern for all remaining module screens.

**Files:**
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/sales/SalesScreen.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/sales/SalesViewModel.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/sales/KpiCards.kt`
- Create: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/sales/RevenueChart.kt`
- Modify: `OneTapManager/app/src/main/java/com/onetapmanager/app/bridge/PythonBridge.kt` — add `salesAnalytics(email: String): SalesResult?`
- Modify: `OneTapManager/app/src/main/java/com/onetapmanager/app/bridge/BridgeModels.kt` — add `SalesResult`, `KpiData`, `MonthlyTrend`
- Modify: `OneTapManager/app/src/main/java/com/onetapmanager/app/ui/nav/AppNav.kt` — add `"sales"` route

**Interfaces:**
- Consumes: `PythonBridge.salesAnalytics(email)` which calls `analytics.sales_analytics(smart.load_sales(email))`
- Produces: `SalesScreen(email: String, onBack: () -> Unit)` composable showing KPI cards (revenue, orders, customers, AOV) + monthly revenue chart + date range.

- [ ] **Step 1: Add `SalesResult` and related models to `BridgeModels.kt`**

```kotlin
data class SalesResult(
    val kpis: KpiData, val monthly: List<MonthlyTrend>,
    val categories: List<CategoryBreakdown>
)
data class KpiData(
    val revenue: Double, val orders: Int, val customers: Int?,
    val avgOrderValue: Double?, val dateFrom: String, val dateTo: String
)
data class MonthlyTrend(val month: String, val revenue: Double)
```

- [ ] **Step 2: Add `salesAnalytics` to `PythonBridge.kt`**

Calls `smart.load_sales(email)` then `analytics.sales_analytics(txns)`. Returns `null` if no sales data.

- [ ] **Step 3: Create `SalesViewModel.kt`**

Loads `PythonBridge.salesAnalytics(email)` on init. Exposes `salesResult: StateFlow<SalesResult?>`, `isLoading`.

- [ ] **Step 4: Create `KpiCards.kt`**

A row of 4 cards: Revenue (₹ formatted), Orders, Customers, AOV. Date range below.

- [ ] **Step 5: Create `RevenueChart.kt`**

Monthly revenue bar chart using Vico (Compose-native charting). X-axis: months. Y-axis: revenue. Adapts to light/dark theme.

- [ ] **Step 6: Create `SalesScreen.kt`**

Assembles KPI cards + chart + category breakdown list. Top bar with back arrow and "Sales" title.

- [ ] **Step 7: Wire into `AppNav` and `ModuleTiles`**

Add `"sales"` route to `NavHost`. `ModuleTiles` "Sales" tile navigates to it.

- [ ] **Step 8: Commit**

```bash
git add OneTapManager/app/src/main/java/com/onetapmanager/app/ui/sales/
git commit -m "feat: sales analytics screen with KPIs and revenue chart"
```
