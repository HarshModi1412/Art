# Plan: One Tap Manager Android app, exact copy of the web app

Date: 2026-12-22. Source: `D:\Claude\Art`. Target: `D:\Claude\OneTapManager`.
Supersedes: the UI approach in `android-conversion.md` (Compose screens). Its
"everything runs on the phone" rule is kept.

## The request

"Copy it exactly ... carry whole css and every logic and everything ... look and
function exactly the same ... make sure you implement ios css ... 100% same."

## What was found

| Finding | Evidence | Consequence |
|---|---|---|
| The current Android screens are hand-written Compose. Compose cannot read CSS. | `ui/**/*.kt` | They can never be an exact copy, only a likeness. |
| They copy the wrong colour layer. | `ui/theme/Color.kt` uses `#5C6790` from `smart.css`; `ios.css` loads after it and replaces every token (`--primary-fill: #0071e3`, `--bg: #f2f2f7`) | This is why the app did not look like the site. |
| 14 of the modules only say "Full module coming soon". | `ui/nav/AppNav.kt`, `placeholderRoutes` | Most functions are missing. |
| `backend/core/*.py` in the app already matches the source. `backend/main.py` (the API) and `Smart CafeX/` (the whole UI) are absent. | file-by-file compare | Carry these over, unedited. |
| The live site is suspended. | `onetapmanager.com` and the Render address answer 503 "This service has been suspended" | The app cannot just open the website. |
| The unedited backend starts on Android's library set (pydantic 1, no onnxruntime, OpenCV, ffmpeg or supabase). | test run: 374 routes, `/smart` and `ios.css` answer 200 | It can run on the phone. |
| The daily job calls `connectors.sync_all`, which does not exist. The error is swallowed. | `PythonBridge.kt`, `backend/core/connectors.py` | The morning sync has never run. |

## Approach

Ship the real files and run them on the phone.

```
 Android app
 +--------------------------------------------------------------+
 | MainActivity                                                 |
 |   WebView  ---- http://127.0.0.1:8765/smart ----+            |
 |     smart.html + smart.css + ios.css            |            |
 |     + journey.css + *.js   (unedited)           v            |
 |                                     phone_server.py          |
 |   native help the page needs:         key check              |
 |     file picker, camera, saving       backend/main.py        |
 |     downloads, popups, outside          (unedited, 374 routes)|
 |     links, back button, safe areas    backend/core/*.py      |
 |                                              |               |
 | DailyRefreshWorker -- /api/admin/tick -------+               |
 +----------------------------------------------|---------------+
                                                v
                          app-private storage (accounts, data, media)
```

| Option | Same look | Same function | Verdict |
|---|---|---|---|
| A. Real UI and real backend on the phone | Yes, same files | Yes, except the list under Limits | **Chosen** |
| B. App opens the live site | Yes | Yes, but only while the server is paid for and online | Rejected: suspended today |
| C. Keep rewriting screens in Kotlin | No | No | Rejected: cannot use the CSS |

Decided by the request itself: only A carries the CSS and logic and works today.

## CEO review (mode: HOLD SCOPE, set by "100% same")

No additions, no cuts. Reversibility 4/5: the old screens stay in the project,
unused, and every change is an uncommitted edit in a clean git repo.

**What can fail, and what the seller sees**

| Failure | Handling | Seller sees |
|---|---|---|
| Backend does not start | error returned to the screen | message and Try again |
| Port 8765 taken by another app | bind fails, named error | message and Try again |
| App closed or restarted | sessions saved to a private file, 30-day limit like the site | still signed in |
| Session file damaged | ignored, start empty | sign in again |
| UI revokes a download link straight after the click | file kept at click time | file in Downloads |
| No app for a link | caught | short message |
| WebView process dies | screen rebuilt at the same page | brief reload |
| Another app on the phone calls 127.0.0.1:8765 | per-launch key required on every request | nothing; it gets 403 |

**Must never ship in the APK:** `data/user.csv`. `main.py` seeds accounts from it,
so every phone would receive all 799 accounts and their password hashes. The copy
script has a fixed allow-list and carries only `data/sample_transactions.csv`.

## Design review

Scored on how fully the plan settles what the user sees.

