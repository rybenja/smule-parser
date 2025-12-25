#!/usr/bin/env python3
"""
Smule Selenium Parser
Uses Selenium to parse dynamically rendered Smule profile pages.
This can detect who initiated recordings by looking at the rendered HTML.
"""

import argparse
import json
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime, timezone
from typing import List, Dict

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.options import Options
    from selenium.common.exceptions import TimeoutException
except ImportError:
    print("Selenium not installed. Install with: pip install selenium")
    print("You also need ChromeDriver: https://chromedriver.chromium.org/")
    exit(1)


class SmuleSeleniumParser:
    """Parser using Selenium for JavaScript-rendered content."""

    def __init__(self, username: str, headless: bool = True):
        """
        Initialize the parser.

        Args:
            username: Smule username
            headless: Run browser in headless mode
        """
        self.username = username
        self.profile_url = f"https://www.smule.com/{username}"
        self.results_dir = 'results'
        os.makedirs(self.results_dir, exist_ok=True)

        # Setup Chrome options
        self.chrome_options = Options()
        if headless:
            self.chrome_options.add_argument('--headless')
        self.chrome_options.add_argument('--no-sandbox')
        self.chrome_options.add_argument('--disable-dev-shm-usage')
        self.chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')

    def get_driver(self):
        """Create and return a WebDriver instance."""
        return webdriver.Chrome(options=self.chrome_options)

    def check_recording_initiator(self, recording_url: str) -> Dict:
        """
        Check who initiated a recording by examining the rendered HTML.

        Args:
            recording_url: URL of the recording

        Returns:
            Dictionary with initiator information
        """
        import re
        driver = self.get_driver()
        try:
            driver.get(recording_url)

            # Wait for page to load
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )

            # Give extra time for JavaScript
            import time
            time.sleep(2)

            # Get the page source after JavaScript execution
            html = driver.page_source

            # Look for performer spans with specific classes
            # The pattern you mentioned: <span type="body" class="...">Username</span>

            # Method 1: Find actual performers by checking for user profile links
            try:
                # Find all links to user profiles (not recordings, not songs)
                # Performers are linked to their profile pages
                performer_links = driver.find_elements(By.TAG_NAME, 'a')
                performers = []
                seen = set()

                for link in performer_links:
                    href = link.get_attribute('href') or ''
                    text = link.text.strip()

                    # Must be a smule.com link
                    if 'smule.com' not in href:
                        continue

                    # Skip non-user links
                    if '/recording/' in href or '/song/' in href or '/apps' in href:
                        continue
                    if 'termsofservice' in href or 'privacy' in href or 'copyright' in href:
                        continue
                    if 'cookiepolicy' in href or 'acknowledgments' in href or 'patents' in href:
                        continue

                    # Extract username from URL (last part of path)
                    username = href.rstrip('/').split('/')[-1]

                    # Valid usernames and reasonable text length
                    if username and text and len(text) > 2 and len(text) < 30 and username not in seen:
                        # Username should be alphanumeric with _ or - or digits
                        clean_username = username.replace('_', '').replace('-', '').replace('0', '')
                        if clean_username and (clean_username.replace('1', '').replace('2', '').replace('3', '').replace('4', '').replace('5', '').replace('6', '').replace('7', '').replace('8', '').replace('9', '')).replace('0', '').isalnum():
                            performers.append(text)
                            seen.add(username)

                if performers:
                    initiator = performers[0] if performers else None
                    is_initiated_by_user = (initiator == self.username)

                    # Only count as user-initiated if:
                    # 1. Exactly 1 performer (solo/open call)
                    # 2. That performer is the user
                    is_solo_by_user = (len(performers) == 1 and initiator == self.username)

                    # Extract creation date from HTML
                    created_at = None
                    created_match = re.search(r'"created_at":"([^"]+)"', html)
                    if created_match:
                        created_at = created_match.group(1)

                    return {
                        'url': recording_url,
                        'initiator': initiator,
                        'all_performers': performers,
                        'total_performers': len(performers),
                        'initiated_by_user': is_initiated_by_user,
                        'is_solo_by_user': is_solo_by_user,
                        'created_at': created_at
                    }
            except Exception as e:
                print(f"Error finding performers: {e}")

            # Method 2: Parse from HTML source
            # Look for the username pattern in rendered HTML
            pattern = rf'<span[^>]*type="body"[^>]*>({self.username})</span>'
            match = re.search(pattern, html)

            if match:
                return {
                    'url': recording_url,
                    'initiator': self.username,
                    'initiated_by_user': True,
                    'detection_method': 'html_pattern'
                }

            return {
                'url': recording_url,
                'initiator': 'unknown',
                'initiated_by_user': False,
                'detection_method': 'not_found'
            }

        finally:
            driver.quit()

    def fetch_recordings_from_api(self, limit: int = 100) -> List[str]:
        """
        Fetch recording URLs from the API endpoint.
        This is faster and more complete than scraping the profile page.

        Args:
            limit: Maximum number of recordings to fetch

        Returns:
            List of recording URLs
        """
        import requests

        api_url = f"https://www.smule.com/{self.username}/performances/json"
        recording_urls = []
        offset = 0
        api_limit = 50

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        print(f"Fetching recording URLs from API...")

        while len(recording_urls) < limit:
            params = {'limit': api_limit, 'offset': offset}

            try:
                response = requests.get(api_url, params=params, headers=headers, timeout=10)
                response.raise_for_status()
                data = response.json()

                songs = data.get('list', [])
                if not songs:
                    break

                # Only get recordings owned by the user
                for song in songs:
                    if song.get('owner', {}).get('handle') == self.username:
                        web_url = song.get('web_url', '')
                        if web_url:
                            full_url = f"https://www.smule.com{web_url}"
                            recording_urls.append(full_url)

                print(f"  Fetched {len(recording_urls)} owned recordings so far...")

                if len(songs) < api_limit:
                    break

                offset += api_limit

            except Exception as e:
                print(f"Error fetching from API: {e}")
                break

        return recording_urls[:limit]

    def fetch_profile_recordings(self, limit: int = None) -> List[str]:
        """
        Fetch recording URLs from the profile page.

        Args:
            limit: Maximum number of recordings to fetch (None = fetch all available)

        Returns:
            List of recording URLs
        """
        driver = self.get_driver()
        recording_urls = []

        try:
            driver.get(self.profile_url)

            # Wait for recordings to load
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "a"))
            )

            # Wait for initial recordings to load
            import time
            time.sleep(3)

            # Get initial recordings
            links = driver.find_elements(By.CSS_SELECTOR, 'a[href*="/recording/"]')
            recording_urls = list(set([link.get_attribute('href') for link in links if link.get_attribute('href')]))
            print(f"  Loaded {len(recording_urls)} recordings initially...")

            # Click "Load More" button to load more recordings
            load_more_clicks = 0
            max_clicks = 50  # Maximum "Load More" clicks

            while load_more_clicks < max_clicks:
                # Stop if we've hit the limit
                if limit and len(recording_urls) >= limit:
                    break

                # Scroll to bottom first
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)

                # Try to find and click "Load More" button
                try:
                    # Look for the Load More button by the span text
                    load_more_buttons = driver.find_elements(By.XPATH, "//span[contains(text(), 'Load More')]")

                    if not load_more_buttons:
                        print(f"  No 'Load More' button found (clicked {load_more_clicks} times total)")
                        break

                    load_more_button = load_more_buttons[0]

                    # Scroll to the button to make it visible
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", load_more_button)
                    time.sleep(1)

                    # Click the button using JavaScript (more reliable)
                    driver.execute_script("arguments[0].click();", load_more_button)
                    load_more_clicks += 1

                    # Wait for new content to load
                    time.sleep(3)

                    # Get updated recording links
                    links = driver.find_elements(By.CSS_SELECTOR, 'a[href*="/recording/"]')
                    new_recording_urls = list(set([link.get_attribute('href') for link in links if link.get_attribute('href')]))

                    if len(new_recording_urls) > len(recording_urls):
                        print(f"  Loaded {len(new_recording_urls)} recordings (clicked Load More {load_more_clicks} times)...")
                        recording_urls = new_recording_urls
                    else:
                        # No new recordings loaded, stop
                        print(f"  No new recordings after clicking (total: {len(recording_urls)})")
                        break

                except Exception as ex:
                    # Error clicking button
                    print(f"  Error or no more 'Load More' button (clicked {load_more_clicks} times): {str(ex)[:50]}")
                    break

            # Return all recordings if no limit, otherwise slice to limit
            return recording_urls[:limit] if limit else recording_urls

        finally:
            driver.quit()

    def run(self, check_initiators: bool = False, limit: int = None, days_filter: int = 14, since_timestamp: str = None):
        """
        Run the selenium parser.

        Args:
            check_initiators: Check who initiated each recording
            limit: Number of recordings to fetch (None = fetch all available)
            days_filter: Only check recordings from last N days (default: 14 days)
            since_timestamp: Only include recordings newer than this timestamp (ISO format)
        """
        print(f"Fetching recordings for: {self.username}")
        print(f"Note: Using Selenium for JavaScript rendering")
        if since_timestamp:
            print(f"Filtering: Only recordings since last run ({since_timestamp})")
        elif days_filter:
            print(f"Filtering: Only recordings from last {days_filter} days")
        print(f"This may take a while...\n")

        # Fetch recording URLs from profile page (includes open calls that API misses)
        recording_urls = self.fetch_profile_recordings(limit=limit)
        print(f"Found {len(recording_urls)} recordings\n")

        if not recording_urls:
            print("No recordings found")
            return

        results = []

        # Import datetime
        from datetime import datetime, timedelta, timezone

        # Setup date filter if specified
        cutoff_date = None
        if since_timestamp:
            # Incremental mode: filter by last run timestamp
            cutoff_date = datetime.fromisoformat(since_timestamp.replace('Z', '+00:00'))
        elif days_filter:
            # Normal mode: filter by days
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_filter)

        if check_initiators:
            print("Checking who initiated each recording...")
            checked_count = 0
            skipped_count = 0

            for idx, url in enumerate(recording_urls, 1):
                print(f"  [{idx}/{len(recording_urls)}] Checking...")
                result = self.check_recording_initiator(url)

                # Apply date filter if specified
                if cutoff_date and result.get('created_at'):
                    try:
                        created_dt = datetime.fromisoformat(result['created_at'].replace('Z', '+00:00'))
                        if created_dt < cutoff_date:
                            if since_timestamp:
                                print(f"    ⊘ Skipped (older than last run)")
                            else:
                                print(f"    ⊘ Skipped (older than {days_filter} days)")
                            skipped_count += 1
                            continue
                    except Exception as e:
                        print(f"    ⚠ Could not parse date: {e}")

                results.append(result)
                checked_count += 1

                total_perf = result.get('total_performers', 0)
                if result.get('is_solo_by_user'):
                    print(f"    ✓ Solo by {self.username} ({total_perf} performer)")
                elif result.get('initiated_by_user'):
                    print(f"    ~ Initiated by {self.username} (but {total_perf} performers - collaboration)")
                else:
                    print(f"    ✗ Initiated by {result.get('initiator', 'unknown')} ({total_perf} performers)")

            # Filter for solo recordings by user
            solo_by_user = [r for r in results if r.get('is_solo_by_user')]
            initiated_by_user = [r for r in results if r.get('initiated_by_user')]

            print(f"\n{'='*80}")
            print(f"Total recordings checked: {checked_count}")
            if days_filter:
                print(f"Skipped (too old): {skipped_count}")
            print(f"Solo by {self.username} (1 performer only): {len(solo_by_user)}")
            print(f"Initiated by {self.username} (includes collabs): {len(initiated_by_user)}")

            # Save results - ONLY solo recordings by user (url and created_at only)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_file = os.path.join(self.results_dir, f"{self.username}_selenium_{timestamp}.json")

            # Simplify output to only url and created_at
            simplified_results = [
                {
                    'url': r['url'],
                    'created_at': r['created_at']
                }
                for r in solo_by_user
            ]

            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(simplified_results, f, indent=2, ensure_ascii=False)

            print(f"\nExported solo recordings to: {output_file}")

            return simplified_results
        else:
            print("Recording URLs:")
            for idx, url in enumerate(recording_urls, 1):
                print(f"{idx}. {url}")
            return []

    @staticmethod
    def get_last_run_timestamp(results_dir: str = 'results') -> str:
        """
        Get the timestamp of the last run from the tracking file.

        Returns:
            ISO format timestamp string of last run, or None if first run
        """
        tracking_file = os.path.join(results_dir, '.last_run')
        if os.path.exists(tracking_file):
            with open(tracking_file, 'r') as f:
                return f.read().strip()
        return None

    @staticmethod
    def save_last_run_timestamp(timestamp: str, results_dir: str = 'results'):
        """
        Save the current run timestamp to the tracking file.

        Args:
            timestamp: ISO format timestamp string
        """
        tracking_file = os.path.join(results_dir, '.last_run')
        with open(tracking_file, 'w') as f:
            f.write(timestamp)

    @staticmethod
    def cleanup_old_results(username: str, results_dir: str = 'results'):
        """
        Remove old result files for a user, keeping only the latest one.

        Args:
            username: Username to clean up files for
            results_dir: Directory containing result files
        """
        import glob

        # Find all JSON files for this user
        pattern = os.path.join(results_dir, f"{username}_selenium_*.json")
        files = glob.glob(pattern)

        if len(files) <= 1:
            # Only 0 or 1 file, nothing to clean up
            return

        # Sort files by modification time (newest first)
        files.sort(key=os.path.getmtime, reverse=True)

        # Keep the first (newest) file, delete the rest
        for old_file in files[1:]:
            try:
                os.remove(old_file)
                print(f"  Removed old result file: {os.path.basename(old_file)}")
            except Exception as e:
                print(f"  Warning: Could not remove {old_file}: {e}")

    @staticmethod
    def send_email(html_file: str, config):
        """
        Send the HTML report via email.

        Args:
            html_file: Path to the HTML file to send
            config: ConfigParser object with email settings
        """
        try:
            # Get email settings from config
            smtp_server = config.get('EMAIL', 'smtp_server')
            smtp_port = config.getint('EMAIL', 'smtp_port')
            from_email = config.get('EMAIL', 'from_email')
            to_email = config.get('EMAIL', 'to_email')
            password = config.get('EMAIL', 'password')

            if not password:
                print("Warning: Email password not set in config.ini")
                print("Email will not be sent. Please add your Gmail App Password to config.ini")
                return False

            # Read HTML content
            with open(html_file, 'r', encoding='utf-8') as f:
                html_content = f.read()

            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = f'Smule Solo Recordings Report - {datetime.now().strftime("%Y-%m-%d")}'
            msg['From'] = from_email
            msg['To'] = to_email

            # Attach HTML content
            html_part = MIMEText(html_content, 'html')
            msg.attach(html_part)

            # Send email
            print(f"Sending email to {to_email}...")
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()
                server.login(from_email, password)
                server.send_message(msg)

            print(f"✓ Email sent successfully to {to_email}")
            return True

        except Exception as e:
            print(f"✗ Error sending email: {e}")
            return False

    @staticmethod
    def generate_html_email(all_user_results: Dict[str, List[Dict]], timestamp: str, results_dir: str = 'results', is_incremental: bool = False):
        """
        Generate HTML email with all users and their solo recordings.

        Args:
            all_user_results: Dictionary mapping username to list of recordings
            timestamp: Timestamp string for filename
            results_dir: Directory to save HTML file
            is_incremental: Whether this is an incremental update
        """
        html_file = os.path.join(results_dir, f"solo_recordings_email_{timestamp}.html")

        html_content = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {
            font-family: Arial, sans-serif;
            max-width: 800px;
            margin: 20px auto;
            padding: 20px;
            background-color: #f5f5f5;
        }
        .container {
            background-color: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        h1 {
            color: #333;
            border-bottom: 3px solid #4CAF50;
            padding-bottom: 10px;
        }
        h2 {
            color: #4CAF50;
            margin-top: 30px;
            margin-bottom: 15px;
        }
        .user-section {
            margin-bottom: 40px;
        }
        .recording-list {
            list-style-type: none;
            padding: 0;
        }
        .recording-item {
            background-color: #f9f9f9;
            margin: 10px 0;
            padding: 15px;
            border-left: 4px solid #4CAF50;
            border-radius: 4px;
        }
        .recording-date {
            color: #666;
            font-size: 0.9em;
            margin-bottom: 5px;
        }
        .recording-link {
            color: #2196F3;
            text-decoration: none;
            word-break: break-all;
        }
        .recording-link:hover {
            text-decoration: underline;
        }
        .stats {
            background-color: #e8f5e9;
            padding: 15px;
            border-radius: 4px;
            margin-bottom: 20px;
        }
        .stats-item {
            margin: 5px 0;
        }
        .no-recordings {
            color: #999;
            font-style: italic;
        }
        .incremental-badge {
            background-color: #2196F3;
            color: white;
            padding: 5px 10px;
            border-radius: 4px;
            font-size: 0.9em;
            margin-left: 10px;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Smule Solo Recordings Report"""

        if is_incremental:
            html_content += """<span class="incremental-badge">New Recordings Only</span>"""

        html_content += """</h1>
        <div class="stats">
"""

        # Calculate total stats
        total_users = len(all_user_results)
        total_recordings = sum(len(recordings) for recordings in all_user_results.values())
        users_with_recordings = sum(1 for recordings in all_user_results.values() if recordings)

        html_content += f"""            <div class="stats-item"><strong>Total Users Checked:</strong> {total_users}</div>
            <div class="stats-item"><strong>Users with Solo Recordings:</strong> {users_with_recordings}</div>
            <div class="stats-item"><strong>{'New ' if is_incremental else 'Total '}Solo Recordings:</strong> {total_recordings}</div>
            <div class="stats-item"><strong>Report Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
        </div>
"""

        # Add each user's section
        for username, recordings in all_user_results.items():
            html_content += f"""
        <div class="user-section">
            <h2>{username}</h2>
"""
            if recordings:
                # Sort by created_at (latest first)
                sorted_recordings = sorted(
                    recordings,
                    key=lambda x: x.get('created_at', ''),
                    reverse=True
                )

                html_content += f"""            <p><strong>Solo Recordings:</strong> {len(recordings)}</p>
            <ul class="recording-list">
"""
                for recording in sorted_recordings:
                    created_at = recording.get('created_at', 'Unknown date')
                    # Format date nicely
                    try:
                        dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                        formatted_date = dt.strftime('%B %d, %Y at %I:%M %p UTC')
                    except:
                        formatted_date = created_at

                    url = recording.get('url', '')

                    html_content += f"""                <li class="recording-item">
                    <div class="recording-date">{formatted_date}</div>
                    <a href="{url}" class="recording-link" target="_blank">{url}</a>
                </li>
"""
                html_content += """            </ul>
"""
            else:
                html_content += """            <p class="no-recordings">No solo recordings found</p>
"""

            html_content += """        </div>
"""

        html_content += """    </div>
</body>
</html>"""

        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(html_content)

        print(f"\nGenerated HTML email: {html_file}")
        return html_file


def main():
    """Main entry point."""
    # Read config file
    import configparser
    config = configparser.ConfigParser()
    config.read('config.ini')

    # Get profiles list from config
    profiles_str = config.get('DEFAULT', 'profiles', fallback=None)
    if not profiles_str:
        print("Error: profiles not found in config.ini")
        print("Please add 'profiles = Username1,Username2,...' to config.ini")
        return

    # Build list of all usernames to check
    all_usernames = [p.strip() for p in profiles_str.split(',') if p.strip()]

    if not all_usernames:
        print("Error: No valid usernames found in profiles")
        return

    parser = argparse.ArgumentParser(
        description='Parse Smule profile using Selenium (JavaScript rendering)'
    )
    parser.add_argument(
        '--check-initiators',
        action='store_true',
        help='Check who initiated each recording (slower)'
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=None,
        help='Number of recordings to fetch (default: all available from profile page)'
    )
    parser.add_argument(
        '--visible',
        action='store_true',
        help='Run browser in visible mode (not headless)'
    )
    parser.add_argument(
        '--days',
        type=int,
        default=14,
        help='Only check recordings from last N days (default: 14)'
    )
    parser.add_argument(
        '--incremental',
        action='store_true',
        help='Only fetch recordings newer than last run (ignores --days)'
    )
    parser.add_argument(
        '--send-email',
        action='store_true',
        help='Send report via email (requires email config in config.ini)'
    )

    args = parser.parse_args()

    # Check for incremental mode
    last_run_timestamp = SmuleSeleniumParser.get_last_run_timestamp()
    is_incremental = args.incremental and last_run_timestamp

    if args.incremental and not last_run_timestamp:
        print("Note: --incremental specified but no previous run found. Running full scan.\n")
        is_incremental = False

    print(f"\n{'='*80}")
    print(f"SMULE SOLO RECORDINGS PARSER")
    print(f"{'='*80}")
    print(f"Profiles to check ({len(all_usernames)}): {', '.join(all_usernames)}")
    if is_incremental:
        print(f"Mode: Incremental (since {last_run_timestamp})")
    else:
        print(f"Mode: Full scan (last {args.days} days)")
    print(f"{'='*80}\n")

    # Collect results for all users
    all_user_results = {}
    current_run_timestamp = datetime.now(timezone.utc).isoformat()
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    for idx, current_username in enumerate(all_usernames, 1):
        print(f"\n{'='*80}")
        print(f"[{idx}/{len(all_usernames)}] Processing: {current_username}")
        print(f"{'='*80}\n")

        selenium_parser = SmuleSeleniumParser(current_username, headless=not args.visible)
        results = selenium_parser.run(
            check_initiators=args.check_initiators,
            limit=args.limit,
            days_filter=None if is_incremental else args.days,
            since_timestamp=last_run_timestamp if is_incremental else None
        )

        all_user_results[current_username] = results if results else []

        # Clean up old result files, keeping only the latest
        if args.check_initiators:
            SmuleSeleniumParser.cleanup_old_results(current_username)

    # Generate HTML email with all results
    if args.check_initiators:
        print(f"\n{'='*80}")
        print(f"GENERATING HTML EMAIL REPORT")
        print(f"{'='*80}\n")
        html_file = SmuleSeleniumParser.generate_html_email(all_user_results, timestamp, is_incremental=is_incremental)

        # Clean up old HTML email files, keeping only the latest
        import glob
        html_pattern = os.path.join('results', 'solo_recordings_email_*.html')
        html_files = glob.glob(html_pattern)
        if len(html_files) > 1:
            html_files.sort(key=os.path.getmtime, reverse=True)
            for old_html in html_files[1:]:
                try:
                    os.remove(old_html)
                    print(f"Removed old HTML report: {os.path.basename(old_html)}")
                except Exception as e:
                    print(f"Warning: Could not remove {old_html}: {e}")

        # Print summary
        total_recordings = sum(len(recordings) for recordings in all_user_results.values())
        users_with_recordings = sum(1 for recordings in all_user_results.values() if recordings)

        print(f"\n{'='*80}")
        print(f"FINAL SUMMARY")
        print(f"{'='*80}")
        print(f"Total users checked: {len(all_usernames)}")
        print(f"Users with solo recordings: {users_with_recordings}")
        print(f"{'New ' if is_incremental else 'Total '}solo recordings found: {total_recordings}")
        print(f"{'='*80}\n")

        # Send email if requested
        if args.send_email:
            print(f"{'='*80}")
            print(f"SENDING EMAIL")
            print(f"{'='*80}\n")
            SmuleSeleniumParser.send_email(html_file, config)
            print()

        # Update last run timestamp
        SmuleSeleniumParser.save_last_run_timestamp(current_run_timestamp)
        print(f"Saved run timestamp: {current_run_timestamp}\n")


if __name__ == '__main__':
    main()
