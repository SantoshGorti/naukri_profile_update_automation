
"""
Central configuration module for Naukri Profile Automation.

Responsibilities:
- Environment and credential configuration
- Browser configuration
- Logging and runtime directories
- Hourly scheduling configuration
- Process supervision and locking
- macOS wake scheduling configuration

IMPORTANT:
The scheduler must not impose a fixed execution timeout.
The hourly supervisor owns worker lifecycle and termination.
"""

import os
from pathlib import Path
from dotenv import load_dotenv


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).parent.resolve()

ENV_FILE = PROJECT_ROOT / ".env"

LOGS_DIR = PROJECT_ROOT / "logs"
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
CONFIG_DIR = PROJECT_ROOT / "config"
RUNTIME_DIR = PROJECT_ROOT / "runtime"

for directory in (
    LOGS_DIR,
    SCREENSHOTS_DIR,
    CONFIG_DIR,
    RUNTIME_DIR,
):
    directory.mkdir(parents=True, exist_ok=True)


# ============================================================
# ENVIRONMENT
# ============================================================

load_dotenv(dotenv_path=ENV_FILE, override=False)


def get_env_bool(name, default=False):
    """Read a boolean environment variable safely."""

    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in (
        "true",
        "1",
        "yes",
        "on",
    )


def get_env_int(name, default, minimum=None):
    """Read and validate an integer environment variable."""

    value = os.getenv(name)

    if value is None:
        return default

    try:
        result = int(value)
    except ValueError as exc:
        raise ValueError(
            f"Invalid integer value for {name}: {value}"
        ) from exc

    if minimum is not None and result < minimum:
        raise ValueError(
            f"{name} must be at least {minimum}"
        )

    return result


# ============================================================
# NAUKRI CREDENTIALS
# ============================================================

NAUKRI_EMAIL = os.getenv(
    "NAUKRI_EMAIL", ""
).strip()

NAUKRI_PASSWORD = os.getenv(
    "NAUKRI_PASSWORD", ""
).strip()


def validate_credentials():
    """
    Validate Naukri credentials before authentication.

    Credentials are deliberately not printed in logs.
    """

    if not NAUKRI_EMAIL or not NAUKRI_PASSWORD:
        raise ValueError(
            "NAUKRI_EMAIL and NAUKRI_PASSWORD "
            "must be configured in the .env file."
        )


# ============================================================
# NAUKRI URLS
# ============================================================

NAUKRI_HOME_URL = "https://www.naukri.com/"

NAUKRI_LOGIN_PAGE_URL = (
    "https://login.naukri.com/nLogin/Login.php"
)

NAUKRI_LOGGED_IN_HOMEPAGE = (
    "https://www.naukri.com/mnjuser/homepage"
)

NAUKRI_PROFILE_URL = (
    "https://www.naukri.com/mnjuser/profile"
)


# ============================================================
# BROWSER CONFIGURATION
# ============================================================

HEADLESS_MODE = get_env_bool(
    "HEADLESS_MODE", False
)

BROWSER_TIMEOUT = get_env_int(
    "BROWSER_TIMEOUT", 60, minimum=1
)

IMPLICIT_WAIT = 10

EXPLICIT_WAIT = 30


# ============================================================
# LOGGING CONFIGURATION
# ============================================================

LOG_LEVEL = os.getenv(
    "LOG_LEVEL", "INFO"
).upper()

LOG_FILE = LOGS_DIR / "naukri_automation.log"

EXECUTION_LOG_FILE = (
    LOGS_DIR / "execution_log.json"
)


# ============================================================
# HOURLY SCHEDULING CONFIGURATION
# ============================================================

# Execute at the beginning of every local clock hour.
SCHEDULE_INTERVAL_HOURS = 1

SCHEDULE_INTERVAL_MINUTES = 0

SCHEDULE_MINUTE = 0

# Scheduler/controller polling interval.
# This is not the execution interval.
SCHEDULER_POLL_SECONDS = 1

# Use the machine's configured local timezone.
SCHEDULER_TIMEZONE = "local"

# Do not introduce an HH:15 or other fixed execution deadline.
EXECUTION_DEADLINE_SECONDS = None

# A worker belongs to one hourly execution slot.
# The supervisor terminates the previous worker when
# the next hourly slot begins.


# ============================================================
# PROCESS SUPERVISION CONFIGURATION
# ============================================================

# Graceful termination period before forced termination.
WORKER_TERMINATE_GRACE_SECONDS = get_env_int(
    "WORKER_TERMINATE_GRACE_SECONDS",
    10,
    minimum=1,
)

# Time allowed for the supervisor to clean up its
# owned worker process group.
PROCESS_CLEANUP_TIMEOUT_SECONDS = get_env_int(
    "PROCESS_CLEANUP_TIMEOUT_SECONDS",
    15,
    minimum=1,
)