| Pass | Before | After | What the plan settles |
|---|---|---|---|
| Information architecture | 3 | 10 | Same screens and order as the site; it is the same HTML |
| States (loading, empty, error) | 4 | 9 | All in-app states inherited. New: start-up screen and its error |
| User journey | 5 | 9 | Opens at `/smart`; stays signed in; back button walks the app's own history |
| Generic look risk | 6 | 10 | Nothing redrawn |
| Design system | 2 | 10 | `ios.css` loads third, as on the site, and wins |
| Phone and accessibility | 5 | 9 | See below |

iOS styling details the phone must supply for `ios.css` to work:

- **Safe areas.** `ios.css` uses `env(safe-area-inset-*)` so the bar material runs
  under the clock and the tab bar under the gesture line. The page is laid out edge
  to edge. If the phone's WebView is too old to report the insets, the app detects
  that and pads instead, so nothing sits under the clock.
- **Dark mode.** The page asks for `prefers-color-scheme`. The app theme is fixed to
  light today, which would always answer "light". It gets a night variant.
- **Status bar icons** follow the page's own Light/Dark switch.
- **Blur** (`backdrop-filter`) and `:has()` work in Android's WebView (Chromium).
- **Font.** `ios.css` asks for Apple's system font first. Apple does not license it
  for Android, so phones use the next one in the list, as they do on the site.

## Developer experience review

The developer here is the owner, who ships often and edits the web app first.

| Pass | Before | After | What the plan settles |
|---|---|---|---|
| Getting started | 2 | 8 | One command copies, one builds |
| Commands | 1 | 9 | `python tools/sync_from_art.py`, and `--check` |
| Errors | 3 | 8 | Names each file that differs; exit code 1 |
| Docs | 2 | 8 | `README.md` in the Android project |
| Upgrades | 1 | 9 | Edit the web app, run the sync, build |
| Environment | 3 | 7 | This PC has no Java or Android SDK; GitHub builds the APK |
| Measurement | 1 | 9 | Emulator test in the build checks the real screen and iOS colours |

## Limits: what cannot be the same on a phone alone

1. **Anything the public internet must reach.** WhatsApp and Instagram callbacks,
   Google or ChatGPT sign-in. A phone has no public address. The screens are there;
   these need the server back on. Shop websites are solved: see `shop-hosting.md`.
2. **Existing accounts: solved.** The server's Supabase key must
   not be put in an app, because it opens every account. So the key stays in Supabase,
   in a small function called `phone`. See "Supabase link" below.
3. **Anything that runs on the server's secret keys.** AI writing and AI pictures on
   One Tap Manager's own account, reset emails, posting to Instagram, sending through
   WhatsApp. A key inside an app can be copied out by anyone who has the app, so none
   is included. AI writing falls back to the backend's built-in wording, as it does on
   the site when no key is set.
4. **Paying.** The trial locks after 14 days, as on the site, and there are no
   Razorpay keys on the phone to pay with. Owner's decision: see Open question.
5. **The AI label on videos.** It needs ffmpeg, which has no Android build for this
   app's Python. The video is kept, unlabelled, and the backend reports it.
6. **Background posts.** The site's schedule runs every 15 minutes. On the phone it
   runs while the app is open, and once a day in the background.

Items 1 to 4 all come back if the app opens the live site instead (option B), once
the site is running again. That is a small change: `HOME` in `web/PhoneServer.kt`.

## Supabase link (23 December 2026)

The website is not coming back, so the app signs in through Supabase itself.

- `supabase/functions/phone/index.ts` runs inside the Supabase project. It checks the
  email and password, gives the phone a session, and only ever touches the rows and
  files of the account that signed in.
- `app/src/main/python/phone_cloud.py` sends the backend's reads and writes there.
- `tools/sign_apk.py --supabase https://<project>.supabase.co` turns it on: it adds the
  address to the APK while signing, and `PhoneServer.kt` reads it. Without it, accounts
  are kept on the phone only. The address is public; no key goes in the app.

To switch it on: deploy the function with "Verify JWT" off, then sign the newest GitHub
build with `--supabase`. No rebuild is needed. GitHub's own builds have no address, so
the emulator tests never sign up people in the real project.

Live since 23 December 2026 in the project One_Click. The phone's own code passed 16
checks against it (sign-up, sales, product, picture, shop, sign-in from a second phone,
sign-out, account deletion) with a temporary account, and nothing of it is left. Not
tried on a real phone yet.

