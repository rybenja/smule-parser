# Smule Solo Recordings Parser

A Selenium-based parser to find open invitations and solo recordings by a Smule user where they are the only performer.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.x](https://img.shields.io/badge/python-3.x-blue.svg)](https://www.python.org/downloads/)

## What It Does

Finds open invitations and solo recordings where:
- ✓ Exactly 1 performer (the target user)
- ✓ Created by the user as an open invitation or solo recording
- ✓ Optionally filter by time period (e.g., last 14 days)

This filters out:
- ✗ Collaborations (even if the user initiated them)
- ✗ Songs where the user joined others
- ✗ Recordings older than the time filter (if specified)

## Installation

1. Clone the repository:
```bash
git clone https://github.com/rybenja/smule-parser.git
cd smule-parser
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

Requirements:
- Python 3.x
- Selenium
- ChromeDriver (must be installed separately)

## Configuration

1. Copy the example configuration file:
```bash
cp config.ini.example config.ini
```

2. Edit `config.ini` to set the Smule profiles to check:

```ini
[DEFAULT]
profiles = Username1,Username2,Username3,Username4
limit = 50

[EMAIL]
smtp_server = smtp.gmail.com
smtp_port = 587
from_email = youremail@gmail.com
to_email = youremail@gmail.com
password = your_app_password_here
```

**[DEFAULT] Section:**
- `profiles` - Comma-separated list of Smule usernames to check for open invitations and solo recordings
- `limit` - Maximum number of recordings to fetch (not used currently, kept for compatibility)

**[EMAIL] Section (optional, for email reports):**
- `smtp_server` - SMTP server address (default: smtp.gmail.com for Gmail)
- `smtp_port` - SMTP port (default: 587 for TLS)
- `from_email` - Sender email address
- `to_email` - Recipient email address
- `password` - Email password (for Gmail, use an [App Password](https://support.google.com/accounts/answer/185833))

## Usage

### Basic Usage

Find all open invitations and solo recordings from the last 14 days (default):
```bash
python smule_selenium_parser.py --check-initiators
```

### Incremental Mode (Recommended for Regular Use)

Only fetch new recordings since the last run:
```bash
python smule_selenium_parser.py --check-initiators --incremental
```

### Send Email Report

Generate and send report via email:
```bash
python smule_selenium_parser.py --check-initiators --send-email
```

### Incremental with Email (Ideal for Scheduled Runs)

Check for new recordings and email the report:
```bash
python smule_selenium_parser.py --check-initiators --incremental --send-email
```

### With Custom Time Filter

Find open invitations and solo recordings from the last 30 days:
```bash
python smule_selenium_parser.py --check-initiators --days 30
```

### With Recording Limit

Find only first 50 open invitations and solo recordings from the last 14 days:
```bash
python smule_selenium_parser.py --check-initiators --limit 50
```

### Visible Browser Mode

Run with visible browser (for debugging):
```bash
python smule_selenium_parser.py --check-initiators --visible
```

## Command Line Arguments

- `--check-initiators` - Enable solo recording detection (required)
- `--incremental` - Only fetch recordings newer than last run (recommended for regular use)
- `--send-email` - Send HTML report via email (requires EMAIL config in config.ini)
- `--limit N` - Maximum recordings to fetch (default: all available from profile page)
- `--days N` - Only check recordings from last N days (default: 14, ignored if --incremental)
- `--visible` - Run browser in visible mode (not headless)

## How It Works

### Basic Flow

1. **Load Profile Page**: Opens the user's Smule profile in a browser
2. **Click "Load More"**: Automatically clicks the "Load More" button to load more recordings
3. **Detect Solo Recordings**: For each recording, opens the page and counts user profile links
   - Solo recording = exactly 1 user profile link (the target user)
   - Collaboration = 2 or more user profile links
4. **Filter by Date**: Optionally skips recordings older than specified days
5. **Save Results**: Saves only solo recordings to timestamped JSON files

### Incremental Mode

When using `--incremental`:
1. Checks `.last_run` timestamp file from previous run
2. Only processes recordings newer than the last run timestamp
3. Saves new timestamp after successful completion
4. Next run will only check recordings added since this run

**Benefits:**
- Much faster for regular monitoring
- Only shows new recordings in reports
- Ideal for daily/weekly scheduled runs
- Automatically tracks state between runs

### Email Reports

When using `--send-email`:
1. Generates HTML email with all solo recordings
2. Sends via SMTP using config.ini credentials
3. Works with Gmail (use App Password) or other SMTP servers
4. Email includes summary stats and clickable recording links

## Detection Method

The parser uses Selenium to render each recording page and identify performers by:
- Finding all `<a>` tags linking to user profiles (e.g., `https://www.smule.com/Username`)
- Filtering out non-user links (songs, recordings, app links, etc.)
- Counting actual performer links
- **Solo recording** = exactly 1 performer link matching the target user

This is more accurate than parsing the API because:
- The API doesn't always return open calls
- The API has a 24-48 hour sync delay
- The rendered HTML shows the true current state

## Output

### Individual JSON Files

Format: `{username}_selenium_{timestamp}.json`

Example: `Username1_selenium_20251225_131812.json`

Contains only solo recordings (url and created_at only):
```json
[
  {
    "url": "https://www.smule.com/recording/song-title/1234567890_9876543210",
    "created_at": "2025-12-24T03:42:56.000Z"
  },
  {
    "url": "https://www.smule.com/recording/another-song/1234567890_1111111111",
    "created_at": "2025-12-23T15:20:30.000Z"
  }
]
```

**Note:** After each run, only the latest result file per user is kept. Old files are automatically deleted to save space.

### HTML Email Report

Format: `solo_recordings_email_{timestamp}.html`

An email-ready HTML file listing all users and their solo recordings:
- Summary statistics (total users, total recordings)
- Each user as a separate section
- Recordings sorted from latest to oldest
- Clickable URLs with formatted dates
- Professional styling for email clients

**Note:** Only the latest HTML report is kept. Previous reports are automatically deleted.

## Example Run

```
================================================================================
SMULE SOLO RECORDINGS PARSER
================================================================================
Profiles to check (4): Username1, Username2, Username3, Username4
================================================================================

================================================================================
[1/4] Processing: Username1
================================================================================

Fetching recordings for: Username1
Note: Using Selenium for JavaScript rendering
This may take a while...

  Loaded 12 recordings initially...
  Loaded 24 recordings (clicked Load More 1 times)...
  No 'Load More' button found (clicked 1 times total)
Found 24 recordings

Checking who initiated each recording...
  [1/24] Checking...
    ✗ Initiated by OtherUser (2 performers)
  [2/24] Checking...
    ✓ Solo by Username1 (1 performer)
  ...

================================================================================
Total recordings checked: 24
Solo by Username1 (1 performer only): 4
Initiated by Username1 (includes collabs): 6

Exported solo recordings to: results/Username1_selenium_20251225_131812.json

================================================================================
[2/4] Processing: Username2
================================================================================
...

================================================================================
GENERATING HTML EMAIL REPORT
================================================================================

Generated HTML email: results/solo_recordings_email_20251225_131812.html

================================================================================
FINAL SUMMARY
================================================================================
Total users checked: 4
Users with solo recordings: 3
Total solo recordings found: 12
================================================================================
```

## Limitations

1. **Profile Page Limit**: The "Load More" button typically only loads 12-24 additional recordings beyond the initial 12
2. **Slower than API**: Must render each page with Selenium, so it's slower than API-based approaches
3. **Requires ChromeDriver**: Must have ChromeDriver installed and in PATH
4. **Recent Recordings Only**: Best for finding recent solo recordings; older ones may not be loaded

## Why Not Use the API?

The Smule API (`/performances/json`) has limitations:
- **Sync delay**: 24-48 hours for new recordings
- **Missing recordings**: Open calls where nobody joined often don't appear
- **Incomplete data**: Some solo recordings are excluded from the API response

The Selenium approach finds these recordings by actually visiting the pages.

## Scheduling Automated Runs

### Linux / macOS (cron)

Run the parser automatically at 1:00 AM daily using cron:

1. Make the script executable:
```bash
chmod +x run_incremental.sh
```

2. Edit your crontab:
```bash
crontab -e
```

3. Add this line:
```
0 1 * * * /path/to/smule/run_incremental.sh >> /path/to/smule/cron.log 2>&1
```

Replace `/path/to/smule/` with the actual path to your installation.

**macOS Note:** You may need to grant Terminal "Full Disk Access" in System Preferences > Security & Privacy > Privacy for cron to work properly.

### Windows (Task Scheduler)

Run the parser automatically at 1:00 AM daily using Task Scheduler:

1. Open Task Scheduler (search "Task Scheduler" in Start menu)

2. Click "Create Basic Task"

3. Configure the task:
   - **Name:** Smule Parser
   - **Trigger:** Daily at 1:00 AM
   - **Action:** Start a program
   - **Program/script:** `C:\path\to\smule\run_incremental.bat`
   - **Start in:** `C:\path\to\smule\`

4. Enable "Run whether user is logged on or not" (optional)

Replace `C:\path\to\smule\` with the actual path to your installation.

**Alternative (Command Line):**
```cmd
schtasks /create /tn "Smule Parser" /tr "C:\path\to\smule\run_incremental.bat" /sc daily /st 01:00
```

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Author

Ruben Benjamin - [GitHub](https://github.com/rybenja)