# Worker process startup allowance.
WORKER_STARTUP_GRACE_SECONDS = get_env_int(
    "WORKER_STARTUP_GRACE_SECONDS",
    30,
    minimum=1,
)


# ============================================================
# EXECUTION LOCK CONFIGURATION
# ============================================================

# Separate locks prevent the supervisor and worker
# from incorrectly blocking each other.

SUPERVISOR_LOCK_FILE = (
    RUNTIME_DIR / "supervisor.lock"
)

EXECUTION_LOCK_FILE = (
    RUNTIME_DIR / "execution.lock"
)

# Persistent state file.
# This must survive application restarts.
SCHEDULER_STATE_FILE = (
    RUNTIME_DIR / "scheduler_state.json"
)


# ============================================================
# MACOS POWER MANAGEMENT CONFIGURATION
# ============================================================

# The wake manager schedules the Mac to wake shortly
# before the next hourly execution.

WAKE_MANAGEMENT_ENABLED = get_env_bool(
    "WAKE_MANAGEMENT_ENABLED", True
)

# Wake two minutes before the hourly execution.
WAKE_LEAD_MINUTES = get_env_int(
    "WAKE_LEAD_MINUTES",
    2,
    minimum=1,
)

# Maintain a rolling window of future wake events.
WAKE_LOOKAHEAD_HOURS = get_env_int(
    "WAKE_LOOKAHEAD_HOURS",
    24,
    minimum=1,
)

# Never assume the user-session LaunchAgent can
# independently schedule privileged power events.
# Wake-event registration will be handled by the
# dedicated macOS power-management component.


# ============================================================
# RETRY CONFIGURATION
# ============================================================

MAX_RETRIES = get_env_int(
    "MAX_RETRIES", 3, minimum=1
)

RETRY_DELAY_SECONDS = get_env_int(
    "RETRY_DELAY_SECONDS", 5, minimum=1
)


# ============================================================
# ELEMENT LOCATORS
# ============================================================

LOCATORS = {

    # Homepage login button
    "login_button_homepage": (
        "id",
        "login_Layer",
    ),

    # Login page
    "login_email_field": (
        "xpath",
        "//input[contains(@placeholder, 'Email') "
        "or @name='usernameField' "
        "or @id='usernameField']",
    ),

    "login_password_field": (
        "xpath",
        "//input[@type='password' "
        "and @placeholder='Enter your password']",
    ),

    "login_button": (
        "xpath",
        "//button[contains(text(), 'Login') "
        "or contains(@class, 'loginButton') "
        "or @type='submit']",
    ),

    # Resume headline
    "edit_headline_button": (
        "xpath",
        "//span[@aria-label='Edit Resume headline']",
    ),

    "resume_headline_textarea": (
        "id",
        "FIELD_GPT_TEXTAREA_EDIT",
    ),

    "resume_headline_field": (
        "id",
        "FIELD_GPT_TEXTAREA_EDIT",
    ),

    # Save operation
    "save_button": (
        "xpath",
        "//button[@aria-label='Save' and contains(@class, 'btn-dark-ot')]",
    ),

    "cancel_button": (
        "xpath",
        "//button[@class='cancel-btn'] "
        "| //a[@class='cancel-btn']",
    ),

    # Verification
    "success_message": (
        "xpath",
        "//div[contains(@class, 'successMessage')]",
    ),

    "error_message": (
        "xpath",
        "//div[contains(@class, 'errorMessage')]",
    ),
}


# ============================================================
# CONFIGURATION VALIDATION
# ============================================================

def validate_configuration():
    """
    Validate non-secret configuration before starting
    the scheduler or worker.
    """

    if SCHEDULE_INTERVAL_HOURS != 1:
        raise ValueError(
            "Only hourly scheduling is currently supported."
        )

    if SCHEDULE_MINUTE != 0:
        raise ValueError(
            "Hourly execution must start at minute 00."
        )

    if not PROJECT_ROOT.exists():
        raise RuntimeError(
            f"Project directory does not exist: {PROJECT_ROOT}"
        )

    if not RUNTIME_DIR.exists():
        raise RuntimeError(
            f"Runtime directory does not exist: {RUNTIME_DIR}"
        )


# ============================================================
# CONFIGURATION SUMMARY
# ============================================================

print("\nConfiguration loaded successfully")

print(f"  Project directory: {PROJECT_ROOT}")
print(f"  Logs directory: {LOGS_DIR}")
print(f"  Runtime directory: {RUNTIME_DIR}")
print(f"  Headless mode: {HEADLESS_MODE}")
print(f"  Browser timeout: {BROWSER_TIMEOUT}s")
print("  Scheduling: Hourly at HH:00")
print("  Execution deadline: Disabled")
print(
    f"  Wake management: {WAKE_MANAGEMENT_ENABLED}"
)

print()
