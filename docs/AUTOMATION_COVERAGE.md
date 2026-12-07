# MahaVistaar automation coverage

The full run includes 325 workbook cases, 21 suggestion checks, two UI smoke checks, and 24 external API checks.

| Sheet | Cases | Automation status | Notes |
|---|---:|---|---|
| UI UX | 107 | Partial | Stable UI checks are automated. Browser permissions, network fault injection, exact performance budgets, cross-browser/device matrix and some accessibility checks need dedicated fixtures. |
| Digital farm videos | 51 | Automated | Each case checks the thumbnail in the latest reply and confirms the video playhead advances after clicking Play. TTS is reported separately. |
| FAQ Questions | 41 | Automated | Data-driven ask/response checks with the configured AI judge. |
| Pest detection | 25 | Partial | Feature discovery and UI readiness are automated. Image fixtures, camera permission, upload matrix and diagnosis ground truth require supplied image corpus/backend fixture. |
| Glossary/Search terms | 27 | Partial | Term response + network diagnostics are automated. Exact tool invocation requires stable backend trace/event access. |
| FAQ Video | 36 | Partial | FAQ conversation checks are automated through the chatbot suite; exact video playback/transcript validation requires video fixtures. |
| Pocra DBT | 38 | Partial | Conversation flow checks are automated. Exact backend value reconciliation requires known test farmer/application fixtures and API access. |
| Suggestions | 21 | Automated | English, Hindi, and Marathi cases check six agricultural topics and a topic switch. The configured judge scores each visible card against the reply it follows. |

## Daily external API checks

| Topic | Locations and data | Cases |
|---|---|---:|
| Today's weather | Nashik and Yavatmal, current IST date, temperatures and rainfall | 6 |
| Mandi price | Onion at Lasalgaon APMC in Nashik, dated rate per quintal | 3 |
| Local agriculture officers | Named staff and designation in Nashik and Yavatmal | 6 |
| Krishi Vigyan Kendras | Named centres and locations near Nashik | 3 |
| Agricultural warehouses | Named facilities and locations near Yavatmal | 3 |
| Soil testing laboratories | Named labs and locations near Nashik | 3 |

Each location is tested in English, Hindi, and Marathi. The checks require a
completed chat run and an external transaction. A service that confirms an
empty lookup passes with `Verified (no data)`. When data is available, the
checks validate the records, reply language, and location. The daily report
lists the service result, AI verdict and reason, and Listen playback status.

## Why some cases are marked Partial

A Playwright browser can verify the rendered result, but it cannot safely prove a backend-only condition such as `search_videos` invocation or exact Marqo ranking without either:

1. a stable trace/event endpoint exposed to the test, or
2. a controlled backend test fixture/mock.

Those hooks are intentionally captured in `NetworkMonitor` so the remaining assertions can be made once the application's actual AG-UI/tool payload schema is confirmed.
