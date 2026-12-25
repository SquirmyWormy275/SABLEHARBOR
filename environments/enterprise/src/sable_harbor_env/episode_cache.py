"""Bounded, thread-safe in-memory LRU cache for active HTTP runtime episodes.

Eliminates O(T^2) full-trace replay on every HTTP step while preserving exact
SQLite persistence and replay verification on termination, export, or reload.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any


class ActiveEpisodeCache:
    """Thread-safe LRU cache keyed by ``(namespace, episode_id)``."""

    def __init__(self, max_entries: int = 256):
        if max_entries < 1:
            raise ValueError("max_entries must be >= 1")
        self.max_entries = max_entries
        self._lock = threading.RLock()
        self._entries: OrderedDict[tuple[str, str], tuple[str, Any]] = OrderedDict()

    def get(self, namespace: str, episode_id: str, expected_head: str | None = None) -> Any | None:
        key = (namespace, episode_id)
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            head, instance = item
            if expected_head is not None and head != expected_head:
                self._entries.pop(key, None)
                return None
            self._entries.move_to_end(key)
            return instance

    def put(self, namespace: str, episode_id: str, head: str, instance: Any) -> None:
        key = (namespace, episode_id)
        with self._lock:
            self._entries[key] = (head, instance)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def invalidate(self, namespace: str, episode_id: str) -> None:
        with self._lock:
            self._entries.pop((namespace, episode_id), None)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