Sales data the website saved is encrypted with the server's `CS_SECRET_KEY`. Until the
owner adds that value to the function's secrets in Supabase, those old uploads cannot be
opened. Accounts, products and shops do not need it.

**Speed.** One trip to Supabase takes about a quarter of a second, and the backend asks
for the same few tables many times per screen. `phone_cloud.py` fetches the tables a
screen needs side by side and keeps them until that request ends. A write makes the
copy of that table old at once. Measured on the real project, same connection:

| Screen | Before | After |
|---|---|---|
| Account | 5.7 to 6.1 s, 14 trips | 0.8 to 1.0 s, 3 trips |
| Home and Approvals | 15.9 to 24.5 s, 46 to 53 trips | 1.4 to 5.3 s, 8 to 14 trips |
| Suppliers | 14.4 to 14.7 s, 30 trips | 2.6 to 3.0 s, 10 trips |

**Shops** are shown to the public by Cloudflare: see `shop-hosting.md`. Supabase cannot do
it on its free address: it turns web pages into plain text unless the project has a paid
custom domain. Supabase also pauses a free project after a week
without use, and the app cannot sign anyone in until it is resumed.

## Tasks

- [x] T1 `tools/sync_from_art.py`: allow-listed, byte-exact copy, `--check`
- [x] T2 `phone_server.py`: start the real app, key check, saved sessions, daily job
- [x] T3 `MainActivity` and `web/`: WebView, files, camera, downloads, popups, links
- [x] T4 Manifest, night theme, network rule for 127.0.0.1 only, pinned libraries
- [x] T5 `.gitattributes` so git never rewrites line endings in the copied files
- [x] T6 GitHub build with an emulator test
- [x] T7 Build the APK and open it on an emulator
- [ ] T8 Try it on a real phone: camera, file upload, downloads, links to other apps
- [x] T10 Six new shop designs, copied from the web app
- [x] T11 Deploy `phone` in the real Supabase project and sign with `--supabase`
- [x] T9 A permanent signing key (`tools/sign_apk.py`, run on the owner's computer), so an update does not need an uninstall

## Verification

Run on Windows: the original with its normal libraries, next to the phone copy with
the exact library versions the Android build installs.

| Check | Result |
|---|---|
| Every copied file against the source | 253 of 253 identical |
| Every endpoint, signed out and in, before and after changes | 1,037 of 1,042 answers identical. The other 5 hold values the backend picks at random (ids, win-back wording, a file's creation time) |
| 22 screens at phone size, light and dark: text, position and computed style of 19,182 elements, and pixels | 42 of 44 identical. The other two differ only in the shop address box, which shows each server's own address |
| The project's own 47 test suites | 46 give the same result on both: 30 pass, 16 fail the same checks on the original too. The other one, `test_scene_templates.py`, needs the backdrop photos of a feature the website has switched off. Four suites that build test videos were given desktop OpenCV |
| Key check, sign-in after restart, busy port, damaged file, daily job | 15 of 15 pass |
| Saving files and theme reporting (`PageHelper.kt` script, in Chromium) | works |
| Chaquopy 15.0.1's own install step with the pinned list, for both phone types | exit 0 |
| APK build and Android 14 emulator (x86_64), on GitHub, commit `4ea281f` | Built. Both tests pass: the real sign-in page with `ios.css`, and sign-up plus sample sales totals equal to the website's |
| The files inside that APK | 147 page and data files identical to the source, the rest is the compiled Python. No account or customer files |
| Account and Approvals pages, 23 December, commit `5459358` | Clicked and swiped at phone, tablet and desktop size, light and dark: no errors. Build and emulator tests pass on GitHub |
| A real phone | **Not done** |

## NOT in scope

- Free scene templates, virtual try-on and watermark removal. The website has all three
  switched off. Turning them on for the phone would need extra libraries and the
  backdrop photos, which git leaves out.
- Deleting the old Compose screens: they are unused but kept, to be removed on request.
- Asking for notification permission: the web app has no such prompt.
- Tests, marketing documents, SQL files and customer data from `Art`: not part of the
  running app.

## Open question

Should the phone app keep the 14-day lock with no way to pay, or be free
(`LAUNCH_MODE=true`)? Default: same as the site.
