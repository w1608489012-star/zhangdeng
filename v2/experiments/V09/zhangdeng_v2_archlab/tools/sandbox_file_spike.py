"""Disposable-file sandbox spike for Zhangdeng V2 architecture research.

NOT a production file engine. This module creates a fresh TemporaryDirectory and
can modify only single-level regular files inside that test-owned directory.
No V1 databases, configured directory paths, network paths, or user-selected paths.

POSIX implementation uses hard-link + unlink to make destination creation
no-clobber. This is NOT an atomic rename: interruption between those calls can
leave both names present, which must be reported as UNKNOWN, never auto-retried.
Windows/NTFS and race resistance are NOT validated by this module.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
import hashlib
import os
import stat
import tempfile
import uuid


class SandboxViolation(ValueError):
    """Name, path or file violates the disposable-root contract."""


class AuthorizationError(PermissionError):
    """No one-time approval bound to exactly this preview."""


@dataclass(frozen=True)
class FileIdentity:
    dev: int
    ino: int
    size: int
    mtime_ns: int


@dataclass(frozen=True)
class ProposedRename:
    source: str
    destination: str
    identity: FileIdentity


@dataclass(frozen=True)
class Preview:
    id: str
    items: tuple[ProposedRename, ...]
    digest: str


@dataclass(frozen=True)
class Permit:
    id: str
    plan_id: str
    digest: str


@dataclass(frozen=True)
class ItemOutcome:
    source: str
    destination: str
    status: Literal['succeeded', 'failed', 'unknown', 'not_attempted']
    reason: str


class DisposableFileSandbox:
    """Owns its unguessable, freshly created, disposable filesystem root."""
    def __init__(self) -> None:
        if os.name != 'posix':
            raise RuntimeError('This Linux/POSIX test spike is NOT a Windows file executor')
        self._temporary = tempfile.TemporaryDirectory(prefix='zhangdeng-v2-safe-lab-')
        self.root = Path(self._temporary.name)
        self._root_identity = (self.root.stat().st_dev, self.root.stat().st_ino)
        self._issued: dict[str, Preview] = {}
        self._permits: dict[str, Permit] = {}
        self._consumed: set[str] = set()
        self.audit: list[dict[str, object]] = []

    def __enter__(self) -> 'DisposableFileSandbox':
        return self

    def __exit__(self, *_) -> None:
        self._temporary.cleanup()

    @staticmethod
    def _name(name: str) -> str:
        if (not isinstance(name, str) or not name or name in {'.', '..'}
            or '/' in name or '\\' in name or '\x00' in name
            or name.endswith((' ', '.')) or len(name) > 200
            or any(ord(ch) < 32 for ch in name)
            or any(ch in ':*?"<>|' for ch in name)
            or name.partition('.')[0].upper() in {'CON','PRN','AUX','NUL',
                'COM1','COM2','COM3','COM4','COM5','COM6','COM7','COM8','COM9',
                'LPT1','LPT2','LPT3','LPT4','LPT5','LPT6','LPT7','LPT8','LPT9'}):
            raise SandboxViolation('Only safe single-component sample file names are allowed')
        return name

    def _within(self, name: str) -> Path:
        name = self._name(name)
        rs = self.root.lstat()
        if (rs.st_dev, rs.st_ino) != self._root_identity or not stat.S_ISDIR(rs.st_mode):
            raise SandboxViolation('Disposable root identity changed')
        return self.root / name

    @staticmethod
    def _identity(path: Path) -> FileIdentity:
        s = path.lstat()
        if not stat.S_ISREG(s.st_mode):
            raise SandboxViolation('Not a regular file; links and directories rejected')
        return FileIdentity(s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)

    def create_test_file(self, name: str, content: bytes = b'sample') -> Path:
        """Creates synthetic content. Never reads external files."""
        path = self._within(name)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        if hasattr(os,'O_NOFOLLOW'):
            flags |= os.O_NOFOLLOW
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
        return path

    def preview(self, names: list[str], prefix: str='ARCHIVE_') -> Preview:
        if not names or len(names)>100:
            raise SandboxViolation('Expected 1..100 synthetic files')
        if not isinstance(prefix,str) or not prefix or len(prefix)>40:
            raise SandboxViolation('Nonempty bounded prefix required')
        items=[]
        src_keys=set();dst_keys=set()
        for raw in names:
            name=self._name(raw)
            dst=self._name(prefix+name)
            sk=name.casefold(); dk=dst.casefold()
            if sk in src_keys or dk in dst_keys or dk==sk:
                raise SandboxViolation('Duplicate or no-op target')
            src_keys.add(sk);dst_keys.add(dk)
            path=self._within(name)
            try:
                identity=self._identity(path)
            except FileNotFoundError as e:
                raise SandboxViolation('Source is missing') from e
            # No-clobber rule includes case insensitive variants (Windows behavior).
            existing={p.name.casefold() for p in self.root.iterdir()}
            if dk in existing:
                raise SandboxViolation('Destination already exists')
            items.append(ProposedRename(name,dst,identity))
        if src_keys & dst_keys:
            raise SandboxViolation('A destination collides with another source')
        digest=hashlib.sha256(repr(items).encode('utf-8')).hexdigest()
        plan=Preview(uuid.uuid4().hex,tuple(items),digest)
        self._issued[plan.id]=plan
        self.audit.append({'event':'preview','plan_id':plan.id,'items':len(plan.items)})
        return plan

    def approve(self, plan: Preview) -> Permit:
        if self._issued.get(plan.id) is not plan:
            raise AuthorizationError('Unknown or forged preview')
        permit=Permit(uuid.uuid4().hex,plan.id,plan.digest)
        self._permits[permit.id]=permit
        self.audit.append({'event':'approved','plan_id':plan.id})
        return permit

    def execute(self, plan: Preview, permit: Permit, *, cancel_after: int|None=None,
                fault_after_link_index: int|None=None) -> list[ItemOutcome]:
        if (not isinstance(plan, Preview) or not isinstance(permit, Permit) or
            self._issued.get(plan.id) is not plan or
            self._permits.get(permit.id) is not permit or
            permit.plan_id != plan.id or permit.digest != plan.digest or
            plan.id in self._consumed):
            raise AuthorizationError('Plan/permit invalid, forged, stale or already consumed')
        # One-time consume BEFORE any side effect.
        self._consumed.add(plan.id)
        outcomes=[]
        stop_reason=''
        for i,item in enumerate(plan.items):
            if stop_reason:
                outcomes.append(ItemOutcome(item.source,item.destination,'not_attempted',stop_reason))
                continue
            if cancel_after is not None and i>=cancel_after:
                stop_reason='Cancelled at item boundary; already completed changes remain'
                outcomes.append(ItemOutcome(item.source,item.destination,'not_attempted',stop_reason))
                continue
            source=self._within(item.source)
            target=self._within(item.destination)
            linked = False
            try:
                if self._identity(source)!=item.identity:
                    raise SandboxViolation('Source changed after preview')
                # Re-check case-fold collisions, including same name with different case.
                if item.destination.casefold() in {p.name.casefold() for p in self.root.iterdir()}:
                    raise SandboxViolation('Destination conflict after preview')
                # In our disposable root only; hard link fails if the destination exists.
                os.link(source,target,follow_symlinks=False)
                linked = True
                if fault_after_link_index == i:
                    outcomes.append(ItemOutcome(item.source,item.destination,'unknown',
                                                'Injected post-link failure; source + target may both exist'))
                    stop_reason='Unknown outcome: do not retry'
                    continue
                os.unlink(source)
                if self._identity(target)!=item.identity:
                    raise SandboxViolation('Result identity differs after rename')
                outcomes.append(ItemOutcome(item.source,item.destination,'succeeded','Verified test-owned target'))
            except (OSError, SandboxViolation) as e:
                # A failure BEFORE our creation is definitely non-mutating.
                # Any failure AFTER our creation is ambiguous and must stop later work.
                if linked:
                    outcomes.append(ItemOutcome(item.source,item.destination,'unknown','Failure after link creation; manual review'))
                    stop_reason='Unknown outcome: do not retry'
                else:
                    outcomes.append(ItemOutcome(item.source,item.destination,'failed',str(e)))
        for o in outcomes:
            self.audit.append({'event':'outcome','source':o.source,'target':o.destination,'status':o.status})
        return outcomes
