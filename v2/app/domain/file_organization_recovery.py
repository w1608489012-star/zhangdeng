"""Explicit, metadata-only recovery reviews. Never issues file execution tickets."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import os
import secrets
import threading
import time
import uuid

from .file_organization_store import PROCESS_INSTANCE
from .file_organization_windows import FileIdentity, PROCESS_SAFETY_LATCH

PHRASE = "已人工核对归档"
PENDING = {"running", "cancel_requested", "unknown", "needs_manual"}


def _previous_process_exited(pid: int) -> bool:
    if os.name != "nt" or pid <= 0 or pid == os.getpid():
        return False
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.WaitForSingleObject.restype = wintypes.DWORD
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    h = k.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE only
    if not h:
        return ctypes.get_last_error() == 87  # valid nonzero PID no longer exists
    try:
        result = k.WaitForSingleObject(h, 0)
    finally:
        if not k.CloseHandle(h):
            PROCESS_SAFETY_LATCH.trip("recovery process handle close failed")
            return False
    return result == 0


def _archive_owner_exited(owner) -> bool:
    if not owner:
        return False
    instance = owner["process_instance"]
    if (not isinstance(instance, str) or len(instance) != 32
            or any(c not in "0123456789abcdef" for c in instance)
            or uuid.UUID(hex=instance).version != 4 or instance == PROCESS_INSTANCE):
        return False
    return _previous_process_exited(owner["process_id"])


def _review_owner_safe(plan, owner, executor) -> bool:
    # R1 may observe a stopped run in this process. R2 archive still requires
    # a separately verified previous process. All executors share the active
    # registry and its lock, including the claim and final release.
    if executor._plan_active_in_process(str(plan["plan_id"])):
        return False
    if owner and owner["process_instance"] == PROCESS_INSTANCE:
        return owner["process_id"] == os.getpid()
    return _archive_owner_exited(owner) if owner else False


class RecoveryReview:
    def __init__(self, executor):
        self.x = executor
        self.store = executor.store
        self.lock = threading.RLock()
        self.receipts = {}

    def _rows(self, db, plan_id):
        from .file_organization_executor import FileOrganizationExecutionError
        p = db.execute("SELECT * FROM organize_plans WHERE plan_id=? AND profile_id=?",
                       (plan_id, self.store.profile_id)).fetchone()
        if not p or p["state"] not in PENDING:
            raise FileOrganizationExecutionError("计划不在待核验状态")
        items = db.execute("SELECT * FROM organize_plan_items WHERE plan_id=? ORDER BY ordinal",
                           (plan_id,)).fetchall()
        if not items:
            raise FileOrganizationExecutionError("规划缺少项目记录，无法核验；请保留记录，继续阻止执行并联系支持。")
        return dict(p), [dict(i) for i in items]

    def _audit(self, db, plan, action, decision, details):
        from .file_organization_plan import _canonical_json, _utc_text, _utc_now
        db.execute("INSERT INTO organize_audit(profile_id,plan_id,actor_kind,action,decision,occurred_at_utc,details_json) "
                   "VALUES (?,?,'recovery_reviewer',?,?,?,?)",
                   (self.store.profile_id, plan, action, decision, _utc_text(_utc_now()), _canonical_json(details)))

    def _grant(self, db, plan, items, grant_id):
        from .file_organization_executor import FileOrganizationExecutionError
        g = db.execute("SELECT * FROM organize_recovery_grants WHERE grant_id=? AND profile_id=? AND plan_id=?",
                       (grant_id, self.store.profile_id, plan["plan_id"])).fetchone()
        revoked = db.execute("SELECT 1 FROM organize_recovery_revocations WHERE grant_id=?", (grant_id,)).fetchone()
        if (not g or revoked or g["process_instance"] != PROCESS_INSTANCE or time.time() >= g["expires_at"]
                or g["permission_id"] != "filesystem.organize_recovery_inspect"
                or g["source_directory_id"] != plan["source_directory_id"]
                or g["destination_directory_id"] != plan["destination_directory_id"]):
            raise FileOrganizationExecutionError("恢复审查许可已失效")
        for i in items:
            if (g["source_volume"] != i["source_root_volume_hex"] or g["source_file_id"] != i["source_root_file_id_hex"]
                or g["destination_volume"] != i["destination_root_volume_hex"]
                or g["destination_file_id"] != i["destination_root_file_id_hex"]):
                raise FileOrganizationExecutionError("恢复审查目录身份不一致")
        return g

    def inspect(self, plan_id, *, user_confirmed=False):
        from .file_organization_executor import FileOrganizationExecutionError
        if user_confirmed is not True:
            raise FileOrganizationExecutionError("需要明确授予一次只读恢复审查许可")
        with self.lock, self.x._lock:
            if self.x.latched or self.x._plan_active_in_process(plan_id):
                raise FileOrganizationExecutionError("计划仍在处理")
            gid = uuid.uuid4().hex
            with self.store.transaction() as db:
                p, items = self._rows(db, plan_id)
                owner = db.execute("SELECT * FROM organize_execution_owners WHERE plan_id=?", (plan_id,)).fetchone()
                if owner is None:
                    raise FileOrganizationExecutionError("历史执行进程身份记录缺失")
                if not _review_owner_safe(p, owner, self.x):
                    raise FileOrganizationExecutionError("无法确认原执行进程已退出")
                i = items[0]
                now = time.time()
                db.execute("INSERT INTO organize_recovery_grants VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (gid,self.store.profile_id,plan_id,"filesystem.organize_recovery_inspect",1,
                            p["source_directory_id"],p["destination_directory_id"],
                            i["source_root_volume_hex"],i["source_root_file_id_hex"],
                            i["destination_root_volume_hex"],i["destination_root_file_id_hex"],
                            now,now+120,PROCESS_INSTANCE))
                db.execute("INSERT INTO organize_recovery_uses VALUES (?,?)",(gid,now))
                self._grant(db,p,items,gid)
                self._audit(db,plan_id,"recovery_inspect_granted","granted",dict(recovery_grant_id=gid,revision=1))
            try:
                with self.store.transaction() as db:
                    p, items = self._rows(db,plan_id)
                    owner = db.execute("SELECT * FROM organize_execution_owners WHERE plan_id=?", (plan_id,)).fetchone()
                    if not _review_owner_safe(p, owner, self.x):
                        raise FileOrganizationExecutionError("原执行进程状态已变化")
                    self._grant(db,p,items,gid)
                    facts = self._observe(db,p,items)
                    self._grant(db,p,items,gid)
                digest = self._digest(p,items,facts,gid)
                token = secrets.token_hex(32)
                from .file_organization_executor import _json_parts
                names = [str(_json_parts(i["source_relative_parts_json"])[-1]) for i in items]
                can_archive = bool(_archive_owner_exited(owner) and not self.x.latched
                                   and not (facts["items"] and all(f["outcome"] in ("observed_no_effect", "observed_target_only", "observed_source_and_target", "temp_cleanup_confirmed") for f in facts["items"]))
                                   and facts["outcome"] in ("ambiguous", "identity_changed", "unreadable", "access_denied", "observed_temp_only"))
                can_accept = bool(not self.x.latched and _review_owner_safe(p, owner, self.x)
                                  and facts["items"] and len(facts["items"]) == len(items)
                                  and all(f["outcome"] in ("observed_no_effect", "observed_target_only", "observed_source_and_target", "temp_cleanup_confirmed") for f in facts["items"]))
            except Exception:
                try:
                    self.revoke(gid, user_confirmed=True, reason="inspection_failed")
                except Exception:
                    PROCESS_SAFETY_LATCH.trip("failed to revoke incomplete recovery review")
                    raise
                raise
            self.receipts[token] = (plan_id,gid,digest,time.monotonic()+120)
            return dict(facts, review_token=token, observation_sha256=digest, recovery_grant_id=gid,
                        file_names=names, plan_summary=str(p["plan_id"]), can_accept=can_accept, can_archive=can_archive)

    def revoke(self, grant_id, *, user_confirmed=False, token=None, reason=None):
        from .file_organization_executor import FileOrganizationExecutionError
        if user_confirmed is not True:
            raise FileOrganizationExecutionError("需要明确确认撤销")
        with self.lock:
            if token is not None:
                receipt = self.receipts.get(token)
                if not receipt or receipt[1] != grant_id:
                    raise FileOrganizationExecutionError("核查凭据已失效")
                # Invalidate the capability even if audit persistence fails.
                del self.receipts[token]
            else:
                for key, receipt in list(self.receipts.items()):
                    if receipt[1] == grant_id: del self.receipts[key]
            with self.store.transaction() as db:
                row=db.execute("SELECT plan_id,process_instance FROM organize_recovery_grants WHERE grant_id=? AND profile_id=?",
                               (grant_id,self.store.profile_id)).fetchone()
                if not row or row["process_instance"] != PROCESS_INSTANCE:
                    raise FileOrganizationExecutionError("许可不属于本次审查")
                db.execute("INSERT OR IGNORE INTO organize_recovery_revocations VALUES (?,?)",(grant_id,time.time()))
                self._audit(db,row["plan_id"],"recovery_inspect_revoked","revoked",
                            dict(recovery_grant_id=grant_id,
                                 reason=reason or ("review_cancelled" if token else "user_revoked")))
        return True

    @staticmethod
    def _digest(p,items,facts,gid):
        from .file_organization_executor import _recovery_row_sha256,_RECOVERY_PLAN_FIELDS,_RECOVERY_ITEM_FIELDS
        from .file_organization_plan import _canonical_json
        data=[_recovery_row_sha256(p,_RECOVERY_PLAN_FIELDS),
              [_recovery_row_sha256(i,_RECOVERY_ITEM_FIELDS) for i in items],facts,gid]
        return hashlib.sha256(_canonical_json(data).encode()).hexdigest()

    def _historical_grants(self, db, plan):
        result = {}
        for role in ("source", "destination"):
            row = db.execute("SELECT g.*,d.enabled AS directory_enabled,s.enabled AS skill_enabled,"
                             "s.revision AS skill_revision FROM organize_grants g "
                             "JOIN organize_directories d ON d.directory_id=g.directory_id "
                             "JOIN organize_skill_state s ON s.skill_id=g.skill_id "
                             "WHERE g.grant_id=? AND g.profile_id=?",
                             (plan[role+"_grant_id"], self.store.profile_id)).fetchone()
            expected_permission = "filesystem.organize_" + ("source" if role == "source" else "dest")
            if (not row or row["directory_id"] != plan[role+"_directory_id"]
                    or row["permission_id"] != expected_permission or row["skill_id"] != "file.organize"):
                status = "unverifiable"
            elif not row["enabled"] or row["revoked_at_utc"] or not row["directory_enabled"] or not row["skill_enabled"]:
                status = "revoked_or_disabled"
            elif (row["revision"] != plan[role+"_grant_revision"]
                  or row["recursive_scope"] != plan[role+"_recursive_scope"]
                  or row["skill_revision"] != plan["skill_revision"]):
                status = "revision_changed"
            else:
                status = "snapshot_current"
            result[role] = status
        return result

    def _observe(self, db, p, items):
        import json
        from datetime import datetime, timezone
        from contextlib import ExitStack, nullcontext
        from .file_organization_executor import _json_parts
        def matches(rows, name, case):
            return [x for x in rows if (x.name == name if case else x.name.casefold() == name.casefold())]
        def timestamp_ns(value):
            try:
                dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                if dt.tzinfo is None: return None
                delta = dt.astimezone(timezone.utc) - datetime(1970,1,1,tzinfo=timezone.utc)
                return ((delta.days*86400 + delta.seconds)*1000000 + delta.microseconds)*1000
            except (ValueError, TypeError, OverflowError):
                return None
        def progress(item):
            rows = db.execute("SELECT decision,details_json,occurred_at_utc,actor_kind FROM organize_audit "
                              "WHERE plan_id=? AND item_id=? AND profile_id=? AND action='file_operation_progress' "
                              "ORDER BY audit_id", (p["plan_id"], item["item_id"], self.store.profile_id)).fetchall()
            records = []
            for row in rows:
                try:
                    # An untrusted or malformed record is uncertainty, not absence.
                    if row["actor_kind"] != "system": return [("unverifiable", {}, None)]
                    detail = json.loads(row["details_json"])
                    stamp = timestamp_ns(row["occurred_at_utc"])
                    if not isinstance(detail, dict) or stamp is None: return [("unverifiable", {}, None)]
                    records.append((row["decision"], detail, stamp))
                except (TypeError, ValueError):
                    return [("unverifiable", {}, None)]
            return records
        base = dict(files_changed=False, file_contents_read=False, automatic_resume=False,
                    historical_grant_status=self._historical_grants(db,p), execution_authorized=False)
        out = []
        try:
            roots = []
            for role in ("source", "destination"):
                row = db.execute("SELECT * FROM organize_directories WHERE directory_id=? AND profile_id=?",
                                 (p[role+"_directory_id"], self.store.profile_id)).fetchone()
                if not row or any(row["volume_serial_hex"] != i[role+"_root_volume_hex"]
                                  or row["file_id_hex"] != i[role+"_root_file_id_hex"] for i in items):
                    return dict(base, outcome="identity_changed", items=[], reason="目录身份无法核实；未访问目录。")
                roots.append((row["canonical_path"], FileIdentity(row["volume_serial_hex"], row["file_id_hex"])))
            with ExitStack() as stack:
                src = stack.enter_context(self.x.fs.open_directory(*roots[0]))
                dst = stack.enter_context(self.x.fs.open_directory(*roots[1]))
                for i in items:
                    a = _json_parts(i["source_relative_parts_json"])
                    b = _json_parts(i["target_relative_parts_json"])
                    if len(b) != 2: raise ValueError("invalid target components")
                    parent_id = FileIdentity(i["source_parent_volume_hex"], i["source_parent_file_id_hex"])
                    sid = FileIdentity(i["source_file_volume_hex"], i["source_file_id_hex"])
                    parent = (self.x.fs.open_directory_relative(src, a[:-1], parent_id)
                              if a[:-1] else nullcontext(src))
                    with parent as sp:
                        if not a[:-1] and parent_id != roots[0][1]:
                            raise ValueError("source parent identity changed")
                        sr = matches(self.x.fs.enumerate_directory(sp), a[-1],
                                     self.x.fs.directory_case_sensitive(sp.handle))
                    dr = matches(self.x.fs.enumerate_directory(dst), b[0],
                                 self.x.fs.directory_case_sensitive(dst.handle))
                    status, target, proof = "ambiguous", None, None
                    source_ok = (len(sr) == 1 and sr[0].identity == sid and not sr[0].is_directory
                                 and not sr[0].attributes & 0x400 and sr[0].size == i["source_size_bytes"]
                                 and sr[0].modified_ns == i["source_modified_ns"])
                    records = progress(i)
                    temp_name = i["temp_leaf_name"]
                    def evidence(kind, identity):
                        return [(n,d,t) for n,(k,d,t) in enumerate(records)
                                if k == kind and d.get("file_identity") == identity]
                    if records and records[0][0] == "unverifiable":
                        status = "ambiguous"
                    elif len(sr) > 1 or len(dr) > 1 or (sr and not source_ok):
                        status = "identity_changed"
                    elif dr:
                        expected = (FileIdentity(i["destination_parent_volume_hex"], i["destination_parent_file_id_hex"])
                                    if i["destination_parent_file_id_hex"] else
                                    self.x._parse_recovery_identity(i["created_directory_identity_json"]))
                        if not expected or dr[0].identity != expected or not dr[0].is_directory or dr[0].attributes & 0x400:
                            status = "identity_changed"
                        else:
                            with self.x.fs.open_directory_relative(dst, (dr[0].name,), expected) as dp:
                                rows = self.x.fs.enumerate_directory(dp)
                                case = self.x.fs.directory_case_sensitive(dp.handle)
                                tr = matches(rows, b[-1], case)
                                tmp = matches(rows, temp_name, case) if temp_name else []
                            if tmp:
                                status = "observed_temp_only"
                            elif len(tr) == 1 and not tr[0].is_directory and not tr[0].attributes & 0x400:
                                target = tr[0].identity.__dict__
                                if (not sr and i["operation_mode"] == "same_volume_move" and tr[0].identity == sid
                                        and tr[0].size == i["source_size_bytes"] and i["operation_started_at_utc"]):
                                    status = "observed_target_only"
                                elif (source_ok and i["operation_mode"] == "cross_volume_copy_keep_source"
                                      and i["operation_started_at_utc"] and tr[0].size == i["source_size_bytes"]
                                      and self.x._parse_recovery_identity(i["destination_file_identity_json"]) == tr[0].identity):
                                    created = evidence("temp_created", target)
                                    verified = evidence("temp_verified", target)
                                    published = evidence("cross_volume_copy_published_source_retained", target)
                                    digest = i["source_sha256"]
                                    if (created and verified and published and created[-1][0] < verified[-1][0] < published[-1][0]
                                            and verified[-1][1].get("sha256") == digest
                                            and published[-1][1].get("sha256") == digest
                                            and isinstance(digest,str) and len(digest)==64
                                            and all(c in "0123456789abcdef" for c in digest)
                                            and published[-1][2] is not None and tr[0].modified_ns <= published[-1][2]
                                            and not any(k.startswith("temp_cleanup") for k,_,_ in records)):
                                        status = "observed_source_and_target"
                                        proof = dict(historical_verified_sha256=digest, target_identity=target,
                                                     source_identity=sid.__dict__, content_read_now=False)
                            elif not tr and source_ok:
                                effect = i["side_effect_code"]
                                if effect in ("none","intent_recorded") and not i["created_directory_identity_json"] and not records:
                                    status = "observed_no_effect"
                                elif (effect == "temp_cleanup_confirmed" and temp_name and not i["created_directory_identity_json"]):
                                    created = [(n,d) for n,(k,d,_) in enumerate(records) if k=="temp_created"
                                               and d.get("temp_leaf_name")==temp_name and self.x._parse_recovery_identity(d.get("file_identity"))]
                                    if created:
                                        ident=created[-1][1]["file_identity"]
                                        requested=evidence("temp_cleanup_requested",ident)
                                        confirmed=evidence("temp_cleanup_confirmed",ident)
                                        if (requested and confirmed and created[-1][0]<requested[-1][0]<confirmed[-1][0]
                                                and requested[-1][1].get("temp_leaf_name")==temp_name
                                                and confirmed[-1][1].get("temp_leaf_name")==temp_name
                                                and records[-1][0]=="temp_cleanup_confirmed"
                                                and not any(k=="cross_volume_copy_published_source_retained" for k,_,_ in records)):
                                            status="temp_cleanup_confirmed"
                                            proof=dict(temp_name=temp_name, temp_identity=ident, dual_event=True)
                    elif source_ok and i["side_effect_code"] in ("none", "intent_recorded") and not i["created_directory_identity_json"] and not i["destination_parent_file_id_hex"] and not records:
                        status = "observed_no_effect"
                    out.append(dict(item_id=i["item_id"], source_name=a[-1], target_name=b[-1], outcome=status,
                                    target_identity=target, source_present=bool(sr), proof=proof))
        except (OSError, ValueError, KeyError, RuntimeError):
            return dict(base, outcome="unreadable", items=[], reason="目录无法安全核实；停止访问。")
        outcomes = {x["outcome"] for x in out}
        outcome = next(iter(outcomes)) if len(outcomes) == 1 else "ambiguous"
        return dict(base, outcome=outcome, items=out, reason="仅核对目录元数据及历史审计；软件不会重试、删除或还原文件。")

    def confirm(self,plan_id,token,decision,*,user_confirmed=False,acknowledged=False,phrase=""):
        with self.lock:
            receipt = self.receipts.get(token)
            try:
                return self._confirm(plan_id, token, decision, user_confirmed=user_confirmed,
                                     acknowledged=acknowledged, phrase=phrase)
            except Exception:
                if receipt and token not in self.receipts:
                    try:
                        self.revoke(receipt[1], user_confirmed=True, reason="confirmation_failed")
                    except Exception:
                        PROCESS_SAFETY_LATCH.trip("failed to revoke rejected recovery review")
                        raise
                raise

    def _confirm(self,plan_id,token,decision,*,user_confirmed=False,acknowledged=False,phrase=""):
        from .file_organization_executor import FileOrganizationExecutionError, _json_parts
        if user_confirmed is not True or decision not in ("accept_observed_facts","acknowledge_unresolved_archive","maintain_block"):
            raise FileOrganizationExecutionError("需要明确确认合法复核决定")
        with self.lock, self.x._lock:
            receipt=self.receipts.pop(token,None)
            if (not receipt or receipt[0]!=plan_id or time.monotonic()>=receipt[3]
                    or self.x.latched or self.x._plan_active_in_process(plan_id)):
                raise FileOrganizationExecutionError("复核凭据已失效或已使用")
            _,gid,digest,deadline=receipt
            with self.store.transaction() as db:
                p,items=self._rows(db,plan_id);g=self._grant(db,p,items,gid)
                owner=db.execute("SELECT * FROM organize_execution_owners WHERE plan_id=?",(plan_id,)).fetchone()
                if not _review_owner_safe(p, owner, self.x):
                    raise FileOrganizationExecutionError("无法确认原执行进程已退出")
                facts=self._observe(db,p,items)
                if not hmac.compare_digest(self._digest(p,items,facts,gid),digest):
                    raise FileOrganizationExecutionError("现场已变化；保持阻断")
                self._grant(db,p,items,gid)
                if decision=="acknowledge_unresolved_archive":
                    if (acknowledged is not True or phrase!=PHRASE or PROCESS_SAFETY_LATCH.latched
                        or not _archive_owner_exited(owner)
                        or facts["outcome"] not in ("ambiguous","identity_changed","unreadable","access_denied","observed_temp_only")
                        or (facts["items"] and all(f["outcome"] in ("observed_no_effect","observed_target_only","observed_source_and_target","temp_cleanup_confirmed") for f in facts["items"]))):
                        raise FileOrganizationExecutionError("归档条件或人工确认不完整；保持阻断")
                    db.execute("UPDATE organize_plans SET state='archived_unresolved',terminal_reason_code='manual_unresolved_archive',"
                               "terminal_detail_safe='已人工核对并归档未决记录；文件未自动修复' WHERE plan_id=?",(plan_id,))
                elif decision=="accept_observed_facts":
                    if not facts["items"] or len(facts["items"]) != len(items):
                        raise FileOrganizationExecutionError("缺少逐项事实")
                    by_id={v["item_id"]:v for v in facts["items"]}
                    final=[]
                    now=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
                    for i in items:
                        f=by_id.get(i["item_id"], {})
                        outcome=f.get("outcome")
                        if outcome in ("observed_no_effect","temp_cleanup_confirmed") and i["side_effect_code"] in ("none","intent_recorded","temp_cleanup_confirmed"):
                            if outcome=="temp_cleanup_confirmed" and not (f.get("proof") or {}).get("dual_event"):
                                raise FileOrganizationExecutionError("临时文件清理证据不足")
                            state="not_attempted" if i["state"] in ("planned","not_attempted","skipped_conflict","skipped_by_user") else "failed_no_effect"
                            effect=i["side_effect_code"] if i["side_effect_code"]=="temp_cleanup_confirmed" else "none"; identity=None
                        elif (outcome=="observed_target_only" and i["operation_mode"]=="same_volume_move"
                              and i["operation_started_at_utc"] and f.get("target_identity")==dict(
                                  volume_serial_hex=i["source_file_volume_hex"],file_id_hex=i["source_file_id_hex"])):
                            import json
                            state="succeeded_move";effect="same_volume_move_published"
                            identity=json.dumps(f["target_identity"],sort_keys=True,separators=(",",":"))
                        elif (outcome=="observed_source_and_target" and i["operation_mode"]=="cross_volume_copy_keep_source"
                              and i["operation_started_at_utc"] and (f.get("proof") or {}).get("historical_verified_sha256")==i["source_sha256"]
                              and (f.get("proof") or {}).get("target_identity")==f.get("target_identity")
                              and self.x._parse_recovery_identity(i["destination_file_identity_json"]) is not None):
                            import json
                            state="succeeded_copy_source_retained"; effect="cross_volume_copy_published_source_retained"
                            identity=json.dumps(f["target_identity"],sort_keys=True,separators=(",",":"))
                        else:
                            raise FileOrganizationExecutionError("现场证据不足；保持阻断")
                        if i["state"] in ("skipped_conflict","skipped_by_user","not_attempted"):
                            if outcome != "observed_no_effect": raise FileOrganizationExecutionError("未启动项目与现场不一致")
                            final.append(i["state"]); continue
                        if i["state"] in ("succeeded_move","succeeded_copy_source_retained","failed_no_effect"):
                            if i["state"] != state: raise FileOrganizationExecutionError("既有终态与现场不一致")
                            final.append(state);continue
                        db.execute("UPDATE organize_plan_items SET state=?,phase='terminal',side_effect_code=?,"
                                   "destination_file_identity_json=COALESCE(?,destination_file_identity_json),"
                                   "destination_sha256=CASE WHEN ?='succeeded_copy_source_retained' THEN source_sha256 ELSE destination_sha256 END,"
                                   "operation_finished_at_utc=?,updated_at_utc=? WHERE item_id=? AND plan_id=?",
                                   (state,effect,identity,state,now,now,i["item_id"],plan_id))
                        final.append(state)
                    state=("succeeded" if all(x in ("succeeded_move","succeeded_copy_source_retained") for x in final) else
                           "failed" if all(x=="failed_no_effect" for x in final) else "partial")
                    db.execute("UPDATE organize_plans SET state=?,terminal_reason_code='recovery_review_confirmed',"
                               "terminal_detail_safe='人工核对事实已记录；未执行文件操作' WHERE plan_id=?",
                               (state,plan_id))
                if time.monotonic()>=deadline: raise FileOrganizationExecutionError("复核凭据已过期")
                self._grant(db,p,items,gid)
                self._audit(db,plan_id,"recovery_review_confirmed",decision,
                            dict(observation_sha256=digest,review_receipt_sha256=hashlib.sha256(bytes.fromhex(token)).hexdigest(),
                                 recovery_grant_id=gid,recovery_grant_revision=1,historical_grant_status=facts["historical_grant_status"],
                                 item_outcomes=facts["items"],risk_snapshot=dict(plan_id=plan_id,
                                source_names=[_json_parts(i["source_relative_parts_json"])[-1] for i in items],
                                observed_outcome=facts["outcome"],user_acknowledged=acknowledged is True),
                                 filesystem_changed=False,file_contents_read=False,automatic_retry=False,final_state=db.execute("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,)).fetchone()[0],
                                 acknowledged=acknowledged is True,files_changed=False))
            return dict(ok=True,decision=decision,filesystem_changed=False)
