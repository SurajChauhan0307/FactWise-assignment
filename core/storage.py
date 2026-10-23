"""Local file storage.

A tiny JSON document store: every collection is one file in ``db/`` holding
``{"seq": <next-id-seed>, "records": {"<id>": {...}}}``.

Design notes:
* Reads are served from an in-memory copy so lookups are O(1) and no
  deserialisation happens per request (runtime performance).
* Every mutation is flushed to disk atomically (temp file + ``os.replace``),
  so a crash can never leave a half written file.
* ``unique_keys`` lets a collection declare uniqueness constraints that are
  enforced inside the same critical section as the write.
* A lock guards read-modify-write cycles; services keep their
  validate-then-mutate discipline so an exception never leaves a record
  half updated.
"""

import json
import os
import threading
from pathlib import Path

from core.exceptions import ConflictError

__all__ = ["JsonStore"]


class JsonStore:
    def __init__(self, path, unique_keys=()):
        """
        :param path: file backing this collection (``.../db/<name>.json``)
        :param unique_keys: iterable of ``(field_name, key_fn)`` pairs.
            ``key_fn(record)`` returns the value that must be unique across
            the collection (single field or composite tuple).
        """
        self._path = Path(path)
        self._unique_keys = tuple(unique_keys)
        self._lock = threading.RLock()
        self._records = {}
        self._seq = 0
        self._indexes = {}
        self._load()

    # ------------------------------------------------------------------ io

    def _load(self):
        payload = {}
        if self._path.exists():
            with open(self._path, "r", encoding="utf-8") as handle:
                payload = json.load(handle) or {}
        self._seq = int(payload.get("seq", 0))
        self._records = payload.get("records", {}) or {}
        self._rebuild_indexes()

    def _rebuild_indexes(self):
        self._indexes = {name: {} for name, _ in self._unique_keys}
        for record_id, record in self._records.items():
            self._index_record(record_id, record)

    def _index_record(self, record_id, record):
        for name, key_fn in self._unique_keys:
            self._indexes[name][key_fn(record)] = record_id

    def _unindex_record(self, record):
        for name, key_fn in self._unique_keys:
            self._indexes[name].pop(key_fn(record), None)

    def _persist(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.parent / (self._path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"seq": self._seq, "records": self._records}, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self._path)

    # ------------------------------------------------------------ lookups

    def get(self, record_id):
        return self._records.get(record_id)

    def exists(self, record_id) -> bool:
        return record_id in self._records

    def all(self):
        """All records ordered by their numeric id."""
        def sort_key(record_id):
            return (0, int(record_id)) if record_id.isdigit() else (1, record_id)
        return [self._records[rid] for rid in sorted(self._records, key=sort_key)]

    def count(self) -> int:
        return len(self._records)

    def find_unique(self, field: str, key):
        """Return the record holding ``key`` for the named unique index."""
        record_id = self._indexes.get(field, {}).get(key)
        return self._records.get(record_id) if record_id else None

    def id_for_unique(self, field: str, key):
        return self._indexes.get(field, {}).get(key)

    # ----------------------------------------------------------- mutation

    def _check_unique(self, record, exclude_id=None):
        for name, key_fn in self._unique_keys:
            key = key_fn(record)
            owner = self._indexes[name].get(key)
            if owner is not None and owner != exclude_id:
                raise ConflictError(f"duplicate value for unique key '{name}': {key!r}")

    def insert(self, record) -> str:
        """Assign a fresh id, enforce uniqueness, persist, return the id."""
        with self._lock:
            self._seq += 1
            record_id = str(self._seq)
            record = dict(record, id=record_id)
            self._check_unique(record)
            self._records[record_id] = record
            self._index_record(record_id, record)
            self._persist()
            return record_id

    def replace(self, record_id, record):
        """Persist a (validated) updated copy of an existing record."""
        with self._lock:
            self._check_unique(record, exclude_id=record_id)
            old = self._records[record_id]
            self._unindex_record(old)
            record = dict(record, id=record_id)
            self._records[record_id] = record
            self._index_record(record_id, record)
            self._persist()

    def delete(self, record_id):
        with self._lock:
            old = self._records.pop(record_id, None)
            if old is None:
                return
            self._unindex_record(old)
            self._persist()
