# Local collector

[简体中文](collector.md) · **English**

[Project home](../README.en.md) · [Install and restore](install.en.md) · [Hardware guide](hardware.en.md)

Run `python3 install.py sync` to send local Codex activity to your prism. To start the collector automatically when you sign in, see [Start sync at login](install.en.md#start-sync-at-login). To see the same data in a browser without a board, run `python3 install.py preview`. Both commands read local records directly. You don't need a separate dashboard, a cloud service or an API key.

On [Windows](install.en.md#windows), use `.\install.ps1 sync` or `.\install.ps1 preview` in PowerShell. The default data directory is `%USERPROFILE%\.codex`. Use a local drive. The collector rejects UNC paths, alternate data streams and redirected log files. The command classifier recognizes PowerShell and cmd wrappers, including `py -3.12 -m pytest`, `Invoke-Pester` and `dotnet test`.

## Check the live browser view

The preview follows your computer's language by default. It opens in Chinese on Chinese-language systems and in English otherwise. Select **English** or **中文** in the upper right to switch the interface and legend while keeping the current tab and selected date.

To choose the starting language, run `python3 install.py preview --lang en` or `python3 install.py preview --lang zh`. You can also set the `CODEX_PRISM_LANG` environment variable to `en` for English, `zh` for Chinese or `auto` to follow your system again.

![Live preview with sample chats. Coding at the top, testing on the right, unread completion at the bottom and a question on the left.](media/live.en.png)

This example shows four simulated chats. The `</>` at the top means **Coding**, the flask on the right means **Testing**, the check mark at the bottom means **Done (unread)** and the question mark on the left means a chat needs your reply. An infinity symbol means **Working** and three dots mean **Thinking**. The legend matches each node by position and color without revealing chat titles or messages. **Recent** highlights a brief action that just happened.

- Click the scene or focus the canvas and press Enter or Space to cycle through **Home**, **Tokens** and **Weekly quota**. You can also choose a tab at the bottom.
- On **Home**, drag to simulate tilting the prism. Release to center it. With more than eight chats, select **Next group** to see the others. An indicator alerts you to pending replies even when you're viewing another group or tab.
- On **Tokens**, select a date to see that day's total, input and output. Drag left and hold to step back from yesterday, or drag right to start at the earliest day and step forward. Release to return to today.
- **Weekly quota** shows the percentage remaining. If a reset time is available, drag and hold to see the countdown. Release to restore the usual reading.

Home refreshes about every two seconds. **Pause** freezes the animation while data continues to update. After you close all preview tabs, the server exits after two minutes of inactivity.

## Local time and day boundaries

The collector groups usage by your computer's time zone. Each day starts at local midnight, and the seven-day chart includes today. Each record uses the offset in effect when it was recorded. A day can span 23 or 25 hours where daylight saving time applies. When the clocks go back, separate events in both occurrences of the repeated hour count toward that day's total.

The computer converts quota update and reset times for the prism. The preview formats those times in the browser's local time zone. If you set `TZ` in the terminal, run `python3 install.py doctor` and compare its local time and UTC offset with your browser's.

**After changing the system time zone, restart any running sync and preview services, then open the new preview URL.** The collector regroups the logs for the new time zone. There's no need to reflash the board. If only the browser's time zone changed, refresh the preview page.

## Data sources

The collector looks in `~/.codex` by default. If you use a custom directory, set `CODEX_HOME` in the terminal running the installer to the same directory Codex uses. The collector can only see conversations recorded on this computer. Cloud conversations that exist only in your browser won't appear.

| Data | How the collector reads it | Limitations |
| --- | --- | --- |
| Chats and status | The [task index](../prism_tasks.py) opens `state_5.sqlite` in read-only mode. The [log reader](../prism_rollouts.py) follows session events. | This relies on Codex's local SQLite schema and event formats. Missing tables or fields can make individual features unavailable. |
| Activity and requests for input | The [activity tracker](../prism_activity.py), [action classifier](../prism_actions.py) and [request detector](../prism_requests.py) interpret tool calls, command patterns and wait events. | Status is inferred locally. Brief actions may merge into one. The collector never runs commands from the logs. |
| Tokens | The [usage index](../prism_usage.py) scans JSONL files and Zstandard-compressed logs in `sessions` and `archived_sessions`. | Deleting logs or switching computers changes the visible totals. A damaged compressed archive can make a whole snapshot unavailable. |
| Weekly quota | The [quota reader](../prism_quota.py) checks the 32 most recently updated entries in the index. For each uncompressed JSONL file it searches the last 2 MiB for quota events. | The weekly view requires a 10,080-minute window. It may be blank if all logs are compressed, only shorter windows are present or no quota events have been recorded. |

## Reading the display

### Home

Home looks for top-level chats active in the last 24 hours, excluding archived chats and subagents. A chat appears when its log shows work in progress or a request for input. During parallel work, each chat keeps its own position and color within a group of up to eight nodes.

When one of those chats finishes, its node shows a check mark until you read the chat. This depends on `thread_read_receipts`. If that table is missing, the collector can't reliably tell what you've read, so completed nodes disappear. Canceling a turn doesn't trigger the success animation.

### Token usage

For each log and day, the collector prefers `token_usage_record`. Otherwise it uses individual counts or changes in cumulative totals from `token_count`. It removes duplicates by response ID, falling back to timestamp and usage when an ID is missing.

Input already includes cached input, and output includes reasoning tokens. The collector counts each only once. When only a total is available, unknown input or output values stay blank. The totals reflect readable local history and may differ from the billing page.

The [background process](../prism_tokens.py) refreshes every five seconds. Allow up to 120 seconds for the first scan and 20 seconds for subsequent incremental updates. Cached data is marked stale after 15 seconds and discarded at 180 seconds or when the day changes.

### Weekly quota

The display shows the remaining percentage and reset time from the latest valid reading. Readings older than five minutes are marked stale. Once the reset time passes, the display waits for a new reading. Updates depend on new local logs. The collector neither sends model requests to refresh the quota nor estimates the percentage from token totals.

## Data flow and privacy

- Session logs can contain messages, tool arguments and commands. The collector classifies activity and aggregates usage locally. It doesn't read credential files or report data to external services. Installation and builds need internet access to download dependencies.
- The [live preview](../prism_live.py) listens only on a temporary port on `127.0.0.1` and uses a random URL path. The browser receives hashed session identifiers, status and statistics. Keep the port private and don't share your live preview URL.
- The [node cache](../prism_slots.py) stores hashed chat and turn identifiers, positions, colors and information about parallel chats. The default location is `%LOCALAPPDATA%\CodexPrism\Slots` on Windows, `~/Library/Caches/CodexPrism` on macOS or `$XDG_CACHE_HOME/codex-prism` on Linux, usually `~/.cache/codex-prism`. A custom data directory uses its own `.prism-cache` subdirectory. Numeric token snapshots live in a per-user `codex-prism-tokens-…` directory under the system temporary directory.
- USB carries only the summary fields below. Usage, quota and task counts can still be sensitive. Connect only trusted devices. Use synthetic data in bug reports and remove real figures from diagnostic output. Firmware backups are separate from collector data. See [Restore a backup](install.en.md#restore-a-backup).

## Sync diagnostics

If you see the [amber dot or disconnected plug](install.en.md#troubleshooting), check `~/.codex-prism/logs/sync.jsonl` on your computer. On Windows, use `%USERPROFILE%\.codex-prism\logs\sync.jsonl`. The [USB collector](../prism_diagnostics.py) creates this file as needed and writes one JSON object per line. Routine updates leave no log entries.

| Fields | What to look for |
| --- | --- |
| `utc`, `event` | Match the UTC timestamp to the interruption. `error` marks a communication issue, `gap` a step or acknowledgment interval lasting at least 15 seconds, and `recovered` the first successful acknowledgment after an error. |
| `stage`, `reason` | For `discover` or `open` failures, check the device, port availability and permissions. The collector waits for a request (`ready`), gathers data (`collect`), sends a summary (`send`) and waits for confirmation (`ack`). A `missed_ack` means the next request arrived before confirmation of the last update. |
| `failures`, `elapsed_ms`, `gap_ms` | Consecutive failures, time spent in the current step and time since the last successful acknowledgment. Times are in milliseconds. Before the first acknowledgment, the interval starts when sync starts. |

The collector logs a repeated error at the same stage at most once every 60 seconds. A change in stage or error type and a confirmed recovery are logged immediately. It keeps the current file and one previous file, `sync.jsonl.1`, each up to 256 KiB. Logs stay local and exclude chats, port names, device serial numbers, paths, raw exceptions, packet contents, token counts and quota. Sync continues if logging fails.

## Adapting the data source or display

The [host bridge](../prism_bridge.py) and [firmware parser](../CodexPrism/StatusFrame.h) exchange one line at a time at 115200 baud. About every two seconds, the board sends `CODEXPRISM/8 READY`. The collector responds with one `P8` summary line. After parsing it successfully, the board replies `P8 OK`. The bridge also recognizes earlier protocol versions. It waits for a recognized greeting before sending usage data.

| Field group | Contents |
| --- | --- |
| Events | Sequence number, completion or error flag, and the outcome for a departing node |
| Tasks | Chat count, status codes, encoded positions and colors, and an indicator for pending input on other tabs. Details are sent for up to 64 nodes. |
| Quota | Whole percentage remaining, stale flag, reset time, last update time and countdown |
| Usage | Month and day, seven daily totals, daily input and output counts, and separate flags for missing and loading data |

The current task codes are `R` for working, `H` for thinking, `C` for coding, `T` for testing, `W` for waiting and `D` for completed but unread. USB frames omit raw session IDs, chat titles, messages, commands and directory paths.

For a custom data source, use the [bridge tests](../test_prism_bridge.py) as examples of the expected snapshot structure. Keep the greeting and acknowledgment exchange intact. When adapting a display, you can keep this protocol and change the firmware independently.
