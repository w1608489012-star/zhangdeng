"""V04: SQLite write-ahead *application audit* study, disposable POSIX roots only.

Research-only module. It DOES NOT provide an atomic transaction spanning SQLite
and the filesystem, Windows/NTFS safety, a production permission system, or an
undo mechanism. The event ordering is intentionally conservative: record
'started' durably before attempting a side-effect. If execution crashes before
recording the outcome, a new process must treat it as UNKNOWN and must not
blindly retry the command.

Unlike a real file executor, this class DOES NOT perform file operations. It
records only test-owned single-component synthetic names and is hard-scoped to
an auto-created, marker-protected TemporaryDirectory.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator
import hashlib
import json
import os
import secrets
import sqlite3
import stat
import tempfile
import time
import uuid

from tools.sandbox_file_spike import DisposableFileSandbox

MARKER = '.zhangdeng-v04-disposable-marker'
PREFIX = 'zhangdeng-v2-v04-disposable-'
DB_NAME = '.v04_test_audit.sqlite3'
SCHEMA_VERSION = 1


class JournalViolation(ValueError):
    pass


@contextmanager
def owned_test_root() -> Iterator[tuple[Path, str]]:
    """Only permitted root factory: random temporary directory + secret marker."""
    if os.name != 'posix':
        raise RuntimeError('V04 filesystem/journal crash experiments are POSIX-only')
    with tempfile.TemporaryDirectory(prefix=PREFIX) as tmp:
        root = Path(tmp)
        secret = secrets.token_hex(24)
        p = root / MARKER
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            f.write(secret)
            f.flush()
            os.fsync(f.fileno())
        yield root, secret


def _validate_owned_root(root: Path, secret: str) -> Path:
    if os.name != 'posix' or not isinstance(secret, str) or len(secret) != 48:
        raise JournalViolation('Unsupported platform or invalid disposable-root token')
    root = Path(root)
    tmp = Path(tempfile.gettempdir()).resolve()
    if (not root.is_absolute() or root.parent != tmp or not root.name.startswith(PREFIX)
            or root.is_symlink()):
        raise JournalViolation('Root must be a freshly created test-owned temp directory')
    rs = root.lstat()
    if not stat.S_ISDIR(rs.st_mode):
        raise JournalViolation('Root is not an ordinary directory')
    marker = root / MARKER
    ms = marker.lstat()
    if not stat.S_ISREG(ms.st_mode) or ms.st_nlink != 1:
        raise JournalViolation('Invalid marker type')
    if marker.read_text(encoding='ascii') != secret:
        raise JournalViolation('Disposable-root marker mismatch')
    return root


def _safe_name(name: str) -> str:
    return DisposableFileSandbox._name(name)


@dataclass(frozen=True)
class PlanIdentity:
    plan_id: str
    digest: str


class DurableLabJournal:
    """Single-authority test ledger. All API methods use SQLite transactions."""
    def __init__(self, root: Path, secret: str):
        self.root = _validate_owned_root(root, secret)
        self.db_path = self.root / DB_NAME
        self._conn = sqlite3.connect(self.db_path, timeout=5.0)
        self._conn.execute('PRAGMA foreign_keys=ON')
        self._conn.execute('PRAGMA synchronous=FULL')
        self._conn.execute('PRAGMA journal_mode=DELETE')
        self._initialize()

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @contextmanager
    def _write_tx(self):
        """Acquire the SQLite writer slot before inspecting mutable state."""
        self._conn.execute('BEGIN IMMEDIATE')
        try:
            yield
        except BaseException:
            self._conn.rollback()
            raise
        else:
            self._conn.commit()

    def _initialize(self):
        with self._conn:
            self._conn.executescript('''
                CREATE TABLE IF NOT EXISTS schema_meta (
                    version INTEGER NOT NULL CHECK(version = 1));
                CREATE TABLE IF NOT EXISTS plans (
                    plan_id TEXT PRIMARY KEY, digest TEXT NOT NULL,
                    phase TEXT NOT NULL, created_ns INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS items (
                    plan_id TEXT NOT NULL REFERENCES plans(plan_id),
                    item_index INTEGER NOT NULL, source_name TEXT NOT NULL,
                    destination_name TEXT NOT NULL, status TEXT NOT NULL,
                    PRIMARY KEY(plan_id,item_index));
                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plan_id TEXT NOT NULL REFERENCES plans(plan_id),
                    item_index INTEGER, event TEXT NOT NULL,
                    committed_ns INTEGER NOT NULL);
            ''')
            row = self._conn.execute('SELECT version FROM schema_meta').fetchone()
            if row is None:
                self._conn.execute('INSERT INTO schema_meta(version) VALUES (?)',(SCHEMA_VERSION,))
            elif row[0] != SCHEMA_VERSION:
                raise JournalViolation('Unrecognized test ledger schema')

    def _event(self, plan_id: str, name: str, index=None):
        self._conn.execute('INSERT INTO events(plan_id,item_index,event,committed_ns) VALUES (?,?,?,?)',
                           (plan_id,index,name,time.time_ns()))

    def _phase(self, plan_id: str) -> str:
        row=self._conn.execute('SELECT phase FROM plans WHERE plan_id=?',(plan_id,)).fetchone()
        if row is None:
            raise JournalViolation('Unknown plan')
        return row[0]

    def create_plan(self, files: list[tuple[str,str]]) -> PlanIdentity:
        if not 1 <= len(files) <= 100:
            raise JournalViolation('Expected 1..100 sample items')
        valid = [(_safe_name(a), _safe_name(b)) for a,b in files]
        all_names = [n for pair in valid for n in pair]
        if (any(a.casefold()==b.casefold() for a,b in valid)
            or len(set(a.casefold() for a,b in valid)) != len(valid)
            or len(set(b.casefold() for a,b in valid)) != len(valid)
            or len(set(n.casefold() for n in all_names)) != len(all_names)):
            raise JournalViolation('Unsafe, duplicate or colliding synthetic names')
        payload=json.dumps(valid,ensure_ascii=False,separators=(',',':'))
        digest=hashlib.sha256(payload.encode('utf-8')).hexdigest()
        pid=uuid.uuid4().hex
        with self._write_tx():
            self._conn.execute('INSERT INTO plans VALUES (?,?,?,?)',(pid,digest,'previewed',time.time_ns()))
            self._conn.executemany('INSERT INTO items VALUES (?,?,?,?,?)',
                [(pid,i,src,dst,'pending') for i,(src,dst) in enumerate(valid)])
            self._event(pid,'preview_created')
        return PlanIdentity(pid,digest)

    def approve(self, plan: PlanIdentity):
        with self._write_tx():
            if self._phase(plan.plan_id) != 'previewed':
                raise JournalViolation('Approval requires a previewed plan')
            row=self._conn.execute('SELECT digest FROM plans WHERE plan_id=?',(plan.plan_id,)).fetchone()
            if not row or row[0] != plan.digest:
                raise JournalViolation('Plan digest mismatch')
            self._conn.execute('UPDATE plans SET phase=? WHERE plan_id=?',('approved',plan.plan_id))
            self._event(plan.plan_id,'approved')

    def start_run(self, plan_id: str):
        with self._write_tx():
            if self._phase(plan_id)!='approved':
                raise JournalViolation('Run requires one-time approved plan')
            self._conn.execute('UPDATE plans SET phase=? WHERE plan_id=?',('running',plan_id))
            self._event(plan_id,'run_started')

    def start_item(self, plan_id: str, item_index: int):
        """MUST durably commit before attempting any external file side effect."""
        with self._write_tx():
            if self._phase(plan_id) != 'running':
                raise JournalViolation('Cannot start item unless run is active')
            row=self._conn.execute('SELECT status FROM items WHERE plan_id=? AND item_index=?',
                                   (plan_id,item_index)).fetchone()
            if row is None or row[0] != 'pending':
                raise JournalViolation('Item already started, missing or terminal')
            earlier=self._conn.execute('SELECT count(*) FROM items WHERE plan_id=? AND item_index<? '
                                       'AND status IN (?,?)', (plan_id,item_index,'pending','started')).fetchone()[0]
            if earlier:
                raise JournalViolation('Prior items have not been resolved')
            self._conn.execute('UPDATE items SET status=? WHERE plan_id=? AND item_index=?',
                               ('started',plan_id,item_index))
            self._event(plan_id,'item_started',item_index)

    def finish_item(self, plan_id: str, item_index: int, outcome: str):
        if outcome not in {'succeeded','failed','unknown'}:
            raise JournalViolation('Unsupported terminal outcome')
        with self._write_tx():
            row=self._conn.execute('SELECT status FROM items WHERE plan_id=? AND item_index=?',
                                   (plan_id,item_index)).fetchone()
            if self._phase(plan_id) not in {'running','cancel_requested'} or row is None or row[0]!='started':
                raise JournalViolation('Item was not started or is already terminal')
            self._conn.execute('UPDATE items SET status=? WHERE plan_id=? AND item_index=?',
                               (outcome,plan_id,item_index))
            self._event(plan_id,'item_'+outcome,item_index)
            if outcome == 'unknown':
                # A side-effect with unknown result forbids starting subsequent work.
                self._conn.execute('UPDATE plans SET phase=? WHERE plan_id=?',
                                   ('stopping_unknown',plan_id))
                self._event(plan_id,'stop_on_unknown')

    def request_cancel(self, plan_id: str):
        with self._write_tx():
            if self._phase(plan_id) != 'running':
                raise JournalViolation('Cancellation allowed only during running')
            self._conn.execute('UPDATE plans SET phase=? WHERE plan_id=?',('cancel_requested',plan_id))
            self._event(plan_id,'cancel_requested')

    def finalize(self, plan_id: str):
        """Terminalizes the run; no implicit retry or undo."""
        with self._write_tx():
            phase = self._phase(plan_id)
            if phase not in {'running','cancel_requested','stopping_unknown'}:
                raise JournalViolation('Not a running or cancelling plan')
            statuses = [x[0] for x in self._conn.execute(
                'SELECT status FROM items WHERE plan_id=? ORDER BY item_index',(plan_id,))]
            if 'started' in statuses or (phase=='running' and 'pending' in statuses):
                raise JournalViolation('Unresolved items prevent finalization')
            if phase in {'cancel_requested','stopping_unknown'}:
                self._conn.execute('UPDATE items SET status=? WHERE plan_id=? AND status=?',
                                   ('not_attempted',plan_id,'pending'))
                statuses = [x[0] for x in self._conn.execute(
                    'SELECT status FROM items WHERE plan_id=? ORDER BY item_index',(plan_id,))]
            new_phase = self._classify(statuses)
            self._conn.execute('UPDATE plans SET phase=? WHERE plan_id=?',(new_phase,plan_id))
            self._event(plan_id,'run_finalized')
            return new_phase

    @staticmethod
    def _classify(statuses: list[str], *, on_recovery: bool = False) -> str:
        if 'unknown' in statuses:
            return 'needs_manual_intervention'
        if on_recovery and 'not_attempted' in statuses:
            return 'interrupted'
        if 'not_attempted' in statuses:
            return 'cancelled'
        if 'failed' in statuses:
            return 'partial_failure'
        return 'completed'

    def reconcile_interrupted(self, plan_id: str) -> str:
        """On restart conservatively mark unresolved side effects unknown.

        Started items can be 'no effect' or 'completed'; guessing is forbidden.
        Previously terminal items keep their exact persisted status.
        Only the *journal* changes; NO filesystem command is executed.
        """
        with self._write_tx():
            phase=self._phase(plan_id)
            if phase in {'completed','partial_failure','cancelled','interrupted','needs_manual_intervention'}:
                return phase
            self._conn.execute('UPDATE items SET status=? WHERE plan_id=? AND status=?',
                               ('unknown',plan_id,'started'))
            self._conn.execute('UPDATE items SET status=? WHERE plan_id=? AND status=?',
                               ('not_attempted',plan_id,'pending'))
            states=[s[0] for s in self._conn.execute('SELECT status FROM items WHERE plan_id=? ORDER BY item_index',(plan_id,))]
            new_phase = self._classify(states, on_recovery=True)
            self._conn.execute('UPDATE plans SET phase=? WHERE plan_id=?',(new_phase,plan_id))
            self._event(plan_id,'recovered_without_replay')
            return new_phase

    def snapshot(self, plan_id: str) -> dict:
        phase=self._phase(plan_id)
        items=[dict(index=i,source=src,target=dst,status=st) for i,src,dst,st in
               self._conn.execute('SELECT item_index,source_name,destination_name,status '
                                  'FROM items WHERE plan_id=? ORDER BY item_index',(plan_id,))]
        events=[dict(event=evt,item_index=idx) for evt,idx in
                self._conn.execute('SELECT event,item_index FROM events WHERE plan_id=? ORDER BY event_id',(plan_id,))]
        return {'phase':phase,'items':items,'events':events}

    def integrity_check(self) -> str:
        return self._conn.execute('PRAGMA integrity_check').fetchone()[0]
