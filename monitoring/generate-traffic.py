#!/usr/bin/env python3

"""
Concurrent HTTP stress tester for the Polls application.

Features:
- Multiple concurrent workers
- Random HTTP requests
- Valid and invalid voting
- 404 requests
- Configurable test duration
- Configurable request delays
- Live HTTP status statistics
- HTTP 5xx error rate monitoring
"""

import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from concurrent.futures import ThreadPoolExecutor


# ==================================================
# CONFIGURATION
# ==================================================

def parse_arguments():

    parser = argparse.ArgumentParser(
        description="Concurrent HTTP stress tester for Polls"
    )

    parser.add_argument(
        "--app-url",
        default="http://wuda.local",
        help="Application URL",
    )

    parser.add_argument(
        "--duration",
        type=int,
        default=300,
        help="Test duration in seconds (default: 300)",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=10,
        help="Number of concurrent workers (default: 10)",
    )

    parser.add_argument(
        "--min-delay",
        type=float,
        default=0.1,
        help="Minimum delay between requests per worker",
    )

    parser.add_argument(
        "--max-delay",
        type=float,
        default=0.5,
        help="Maximum delay between requests per worker",
    )

    parser.add_argument(
        "--stats-interval",
        type=int,
        default=5,
        help="Statistics refresh interval in seconds",
    )

    args = parser.parse_args()

    if args.duration < 1:
        parser.error("--duration must be at least 1")

    if not 1 <= args.workers <= 100:
        parser.error("--workers must be between 1 and 100")

    if args.min_delay < 0 or args.max_delay < args.min_delay:
        parser.error("Invalid delay range")

    if args.stats_interval < 1:
        parser.error("--stats-interval must be at least 1")

    return args


# ==================================================
# GLOBAL STATISTICS
# ==================================================

stats = {
    "requests": 0,
    "responses": 0,
    "2xx": 0,
    "3xx": 0,
    "4xx": 0,
    "5xx": 0,
    "transport_errors": 0,
    "setup_errors": 0,
}

stats_lock = threading.Lock()


def update_stats(category):

    with stats_lock:
        stats[category] += 1


def print_statistics():

    with stats_lock:
        current = stats.copy()

    responses = current["responses"]

    error_rate = (
        current["5xx"] / responses * 100
        if responses else 0
    )

    print("\n" + "=" * 45)
    print("LIVE STRESS TEST STATISTICS")
    print("=" * 45)

    print(f"Total requests:       {current['requests']}")
    print(f"HTTP responses:       {responses}")

    print(f"HTTP 2xx:             {current['2xx']}")
    print(f"HTTP 3xx:             {current['3xx']}")
    print(f"HTTP 4xx:             {current['4xx']}")
    print(f"HTTP 5xx:             {current['5xx']}")

    print(f"Transport errors:     {current['transport_errors']}")

    print(f"HTTP 5xx error rate:  {error_rate:.2f}%")

    print("=" * 45)


# ==================================================
# HTTP CLIENT
# ==================================================

