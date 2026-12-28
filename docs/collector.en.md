# Local collector

[简体中文](collector.md) · **English**

[Project home](../README.en.md) · [Install and restore](install.en.md) · [Hardware guide](hardware.en.md)

Run `python3 install.py sync` to send local Codex activity to your prism. To see the same data in a browser without a board, run `python3 install.py preview`. Both commands read local records directly. You don't need a separate dashboard, a cloud service or an API key.

## Check the live browser view

![Live preview with sample chats. Coding at the top, testing on the right, unread completion at the bottom and a question on the left.](media/live.png)

The live preview uses Chinese labels. In this example, the legend matches each node by direction, color and icon. Two chats are active, one needs an answer and one has an unread result. The preview omits chat titles and message text.

- Click the scene, focus the canvas and press Enter or Space, or pick a tab at the bottom.
- Drag on Home to simulate parallax. When there are more than eight chats, use **下一组** (next group). The pause button only pauses the animation.
- Select a date on the Token chart, or drag sideways and hold to step through the week. Drag on the quota page for a reset countdown. Release to return to the default readout.
- Home refreshes about every two seconds. **刚刚** marks recent activity. The idle preview server exits two minutes after the last page closes.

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

The seven-day chart includes today. Each day starts at midnight UTC+8. For each log and day, the collector prefers `token_usage_record`. Otherwise it uses individual counts or changes in cumulative totals from `token_count`. It removes duplicates by response ID, falling back to timestamp and usage when an ID is missing.

Input already includes cached input, and output includes reasoning tokens. The collector counts each only once. When only a total is available, unknown input or output values stay blank. The totals reflect readable local history and may differ from the billing page.

The [background process](../prism_tokens.py) refreshes every five seconds. Allow up to 120 seconds for the first scan and 20 seconds for subsequent incremental updates. Cached data is marked stale after 15 seconds and discarded at 180 seconds or when the day changes.

### Weekly quota

The display shows the remaining percentage and reset time from the latest valid reading. Times are shown in UTC+8. Readings older than five minutes are marked stale. Once the reset time passes, the display waits for a new reading. Updates depend on new local logs. The collector neither sends model requests to refresh the quota nor estimates the percentage from token totals.

## Data flow and privacy

- Session logs can contain messages, tool arguments and commands. The collector classifies activity and aggregates usage locally. It doesn't read credential files or report data to external services. Installation and builds need internet access to download dependencies.
- The [live preview](../prism_live.py) listens only on a temporary port on `127.0.0.1` and uses a random URL path. The browser receives hashed session identifiers, status and statistics. Keep the port private and don't share your live preview URL.
- The [node cache](../prism_slots.py) stores hashed chat and turn identifiers, positions, colors and information about parallel chats. The default location is `~/Library/Caches/CodexPrism` on macOS or `$XDG_CACHE_HOME/codex-prism` on Linux, usually `~/.cache/codex-prism`. A custom data directory uses its own `.prism-cache` subdirectory. Numeric token snapshots live in a per-user `codex-prism-tokens-…` directory under the system temporary directory.
- USB carries only the summary fields below. Usage, quota and task counts can still be sensitive. Connect only trusted devices. Use synthetic data in bug reports and remove real figures from diagnostic output. Firmware backups are separate from collector data. See [Restore a backup](install.en.md#restore-a-backup).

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
