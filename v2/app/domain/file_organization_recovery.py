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
            raise FileOrganizationExecutionError("计划没有可核对项目")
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
        with self.lock:
            if PROCESS_SAFETY_LATCH.latched or plan_id in self.x._active:
                raise FileOrganizationExecutionError("计划仍在处理")
            gid = uuid.uuid4().hex
            with self.store.transaction() as db:
                p, items = self._rows(db, plan_id)
                owner = db.execute("SELECT * FROM organize_execution_owners WHERE plan_id=?", (plan_id,)).fetchone()
                if owner and owner["process_instance"] == PROCESS_INSTANCE:
                    raise FileOrganizationExecutionError("请在重新启动后核对未决记录")
                if p["state"] in ("running", "cancel_requested") and (not owner or not _previous_process_exited(owner["process_id"])):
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
            with self.store.transaction() as db:
                p, items = self._rows(db,plan_id)
                self._grant(db,p,items,gid)
                facts = self._observe(db,p,items)
                self._grant(db,p,items,gid)
            digest = self._digest(p,items,facts,gid)
            token = secrets.token_hex(32)
            self.receipts[token] = (plan_id,gid,digest,time.monotonic()+120)
            from .file_organization_executor import _json_parts
            names = [str(_json_parts(i["source_relative_parts_json"])[-1]) for i in items]
            can_archive = bool(owner and owner["process_instance"] != PROCESS_INSTANCE
                               and _previous_process_exited(owner["process_id"]) and not PROCESS_SAFETY_LATCH.latched
                               and not all(f["outcome"] in ("observed_no_effect", "observed_target_only") for f in facts["items"])
                               and facts["outcome"] in ("ambiguous", "identity_changed", "unreadable", "access_denied", "observed_temp_only"))
            can_accept = bool(facts["items"] and len(facts["items"]) == len(items)
                              and all(f["outcome"] in ("observed_no_effect", "observed_target_only") for f in facts["items"]))
            return dict(facts, review_token=token, observation_sha256=digest, recovery_grant_id=gid,
                        file_names=names, plan_summary=str(p["plan_id"]), can_accept=can_accept, can_archive=can_archive)

    def revoke(self, grant_id, *, user_confirmed=False):
        from .file_organization_executor import FileOrganizationExecutionError
        if user_confirmed is not True:
            raise FileOrganizationExecutionError("需要明确确认撤销")
        with self.store.transaction() as db:
            row=db.execute("SELECT plan_id FROM organize_recovery_grants WHERE grant_id=? AND profile_id=?",
                           (grant_id,self.store.profile_id)).fetchone()
            if not row: raise FileOrganizationExecutionError("许可不存在")
            db.execute("INSERT OR IGNORE INTO organize_recovery_revocations VALUES (?,?)",(grant_id,time.time()))
            self._audit(db,row["plan_id"],"recovery_inspect_revoked","revoked",dict(recovery_grant_id=grant_id))

    @staticmethod
    def _digest(p,items,facts,gid):
        from .file_organization_executor import _recovery_row_sha256,_RECOVERY_PLAN_FIELDS,_RECOVERY_ITEM_FIELDS
        from .file_organization_plan import _canonical_json
        data=[_recovery_row_sha256(p,_RECOVERY_PLAN_FIELDS),
              [_recovery_row_sha256(i,_RECOVERY_ITEM_FIELDS) for i in items],facts,gid]
        return hashlib.sha256(_canonical_json(data).encode()).hexdigest()

    def _observe(self, db, p, items):
        from contextlib import ExitStack, nullcontext
        from .file_organization_executor import _json_parts
        def matches(rows, name, case):
            return [x for x in rows if (x.name == name if case else x.name.casefold() == name.casefold())]
        base = dict(files_changed=False, file_contents_read=False, automatic_resume=False)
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
                    status, target = "ambiguous", None
                    source_ok = (len(sr) == 1 and sr[0].identity == sid and not sr[0].is_directory
                                 and not sr[0].attributes & 0x400 and sr[0].size == i["source_size_bytes"]
                                 and sr[0].modified_ns == i["source_modified_ns"])
                    if len(sr) > 1 or len(dr) > 1 or (sr and not source_ok):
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
                                tmp = matches(rows, i["temp_leaf_name"], case) if i["temp_leaf_name"] else []
                            if tmp:
                                status = "observed_temp_only"
                            elif len(tr) == 1 and not tr[0].is_directory and not tr[0].attributes & 0x400:
                                target = tr[0].identity.__dict__
                                if (not sr and i["operation_mode"] == "same_volume_move" and tr[0].identity == sid
                                        and tr[0].size == i["source_size_bytes"] and i["operation_started_at_utc"]):
                                    status = "observed_target_only"
                            elif not tr and source_ok and i["side_effect_code"] in ("none", "intent_recorded") and not i["created_directory_identity_json"]:
                                status = "observed_no_effect"
                    elif source_ok and i["side_effect_code"] in ("none", "intent_recorded") and not i["created_directory_identity_json"] and not i["destination_parent_file_id_hex"]:
                        status = "observed_no_effect"
                    out.append(dict(item_id=i["item_id"], source_name=a[-1], target_name=b[-1], outcome=status,
                                    target_identity=target, source_present=bool(sr)))
        except (OSError, ValueError, KeyError, RuntimeError):
            return dict(base, outcome="unreadable", items=[], reason="目录无法安全核实；停止访问。")
        outcomes = {x["outcome"] for x in out}
        outcome = next(iter(outcomes)) if len(outcomes) == 1 else "ambiguous"
        return dict(base, outcome=outcome, items=out, reason="仅核对目录元数据；软件不会重试、删除或还原文件。")

    def confirm(self,plan_id,token,decision,*,user_confirmed=False,acknowledged=False,phrase=""):
        from .file_organization_executor import FileOrganizationExecutionError, _json_parts
        if user_confirmed is not True or decision not in ("accept_observed_facts","acknowledge_unresolved_archive","maintain_block"):
            raise FileOrganizationExecutionError("需要明确确认合法复核决定")
        with self.lock:
            receipt=self.receipts.pop(token,None)
            if not receipt or receipt[0]!=plan_id or time.monotonic()>=receipt[3] or plan_id in self.x._active:
                raise FileOrganizationExecutionError("复核凭据已失效或已使用")
            _,gid,digest,deadline=receipt
            with self.store.transaction() as db:
                p,items=self._rows(db,plan_id);g=self._grant(db,p,items,gid)
                facts=self._observe(db,p,items)
                if not hmac.compare_digest(self._digest(p,items,facts,gid),digest):
                    raise FileOrganizationExecutionError("现场已变化；保持阻断")
                self._grant(db,p,items,gid)
                if decision=="acknowledge_unresolved_archive":
                    owner=db.execute("SELECT * FROM organize_execution_owners WHERE plan_id=?",(plan_id,)).fetchone()
                    if (acknowledged is not True or phrase!=PHRASE or PROCESS_SAFETY_LATCH.latched
                        or not owner or owner["process_instance"]==PROCESS_INSTANCE
                        or not _previous_process_exited(owner["process_id"])
                        or facts["outcome"] not in ("ambiguous","identity_changed","unreadable","access_denied","observed_temp_only")
                        or (facts["items"] and all(f["outcome"] in ("observed_no_effect","observed_target_only") for f in facts["items"]))):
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
                        if outcome=="observed_no_effect" and i["side_effect_code"] in ("none","intent_recorded","temp_cleanup_confirmed"):
                            state="not_attempted" if i["state"] in ("planned","not_attempted","skipped_conflict","skipped_by_user") else "failed_no_effect"
                            effect=i["side_effect_code"] if i["side_effect_code"]=="temp_cleanup_confirmed" else "none"; identity=None
                        elif (outcome=="observed_target_only" and i["operation_mode"]=="same_volume_move"
                              and i["operation_started_at_utc"] and f.get("target_identity")==dict(
                                  volume_serial_hex=i["source_file_volume_hex"],file_id_hex=i["source_file_id_hex"])):
                            import json
                            state="succeeded_move";effect="same_volume_move_published"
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
                                   "operation_finished_at_utc=?,updated_at_utc=? WHERE item_id=? AND plan_id=?",
                                   (state,effect,identity,now,now,i["item_id"],plan_id))
                        final.append(state)
                    state=("succeeded" if all(x=="succeeded_move" for x in final) else
                           "failed" if all(x=="failed_no_effect" for x in final) else "partial")
                    db.execute("UPDATE organize_plans SET state=?,terminal_reason_code='recovery_review_confirmed',"
                               "terminal_detail_safe='人工核对事实已记录；未执行文件操作' WHERE plan_id=?",
                               (state,plan_id))
                if time.monotonic()>=deadline: raise FileOrganizationExecutionError("复核凭据已过期")
                self._grant(db,p,items,gid)
                self._audit(db,plan_id,"recovery_review_confirmed",decision,
                            dict(observation_sha256=digest,review_receipt_sha256=hashlib.sha256(bytes.fromhex(token)).hexdigest(),
                                 recovery_grant_id=gid,recovery_grant_revision=1,historical_grant_status="independent_review",
                                 item_outcomes=facts["items"],risk_snapshot=dict(plan_id=plan_id,
                                source_names=[_json_parts(i["source_relative_parts_json"])[-1] for i in items],
                                observed_outcome=facts["outcome"],user_acknowledged=acknowledged is True),
                                 filesystem_changed=False,file_contents_read=False,automatic_retry=False,final_state=db.execute("SELECT state FROM organize_plans WHERE plan_id=?", (plan_id,)).fetchone()[0],
                                 acknowledged=acknowledged is True,files_changed=False))
            return dict(ok=True,decision=decision,filesystem_changed=False)