def run_curl(curl_path, *arguments):

    result = subprocess.run(
        [
            curl_path,
            "-sS",
            "--max-time", "15",
            *arguments,
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip() or "curl request failed"
        )

    return result.stdout


def get_page(curl_path, url, *arguments):

    response = run_curl(
        curl_path,
        *arguments,
        "-w",
        "\n%{http_code}",
        url,
    )

    content, status = response.rsplit("\n", 1)

    return content, status


def get_status(curl_path, url, *arguments):

    return run_curl(
        curl_path,
        *arguments,
        "-o",
        os.devnull,
        "-w",
        "%{http_code}",
        url,
    )


# ==================================================
# PREPARE POLL SESSION
# ==================================================

def prepare_poll(curl_path, app_url, cookie_file):

    list_url = f"{app_url}/polls/"

    page, status = get_page(
        curl_path,
        list_url,
        "-c", cookie_file,
    )

    if status != "200":
        raise RuntimeError(
            f"Cannot open polls list: HTTP {status}"
        )

    match = re.search(
        r'href="/polls/(\d+)/"',
        page,
    )

    if not match:
        raise RuntimeError("No published poll found")

    question_id = match.group(1)

    question_url = f"{app_url}/polls/{question_id}/"

    page, status = get_page(
        curl_path,
        question_url,
        "-b", cookie_file,
        "-c", cookie_file,
    )

    if status != "200":
        raise RuntimeError(
            f"Cannot open question: HTTP {status}"
        )

    csrf = re.search(
        r'name="csrfmiddlewaretoken"\s+value="([^"]+)"',
        page,
    )

    choice = re.search(
        r'name="choice"[^>]*value="(\d+)"',
        page,
    )

    if not csrf or not choice:
        raise RuntimeError(
            "Cannot find CSRF token or answer choice"
        )

    return {
        "list_url": list_url,
        "question_url": question_url,
        "vote_url": f"{app_url}/polls/{question_id}/vote/",
        "csrf": csrf.group(1),
        "choice": choice.group(1),
    }


# ==================================================
# HTTP REQUEST TYPES
# ==================================================

def request_poll_list(curl_path, poll):

    return get_status(
        curl_path,
        poll["list_url"],
    )


def submit_valid_vote(curl_path, poll, cookie_file):

    return get_status(
        curl_path,
        poll["vote_url"],
        "-b", cookie_file,
        "-c", cookie_file,
        "-e", poll["question_url"],
        "--data-urlencode",
        f"csrfmiddlewaretoken={poll['csrf']}",
        "--data-urlencode",
        f"choice={poll['choice']}",
    )


def submit_invalid_vote(curl_path, poll, cookie_file):

    return get_status(
        curl_path,
        poll["vote_url"],
        "-b", cookie_file,
        "-c", cookie_file,
        "-e", poll["question_url"],
        "--data-urlencode",
        f"csrfmiddlewaretoken={poll['csrf']}",
    )


def request_missing_page(curl_path, app_url):

    return get_status(
        curl_path,
        f"{app_url}/this-url-does-not-exist/",
    )


# ==================================================
# RECORD HTTP RESPONSE
# ==================================================

def record_response(status):

    update_stats("responses")

    status_code = int(status)

    if 200 <= status_code < 300:
        update_stats("2xx")

    elif 300 <= status_code < 400:
        update_stats("3xx")

    elif 400 <= status_code < 500:
        update_stats("4xx")

    elif 500 <= status_code < 600:
        update_stats("5xx")


# ==================================================
# WORKER
# ==================================================

def worker(worker_id, curl_path, app_url, end_time,
           min_delay, max_delay):

    cookie_file = tempfile.NamedTemporaryFile(delete=False)
    cookie_file.close()

    try:

        # Every worker gets its own session and cookies.
        poll = prepare_poll(
            curl_path,
            app_url,
            cookie_file.name,
        )

        actions = [
            lambda: request_poll_list(curl_path, poll),
            lambda: submit_valid_vote(
                curl_path, poll, cookie_file.name
            ),
            lambda: submit_invalid_vote(
                curl_path, poll, cookie_file.name
            ),
            lambda: request_missing_page(curl_path, app_url),
        ]

        print(f"Worker {worker_id} started")

        while time.monotonic() < end_time:

            action = random.choice(actions)

            update_stats("requests")

            try:

                status = action()

                record_response(status)

            except Exception:
                update_stats("transport_errors")

            # Random delay before next request.
            delay = random.uniform(min_delay, max_delay)

            remaining = end_time - time.monotonic()

            if remaining > 0:
                time.sleep(min(delay, remaining))

        print(f"Worker {worker_id} finished")

    except Exception as error:

        update_stats("setup_errors")
        print(f"Worker {worker_id} setup failed: {error}")

    finally:

        os.unlink(cookie_file.name)


# ==================================================
# MAIN STRESS TEST
# ==================================================

def main():

    args = parse_arguments()

    app_url = args.app_url.rstrip("/")

    curl_path = shutil.which("curl")

    if not curl_path:
        raise RuntimeError("curl is not installed")

    print("\nStarting Polls stress test")
    print("-" * 40)

    print(f"Application: {app_url}")
    print(f"Duration:    {args.duration}s")
    print(f"Workers:     {args.workers}")
    print(f"Delay:       {args.min_delay}-{args.max_delay}s")

    print("-" * 40)

    start_time = time.monotonic()
    end_time = start_time + args.duration

    # Start concurrent workers.
    with ThreadPoolExecutor(
        max_workers=args.workers
    ) as executor:

        futures = [
            executor.submit(
                worker,
                worker_id,
                curl_path,
                app_url,
                end_time,
                args.min_delay,
                args.max_delay,
            )
            for worker_id in range(1, args.workers + 1)
        ]

        # Display live statistics.
        while time.monotonic() < end_time:

            time.sleep(
                min(
                    args.stats_interval,
                    max(0, end_time - time.monotonic()),
                )
            )

            print_statistics()

    # Final statistics.
    print("\nSTRESS TEST FINISHED")

    print_statistics()


# ==================================================
# ENTRY POINT
# ==================================================

if __name__ == "__main__":

    try:
        main()

    except (OSError, RuntimeError) as error:

        print(f"\nError: {error}", file=sys.stderr)
        sys.exit(1)