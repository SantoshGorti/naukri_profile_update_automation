
"""
Headline rotation and hourly scheduling utilities.

Responsibilities:
- Load and rotate Naukri resume headlines.
- Avoid selecting the headline used in the previous execution.
- Calculate hourly execution slots at HH:00.
- Calculate the next hourly boundary.

The supervisor is responsible for starting, monitoring, and terminating
worker processes. This module does not run workers itself.
"""

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from config import PROJECT_ROOT
from logger import get_logger
from logger import ExecutionLogger


logger = get_logger(__name__)


class HeadlineRotator:
    """Loads headlines and selects the next headline to use."""

    def __init__(self, headlines_file: Optional[Path] = None):
        self.headlines_file = (
            Path(headlines_file)
            if headlines_file
            else PROJECT_ROOT / "headlines.json"
        )

        self.headlines: List[str] = []
        self._load_headlines()

    def _load_headlines(self) -> None:
        """Load and validate headlines from the JSON file."""
        try:
            if not self.headlines_file.exists():
                logger.error(
                    "Headlines file not found: %s",
                    self.headlines_file,
                )
                self.headlines = []
                return

            with self.headlines_file.open("r", encoding="utf-8") as file:
                data = json.load(file)

            # Support multiple JSON formats
            if isinstance(data, dict):
                # Try different keys: "headlines", "variations", etc.
                data = data.get("variations") or data.get("headlines") or []
                
                # If data is now a list of dicts, extract headline strings
                if data and isinstance(data[0], dict):
                    data = [item.get("headline", "") for item in data]

            if not isinstance(data, list):
                raise ValueError(
                    "headlines.json must contain a list of headlines "
                    "or an object with a 'headlines' or 'variations' list."
                )

            cleaned_headlines = []

            for headline in data:
                if isinstance(headline, str):
                    headline = headline.strip()

                    if headline and headline not in cleaned_headlines:
                        cleaned_headlines.append(headline)

            self.headlines = cleaned_headlines

            logger.info(
                "Loaded %d unique headlines from %s",
                len(self.headlines),
                self.headlines_file,
            )

            if not self.headlines:
                logger.warning("No valid headlines were found.")

        except (OSError, json.JSONDecodeError, ValueError):
            logger.exception(
                "Failed to load headlines from %s",
                self.headlines_file,
            )
            self.headlines = []

    def get_next_headline(self) -> Optional[str]:
        """
        Select a random headline while avoiding the last used headline.

        Returns:
            Selected headline, or None if no valid headlines exist.
        """
        if not self.headlines:
            logger.error("Cannot select a headline: headline list is empty.")
            return None

        if len(self.headlines) == 1:
            logger.warning(
                "Only one headline is configured. Reusing it."
            )
            return self.headlines[0]

        try:
            last_used = ExecutionLogger().get_last_used_headline()
        except Exception:
            logger.exception(
                "Could not retrieve the previously used headline."
            )
            last_used = None

        available_headlines = [
            headline
            for headline in self.headlines
            if headline != last_used
        ]

        if not available_headlines:
            available_headlines = self.headlines

        selected_headline = random.choice(available_headlines)

        logger.info("Selected next resume headline.")

        return selected_headline

    def get_all_headlines(self) -> List[str]:
        """Return a copy of all currently loaded headlines."""
        return self.headlines.copy()

    def reload_headlines(self) -> None:
        """Reload headlines from the configured JSON file."""
        logger.info("Reloading headlines.")
        self._load_headlines()


class ExecutionScheduler:
    """
    Hourly scheduling utilities.

    The target execution boundary is every hour at HH:00.

    This class deliberately does not execute jobs synchronously.
    Worker lifecycle management belongs to the supervisor.
    """

    def __init__(self):
        self.headline_rotator = HeadlineRotator()

    def get_next_headline(self) -> Optional[str]:
        """Maintain compatibility with existing main.py calls."""
        return self.headline_rotator.get_next_headline()

    def get_current_slot(
        self,
        now: Optional[datetime] = None,
    ) -> datetime:
        """
        Return the beginning of the current hourly slot.

        Example:
            2026-12-06 21:42:15 -> 2026-12-06 21:00:00
        """
        now = now or datetime.now()

        return now.replace(
            minute=0,
            second=0,
            microsecond=0,
        )

    def get_next_slot(
        self,
        after: Optional[datetime] = None,
    ) -> datetime:
        """
        Return the next HH:00 boundary.

        Example:
            21:42 -> 22:00
            21:00 -> 22:00
        """
        reference_time = after or datetime.now()
        current_slot = self.get_current_slot(reference_time)

        return current_slot + timedelta(hours=1)

    def get_slot_key(
        self,
        slot: Optional[datetime] = None,
    ) -> str:
        """
        Return a unique identifier for an hourly execution slot.

        Example:
            2026-12-06-21
        """
        slot = slot or self.get_current_slot()

        return slot.strftime("%Y-%m-%d-%H")

    def seconds_until_next_slot(
        self,
        now: Optional[datetime] = None,
    ) -> float:
        """Calculate seconds remaining until the next HH:00 boundary."""
        reference_time = now or datetime.now()
        next_slot = self.get_next_slot(reference_time)

        return max(
            0.0,
            (next_slot - reference_time).total_seconds(),
        )

    def run_scheduler_with_deadline(self, *args, **kwargs):
        """
        Prevent accidental use of the old synchronous scheduler.

        The previous implementation executed jobs inside its polling loop.
        That design cannot safely replace a running worker at the next hour.
        """
        raise RuntimeError(
            "The synchronous scheduler has been removed. "
            "Use the hourly supervisor to manage worker processes."
        )
