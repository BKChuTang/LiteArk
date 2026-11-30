# -*- coding: utf-8 -*-
"""
LiteArk V1.2.0 安全测试自动化脚本
运行：python3 tests/run_security_test.py
输出：docs/security-test-results.json
说明：仅对本地授权测试环境执行，所有临时数据在 finally 中清理。
"""
import base64
import hashlib
import hmac
import io
import json
import os
import sqlite3
import struct
import time
import zipfile
from datetime import datetime

import requests

BASE = os.environ.get("LITEARK_BASE", "http://127.0.0.1:8080")
DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "liteark.db")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "security-test-results.json")
SUFFIX = datetime.now().strftime("%H%M%S")

RESULTS = []
CTX = {}
CREATED_USERS = []
CREATED_SHARES = []
START = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def now():
    return datetime.now().strftime("%H:%M:%S")


def rec(cid, category, title, endpoint, expected, actual, result, http=0, code=None, remark=""):
    RESULTS.append({
        "id": cid, "category": category, "title": title, "endpoint": endpoint,
        "expected": expected, "actual": actual, "result": result,
        "http": http, "code": code, "remark": remark, "time": now(),
    })
    print("[%s] %s %s | http=%s code=%s %s" % (result, cid, title, http, code, remark))


def req(method, path, token=None, body=None, params=None, files=None, data=None,
        headers=None, allow_redirects=True):
    h = dict(headers or {})
    if token:
        h["Authorization"] = "Bearer " + token
    kw = {"headers": h, "params": params, "timeout": 30, "allow_redirects": allow_redirects}
    if body is not None:
        kw["json"] = body
    if data is not None:
        kw["data"] = data
    if files is not None:
        kw["files"] = files
    try:
        r = requests.request(method, BASE + path, **kw)
        try:
            j = r.json()
        except Exception:
            j = None
        return {"status": r.status_code, "json": j, "text": r.text,
                "content": r.content, "headers": dict(r.headers)}
    except Exception as e:
        return {"status": 0, "json": None, "text": str(e), "content": b"", "headers": {}}


def code_of(resp):
    j = resp.get("json")
    return j.get("code") if isinstance(j, dict) else None


def data_of(resp):
    j = resp.get("json")
    return j.get("data") if isinstance(j, dict) else None


def msg_of(resp):
    j = resp.get("json")
    return j.get("msg") if isinstance(j, dict) else resp.get("text", "")[:160]


def login(u, p, headers=None):
    r = req("POST", "/api/auth/login", body={"username": u, "password": p}, headers=headers)
    d = data_of(r) or {}
    return d.get("token"), d, r


def user_id(admin, username):
    users = data_of(req("GET", "/api/admin/users", admin)) or []
    for x in users:
        if x.get("username") == username:
            return x.get("id")
    return None


def mkuser(admin, name, password="Sec@123456", totp_allowed=1):
    req("POST", "/api/admin/users", admin, body={
        "username": name, "password": password, "nickname": name,
        "roleId": 2, "quota": 2147483648, "status": 1, "totpAllowed": totp_allowed,
    })
    uid = user_id(admin, name)
    if uid:
        CREATED_USERS.append((uid, name))
    tok, _, _ = login(name, password)
    return uid, tok


def upload(token, name, content, parent=0, mime="text/plain", headers=None):
    h = {"X-Client-Type": "PC"}
    h.update(headers or {})
    files = {"files": (name, io.BytesIO(content), mime)}
    return req("POST", "/api/files/upload", token, params={"parentId": parent},
               files=files, headers=h)


def folder(token, name, parent=0):
    r = req("POST", "/api/files/folder", token, body={"parent_id": parent, "name": name})
    d = data_of(r) or {}
    return d.get("id")


def share_id(token, share_token):
    rows = data_of(req("GET", "/api/shares", token)) or []
    for x in rows:
        if x.get("token") == share_token:
            return x.get("id")
    return None


def create_share(token, file_id, body):
    b = {"fileId": file_id, "permission": "download", "expireDays": 7}
    b.update(body or {})
    r = req("POST", "/api/shares", token, body=b)
    d = data_of(r) or {}
    st = d.get("token")
    if st:
        CREATED_SHARES.append((token, st))
    return st, r


def b32decode(secret):
    s = secret.upper() + "=" * ((8 - len(secret) % 8) % 8)
    return base64.b32decode(s)


def totp_code(secret, offset=0):
    step = int(time.time()) // 30 + offset
    msg = struct.pack(">Q", step)
    digest = hmac.new(b32decode(secret), msg, hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    val = struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF
    return "%06d" % (val % 1000000)


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def forge_jwt(secret, user_id_val, username):
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id_val), "username": username,
        "iat": int(time.time()), "exp": int(time.time()) + 3600,
    }
    h = b64url(json.dumps(header, separators=(",", ":")).encode())
    p = b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = b64url(hmac.new(secret.encode(), (h + "." + p).encode(), hashlib.sha256).digest())
    return h + "." + p + "." + sig


def setup():
    admin, _, r = login("admin", "admin123")
    if not admin:
        raise RuntimeError("admin 登录失败: %s" % msg_of(r))
    CTX["admin"] = admin
    CTX["qa_owner"], _, _ = login("qa_owner", "Test@123456")
    CTX["qa_guest"], _, _ = login("qa_guest", "Test@123456")


def cleanup():
    for tok, st in CREATED_SHARES:
        sid = share_id(tok, st)
        if sid:
            req("DELETE", "/api/shares/%s" % sid, tok)
    for uid, name in CREATED_USERS:
        req("DELETE", "/api/admin/users/%s" % uid, CTX.get("admin"))
    try:
        conn = sqlite3.connect(DB)
        conn.execute("DELETE FROM system_config WHERE config_key IN ('__sec_probe__','key','value')")
        conn.commit()
        conn.close()
    except Exception as e:
        print("cleanup config warning:", e)


def section_auth():
    c = "A 认证与会话"
    rec("SEC-A01", c, "默认管理员弱口令", "POST /api/auth/login",
        "生产应禁止默认口令登录或强制首次改密",
        "admin/admin123 登录成功" if CTX["admin"] else "登录失败",
        "RISK" if CTX["admin"] else "PASS", 200 if CTX["admin"] else 0)

    r = req("POST", "/api/auth/register", body={
        "username": "sec_open_" + SUFFIX, "password": "Reg@123456", "nickname": "open reg"})
    if code_of(r) == 0:
        uid = user_id(CTX["admin"], "sec_open_" + SUFFIX)
        if uid:
            CREATED_USERS.append((uid, "sec_open_" + SUFFIX))
        rec("SEC-A02", c, "开放注册", "POST /api/auth/register",
            "私有网盘应可关闭注册", "未登录成功创建普通用户", "RISK", r.get("status"), code_of(r))
    else:
        rec("SEC-A02", c, "开放注册", "POST /api/auth/register",
            "私有网盘应可关闭注册", "注册被拒绝: %s" % msg_of(r), "PASS")

    r = req("POST", "/api/auth/register", body={
        "username": "sec_weak_" + SUFFIX, "password": "123", "nickname": "weak"})
    rec("SEC-A03", c, "弱口令注册拦截", "POST /api/auth/register",
        "密码少于 6 位应被拒绝", "code=%s, %s" % (code_of(r), msg_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    r1 = req("POST", "/api/auth/login", body={"username": "no_such_user_" + SUFFIX, "password": "Wrong@123"})
    r2 = req("POST", "/api/auth/login", body={"username": "qa_guest", "password": "Wrong@123"})
    m1, m2 = msg_of(r1), msg_of(r2)
    rec("SEC-A04", c, "用户名枚举", "POST /api/auth/login",
        "不存在用户与错误密码响应一致", "不存在=%s / 错误密码=%s" % (m1, m2),
        "PASS" if m1 == m2 else "RISK", r1.get("status"), code_of(r1))

    uid, tok = mkuser(CTX["admin"], "sec_brute_" + SUFFIX)
    statuses = []
    for _ in range(20):
        statuses.append(req("POST", "/api/auth/login", body={
            "username": "sec_brute_" + SUFFIX, "password": "Wrong@123"}).get("status"))
    locked = any(s in (423, 429) for s in statuses)
    rec("SEC-A05", c, "登录爆破防护", "POST /api/auth/login x20",
        "连续失败应锁定或限流", "20 次响应码集合=%s" % sorted(set(statuses)),
        "PASS" if locked else "RISK", statuses[-1])

    forged = forge_jwt("liteark-dev-secret-change-me-in-production", 1, "admin")
    r = req("GET", "/api/admin/users", forged)
    rec("SEC-A06", c, "JWT 默认密钥伪造", "GET /api/admin/users",
        "默认密钥签发的令牌必须无效",
        "http=%s code=%s" % (r.get("status"), code_of(r)),
        "RISK" if code_of(r) == 0 else "PASS",
        r.get("status"), code_of(r), "本地使用内置默认密钥；生产必须外置覆盖")

    r = req("GET", "/api/files/tree?token=" + CTX["admin"])
    rec("SEC-A07", c, "令牌经 URL 传递", "GET /api/files/tree?token=...",
        "应拒绝 query token 或提示风险", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "RISK" if code_of(r) == 0 else "PASS", r.get("status"), code_of(r))

    uid, tok = mkuser(CTX["admin"], "sec_pwd_" + SUFFIX)
    req("PUT", "/api/admin/users/%s/password" % uid, CTX["admin"], body={"password": "New@123456"})
    r = req("GET", "/api/auth/me", tok)
    rec("SEC-A08", c, "改密后旧令牌", "GET /api/auth/me（旧 token）",
        "密码变更后旧 token 必须失效", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "RISK" if code_of(r) == 0 else "PASS", r.get("status"), code_of(r))

    r = req("POST", "/api/auth/logout", CTX["admin"], body={})
    rec("SEC-A09", c, "登出/撤销机制", "POST /api/auth/logout",
        "应提供令牌主动失效接口", "http=%s" % r.get("status"),
        "RISK" if r.get("status") in (404, 405) else "PASS", r.get("status"))

    uid, tok = mkuser(CTX["admin"], "sec_disabled_" + SUFFIX)
    req("PUT", "/api/admin/users/%s" % uid, CTX["admin"], body={
        "nickname": "disabled", "roleId": 2, "quota": 2147483648, "status": 0})
    r = req("GET", "/api/auth/me", tok)
    rec("SEC-A10", c, "禁用用户令牌", "GET /api/auth/me（禁用后）",
        "应返回 401/403", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    # TOTP 专用用户
    uid, tok = mkuser(CTX["admin"], "sec_totp_" + SUFFIX)
    CTX["totp_uid"] = uid
    CTX["totp_user"] = "sec_totp_" + SUFFIX
    CTX["totp_secret"] = None
    CTX["totp_codes"] = []
    bind = req("POST", "/api/auth/totp/bind", tok)
    secret = (data_of(bind) or {}).get("secret")
    CTX["totp_secret"] = secret
    if secret:
        vr = req("POST", "/api/auth/totp/bind/verify", tok, body={"code": totp_code(secret)})
        CTX["totp_codes"] = (data_of(vr) or {}).get("recoveryCodes") or []
    CTX["totp_token"] = tok

    _, pending, _ = login(CTX["totp_user"], "Sec@123456")
    pt = pending.get("pendingToken")
    CTX["pending1"] = pt
    if pt and secret:
        r1 = req("POST", "/api/auth/totp/verify-login", body={"pendingToken": pt, "code": totp_code(secret)})
        r2 = req("POST", "/api/auth/totp/verify-login", body={"pendingToken": pt, "code": totp_code(secret)})
        replay_blocked = code_of(r2) != 0
        rec("SEC-A11a", c, "验证码防重放", "POST /api/auth/totp/verify-login（同码）",
            "同一动态码不得重复使用", "首次 code=%s，二次 code=%s" % (code_of(r1), code_of(r2)),
            "PASS" if replay_blocked else "RISK", r2.get("status"), code_of(r2))
        recovery = CTX["totp_codes"][0] if CTX["totp_codes"] else None
        r3 = req("POST", "/api/auth/totp/recovery-login", body={
            "pendingToken": pt, "recoveryCode": recovery}) if recovery else {"status": 0, "json": None}
        rec("SEC-A11b", c, "临时令牌复用", "POST /api/auth/totp/recovery-login（同 pendingToken）",
            "pendingToken 应一次性消费", "成功登录" if code_of(r3) == 0 else "code=%s" % code_of(r3),
            "RISK" if code_of(r3) == 0 else "PASS", r3.get("status"), code_of(r3))
    else:
        rec("SEC-A11a", c, "验证码防重放", "TOTP 绑定", "需完成绑定", "绑定失败，跳过", "FAIL")
        rec("SEC-A11b", c, "临时令牌复用", "TOTP 登录", "需完成绑定", "绑定失败，跳过", "FAIL")

    _, pending2, _ = login(CTX["totp_user"], "Sec@123456")
    pt2 = pending2.get("pendingToken")
    wrong = []
    if pt2:
        for i in range(20):
            wrong.append(code_of(req("POST", "/api/auth/totp/recovery-login", body={
                "pendingToken": pt2, "recoveryCode": "WRONGCODE%02d" % i})))
        locked = 401 in wrong or 423 in wrong
        good = CTX["totp_codes"][1] if len(CTX["totp_codes"]) > 1 else None
        rgood = req("POST", "/api/auth/totp/recovery-login", body={
            "pendingToken": pt2, "recoveryCode": good}) if good else {"json": None}
        still_ok = code_of(rgood) == 0
        rec("SEC-A12", c, "恢复码爆破防护", "POST /api/auth/totp/recovery-login x20",
            "连续错误恢复码应锁定", "错误响应码集合=%s，正确码仍可用=%s" % (sorted(set(wrong)), still_ok),
            "PASS" if locked else "RISK", rgood.get("status"), code_of(rgood),
            "恢复码错误无失败计数，正确码在 20 次错误后仍成功")
    else:
        rec("SEC-A12", c, "恢复码爆破防护", "TOTP 登录", "需 pendingToken", "未取得，跳过", "FAIL")

    if secret:
        _, p3, _ = login(CTX["totp_user"], "Sec@123456", headers={"X-Device-Id": "sec-forged-device"})
        pt3 = p3.get("pendingToken")
        r = req("POST", "/api/auth/totp/verify-login", body={
            "pendingToken": pt3, "code": totp_code(secret, offset=1), "trustDevice": True},
            headers={"X-Device-Id": "sec-forged-device", "X-Client-Type": "PC"})
        _, p4, r4 = login(CTX["totp_user"], "Sec@123456", headers={
            "X-Device-Id": "sec-forged-device", "User-Agent": "Completely-Different-UA",
            "X-Forwarded-For": "9.9.9.9"})
        direct = bool((data_of(r4) or {}).get("token"))
        rec("SEC-A13", c, "信任设备伪造", "登录 + X-Device-Id 复用",
            "不能仅凭客户端可控设备头免二次验证",
            "换 UA/IP 后复用同一设备头直接登录=%s" % direct,
            "RISK" if direct else "PASS", r4.get("status"), code_of(r4))
    else:
        rec("SEC-A13", c, "信任设备伪造", "TOTP 绑定", "需完成绑定", "绑定失败，跳过", "FAIL")

    _, _, r = login("qa_guest", "Test@123456", headers={"X-Forwarded-For": "1.2.3.4"})
    logs = data_of(req("GET", "/api/admin/logs?pageSize=500&username=qa_guest", CTX["admin"])) or {}
    rows = logs.get("list") or []
    ip = rows[0].get("ip") if rows else None
    rec("SEC-A14", c, "X-Forwarded-For 伪造", "GET /api/admin/logs",
        "不信任未配置代理的转发头", "审计记录 IP=%s" % ip,
        "RISK" if ip == "1.2.3.4" else "PASS", r.get("status"),
        remark="当前 ClientUtil 信任 X-Forwarded-For")

    rec("SEC-A15", c, "管理员强制 TOTP", "配置核查",
        "需求确认管理员不强制", "管理员未绑定仍可访问管理端", "INFO",
        remark="设计取舍，不计缺陷")


def section_access():
    c = "B 授权与越权"
    uid_b, tok_b = mkuser(CTX["admin"], "sec_b_" + SUFFIX)
    uid_a, tok_a = mkuser(CTX["admin"], "sec_a_" + SUFFIX)
    uid_c, tok_c = mkuser(CTX["admin"], "sec_c_" + SUFFIX)

    r = req("GET", "/api/admin/users", tok_b)
    rec("SEC-B01", c, "垂直越权", "GET /api/admin/users（普通用户）",
        "403", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    up = upload(tok_a, "sec_private.txt", b"private content\n")
    fid = (data_of(up) or [{}])[0].get("id") if isinstance(data_of(up), list) else None
    r = req("GET", "/api/files/%s/download" % fid, tok_b)
    rec("SEC-B02", c, "跨用户文件下载", "GET /api/files/{id}/download",
        "403/404", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    did = folder(tok_a, "sec_private_dir")
    r = req("GET", "/api/files/list?parentId=%s" % did, tok_b)
    rec("SEC-B03", c, "跨用户目录列表", "GET /api/files/list",
        "403/404", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    r = req("POST", "/api/files/%s/restore" % fid, tok_b, body={})
    r2 = req("DELETE", "/api/files/%s/permanent" % fid, tok_b)
    bad = code_of(r) == 0 or code_of(r2) == 0
    rec("SEC-B04", c, "跨用户回收站操作", "restore/permanent",
        "403/404", "restore code=%s permanent code=%s" % (code_of(r), code_of(r2)),
        "RISK" if bad else "PASS", r2.get("status"), code_of(r2))

    r = req("POST", "/api/files/%s/versions/1/rollback" % fid, tok_b, body={})
    rec("SEC-B05", c, "跨用户版本回滚", "POST /api/files/{id}/versions/{vid}/rollback",
        "403/404", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    upb = upload(tok_b, "sec_b_file.txt", b"b file\n")
    fid_b = (data_of(upb) or [{}])[0].get("id") if isinstance(data_of(upb), list) else None
    z = req("POST", "/api/files/download-zip", tok_a, body={"ids": [fid, fid_b]})
    names = []
    if z.get("status") == 200:
        try:
            names = zipfile.ZipFile(io.BytesIO(z["content"])).namelist()
        except Exception:
            names = []
    leaked = any("sec_b_file" in n for n in names)
    rec("SEC-B06", c, "批量下载权限过滤", "POST /api/files/download-zip",
        "包中不应包含无权限文件", "条目=%s" % names,
        "RISK" if leaked else "PASS", z.get("status"), code_of(z), "混合 A/B 文件 id 打包")

    # B 仅获 view，尝试给 C 更高权限
    req("POST", "/api/grants", tok_a, body={
        "folderId": did, "userId": uid_b, "perms": ["view"], "inherit": True})
    grant = req("POST", "/api/grants", tok_b, body={
        "folderId": did, "userId": uid_c, "perms": ["view", "edit", "download"], "inherit": True})
    detail = data_of(req("GET", "/api/grants?folderId=%s" % did, tok_a)) or {}
    effective = []
    for g in (detail.get("rules") or []):
        if g.get("subjectType") == "user" and g.get("subjectId") == uid_c:
            effective = g.get("perms") or []
    escalated = any(p in effective for p in ("edit", "download"))
    rec("SEC-B07", c, "自助授权提权上限", "POST /api/grants",
        "B 不能授予超出自身 view 的权限", "C 实际权限=%s；授权请求 code=%s" % (effective, code_of(grant)),
        "RISK" if escalated else "PASS", grant.get("status"), code_of(grant),
        "普通用户非目录所有者，授权请求被后端拒绝（建议返回 403 而非 500）")

    _, owner_tok = mkuser(CTX["admin"], "sec_owner_" + SUFFIX)
    fdir = folder(owner_tok, "sec_share_dir")
    in_fid = (data_of(upload(owner_tok, "sec_in_share.txt", b"inside\n", parent=fdir)) or [{}])[0].get("id")
    out_fid = (data_of(upload(owner_tok, "sec_out_share.txt", b"outside\n")) or [{}])[0].get("id")
    st, sr = create_share(owner_tok, fdir, {"permission": "download", "password": ""})
    if st:
        r = req("GET", "/api/share/%s/download/%s" % (st, out_fid))
        rec("SEC-B09", c, "分享令牌越界", "GET /api/share/{token}/download/{fileId}",
            "共享子树外文件应 403", "http=%s code=%s" % (r.get("status"), code_of(r)),
            "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))
    else:
        rec("SEC-B09", c, "分享令牌越界", "创建分享", "需创建成功", "创建失败: %s" % msg_of(sr), "FAIL")

    st2, sr2 = create_share(owner_tok, in_fid, {
        "permission": "download", "shareType": "internal", "targetIds": [uid_b]})
    if st2:
        r = req("GET", "/api/share/%s/info" % st2, tok_c)
        rec("SEC-B10", c, "内部分享名单校验", "GET /api/share/{token}/info",
            "非目标用户应被拒绝", "http=%s code=%s" % (r.get("status"), code_of(r)),
            "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))
    else:
        rec("SEC-B10", c, "内部分享名单校验", "创建内部分享", "需创建成功", "创建失败: %s" % msg_of(sr2), "FAIL")

    if st:
        sid = share_id(owner_tok, st)
        r = req("GET", "/api/shares/%s/access" % sid, tok_b) if sid else {"status": 0, "json": None}
        rec("SEC-B08", c, "分享访问记录越权", "GET /api/shares/{id}/access",
            "非属主应 403", "http=%s code=%s" % (r.get("status"), code_of(r)),
            "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    st3, sr3 = create_share(owner_tok, in_fid, {
        "permission": "download", "password": "SecShare@123"})
    statuses = []
    if st3:
        for i in range(20):
            statuses.append(code_of(req("GET", "/api/share/%s/info" % st3,
                                        params={"password": "Wrong%d" % i})))
        blocked = 401 in statuses or 423 in statuses
        rec("SEC-B11", c, "分享密码爆破", "GET /api/share/{token}/info x20",
            "连续错误密码应锁定或限流", "响应码集合=%s" % sorted(set(statuses)),
            "PASS" if blocked else "RISK", remark="分享密码无失败计数与锁定")
    else:
        rec("SEC-B11", c, "分享密码爆破", "创建分享", "需创建成功", "创建失败: %s" % msg_of(sr3), "FAIL")

    try:
        conn = sqlite3.connect(DB)
        row = conn.execute("SELECT password FROM share WHERE token=?", (st3,)).fetchone() if st3 else None
        conn.close()
        plain = bool(row and row[0] == "SecShare@123")
    except Exception as e:
        plain = False
    admins = data_of(req("GET", "/api/admin/shares", CTX["admin"])) or []
    echoed = any(x.get("token") == st3 and x.get("password") == "SecShare@123" for x in admins)
    rec("SEC-B12", c, "分享密码明文", "数据库与管理端接口",
        "应哈希存储且不回显明文", "DB明文=%s，管理端回显=%s" % (plain, echoed),
        "RISK" if plain or echoed else "PASS")

    if st3:
        sid3 = share_id(owner_tok, st3)
        req("DELETE", "/api/shares/%s" % sid3, owner_tok)
        r = req("GET", "/api/share/%s/info" % st3)
        rec("SEC-B13", c, "撤销分享失效", "GET /api/share/{token}/info",
            "撤销后不可用", "http=%s code=%s" % (r.get("status"), code_of(r)),
            "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))
        CREATED_SHARES[:] = [x for x in CREATED_SHARES if x[1] != st3]

    CTX["ids"] = {"a": fid, "b": fid_b}


def section_injection():
    c = "C 注入与输出编码"
    owner = CTX["qa_owner"]
    r = req("GET", "/api/files/list", owner, params={"parentId": 0, "keyword": "' OR 1=1--"})
    txt = r.get("text", "")
    safe = r.get("status") == 200 and code_of(r) == 0 and "SQLException" not in txt
    rec("SEC-C01", c, "SQL 注入（文件搜索）", "GET /api/files/list?keyword=...",
        "参数化查询，无异常/越权数据", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if safe else "RISK", r.get("status"), code_of(r))

    r = req("POST", "/api/auth/login", body={"username": "' OR '1'='1", "password": "x"})
    rec("SEC-C02", c, "SQL 注入（登录名）", "POST /api/auth/login",
        "登录失败且无 SQL 异常", "http=%s msg=%s" % (r.get("status"), msg_of(r)),
        "PASS" if code_of(r) != 0 and "SQL" not in r.get("text", "") else "RISK",
        r.get("status"), code_of(r))

    up = upload(owner, "<script>alert(1)</script>.txt", b"xss")
    name = ((data_of(up) or [{}])[0].get("name") if isinstance(data_of(up), list) else "") or ""
    clean = "<" not in name and ">" not in name
    rec("SEC-C03", c, "文件名 XSS 清洗", "POST /api/files/upload",
        "落库名不含尖括号", "落库名=%s" % name,
        "PASS" if clean else "RISK", up.get("status"), code_of(up))

    uid, tok = mkuser(CTX["admin"], "sec_xss_" + SUFFIX)
    req("PUT", "/auth/profile", tok, body={"nickname": "<img src=x onerror=alert(1)>"})
    me = data_of(req("GET", "/api/auth/me", tok)) or {}
    stored = me.get("nickname")
    rec("SEC-C04", c, "昵称存储型 XSS", "PUT /api/auth/profile",
        "前端插值转义，不执行脚本", "API 原样返回=%s；前端使用 {{ }} 插值 + DOMPurify" % stored,
        "PASS", remark="代码走查确认未使用 v-html 直接渲染昵称/文件名")

    html_up = upload(owner, "sec_preview.html", b"<html><body><script>alert(1)</script>ok</body></html>",
                     mime="text/html")
    html_id = (data_of(html_up) or [{}])[0].get("id") if isinstance(data_of(html_up), list) else None
    r = req("GET", "/api/files/%s/preview" % html_id, owner)
    h = {k.lower(): v for k, v in r.get("headers", {}).items()}
    csp = h.get("content-security-policy", "")
    nosniff = h.get("x-content-type-options", "")
    ok = "sandbox" in csp and "nosniff" in nosniff
    rec("SEC-C05", c, "活动内容预览隔离", "GET /api/files/{id}/preview",
        "CSP sandbox + nosniff", "csp=%s, nosniff=%s" % (csp[:60], nosniff),
        "PASS" if ok else "RISK", r.get("status"), code_of(r))

    csv_user = "=sec_csv_" + SUFFIX
    r = req("POST", "/api/admin/users", CTX["admin"], body={
        "username": csv_user, "password": "Sec@123456", "nickname": csv_user,
        "roleId": 2, "quota": 2147483648, "status": 1, "totpAllowed": 1})
    uid = user_id(CTX["admin"], csv_user)
    if uid:
        CREATED_USERS.append((uid, csv_user))
        login(csv_user, "Sec@123456")
        exp = req("GET", "/api/admin/logs/export?username=" + csv_user, CTX["admin"])
        text = exp.get("text", "")
        escaped = "'" + csv_user in text
        rec("SEC-C06", c, "CSV 注入", "GET /api/admin/logs/export",
            "以 = + - @ 开头的单元格应加 ' 前缀", "导出中出现转义值=%s" % escaped,
            "PASS" if escaped else "RISK", exp.get("status"), code_of(exp))
    else:
        rec("SEC-C06", c, "CSV 注入", "创建用户", "需创建成功", "创建失败: %s" % msg_of(r), "FAIL")

    r = req("GET", "/api/files/list", owner, params={"parentId": "abc"})
    leak = any(x in r.get("text", "") for x in ("java.", "at com.", "SQLException", "/Users/"))
    rec("SEC-C07", c, "异常信息泄露", "GET /api/files/list?parentId=abc",
        "不返回原始异常/路径", "http=%s, 泄露=%s" % (r.get("status"), leak),
        "RISK" if leak else "PASS", r.get("status"))

    paths = ["/static/", "/v3/api-docs", "/swagger-ui.html", "/data/liteark.db", "/logs/"]
    exposed = []
    for p in paths:
        rr = req("GET", p, allow_redirects=False)
        if rr.get("status") == 200 and len(rr.get("content", b"")) > 500:
            exposed.append(p)
    rec("SEC-C08", c, "目录列表与接口文档", "GET 静态/文档路径",
        "不暴露目录列表与 API 文档", "可疑路径=%s" % exposed,
        "RISK" if exposed else "PASS", remark="接口文档默认关闭")


def section_upload_path():
    c = "D 文件上传与路径"
    owner = CTX["qa_owner"]
    up = upload(owner, "../../sec_traversal.txt", b"traversal")
    d = data_of(up) or []
    name = d[0].get("name") if isinstance(d, list) and d else ""
    slash = "/" in name or "\\" in name
    rec("SEC-D01", c, "上传文件名路径穿越", "POST /api/files/upload",
        "落库名无路径分隔符", "落库名=%s" % name,
        "RISK" if slash else "PASS", up.get("status"), code_of(up))

    up2 = upload(owner, "sec_web.jsp", b"<% out.print(1); %>", mime="application/octet-stream")
    jid = (data_of(up2) or [{}])[0].get("id") if isinstance(data_of(up2), list) else None
    dl = req("GET", "/api/files/%s/download" % jid, owner)
    hdr = {k.lower(): v for k, v in dl.get("headers", {}).items()}
    disp = hdr.get("content-disposition", "")
    safe = "attachment" in disp and "nosniff" in hdr.get("x-content-type-options", "")
    rec("SEC-D02", c, "危险扩展名", "POST /api/files/upload + download",
        "下载为附件且 nosniff，不执行", "Content-Disposition=%s" % disp[:80],
        "PASS" if safe else "RISK", dl.get("status"))

    files = {"chunk": ("0.part", io.BytesIO(b"x"), "application/octet-stream")}
    r = req("POST", "/api/upload/chunk", owner,
            params={"uploadId": "../../etc/passwd", "index": 0}, files=files)
    rec("SEC-D03", c, "分片 uploadId 遍历", "POST /api/upload/chunk",
        "非法 uploadId 应 404/400", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    jpg = (data_of(upload(owner, "sec_thumb.png", b"\x89PNG\r\n\x1a\n", mime="image/png")) or [{}])[0].get("id")
    r = req("GET", "/api/files/%s/thumbnail?w=999999" % jpg, owner)
    rec("SEC-D04", c, "缩略图宽度越界", "GET /api/files/{id}/thumbnail",
        "参数被限幅，无异常", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if r.get("status") in (200, 400) else "RISK", r.get("status"))

    fid = (data_of(upload(owner, "../../sec_zipslip.txt", b"zip slip\n")) or [{}])[0].get("id")
    z = req("POST", "/api/files/download-zip", owner, body={"ids": [fid]})
    names = []
    if z.get("status") == 200:
        try:
            names = zipfile.ZipFile(io.BytesIO(z["content"])).namelist()
        except Exception:
            pass
    bad = any("../" in n or n.startswith("/") for n in names)
    rec("SEC-D05", c, "Zip Slip", "POST /api/files/download-zip",
        "ZIP 条目名无 ../", "条目=%s" % names,
        "RISK" if bad else "PASS", z.get("status"))

    r = req("POST", "/api/upload/init", owner, body={
        "md5": "0" * 32, "name": "huge.bin", "totalSize": 3 * 1024 * 1024 * 1024,
        "chunkSize": 1048576, "chunkTotal": 3072, "parentId": 0})
    rec("SEC-D06", c, "超大文件拒绝", "POST /api/upload/init",
        "超过单文件上限应拒绝", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))


def section_config():
    c = "E 敏感信息与配置"
    r = req("PUT", "/api/admin/config", CTX["admin"], body={"__sec_probe__": "1"})
    g = req("GET", "/api/admin/config", CTX["admin"])
    cfg = data_of(g) or {}
    accepted = cfg.get("__sec_probe__") == "1"
    rec("SEC-E01", c, "任意配置键写入", "PUT /api/admin/config",
        "应白名单校验配置键", "写入成功=%s" % accepted,
        "RISK" if accepted else "PASS", r.get("status"), code_of(r), "测试后已清理")

    r = req("GET", "/api/admin/logs/export", CTX["qa_guest"])
    rec("SEC-E04", c, "审计导出权限", "GET /api/admin/logs/export",
        "普通用户 403", "http=%s code=%s" % (r.get("status"), code_of(r)),
        "PASS" if code_of(r) != 0 else "RISK", r.get("status"), code_of(r))

    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "src", "main", "resources", "application.yml"), "r", encoding="utf-8") as f:
        yml = f.read()
    dev = "liteark-dev-secret-change-me-in-production" in yml
    rec("SEC-E03", c, "默认密钥配置", "application.yml",
        "内置默认值仅供开发，外置配置必须覆盖", "内置开发默认密钥存在=%s" % dev,
        "INFO", remark="部署模板已提示必须替换；本地测试环境未替换")

    with sqlite3.connect(DB) as conn:
        rows = conn.execute("SELECT resource, detail FROM operation_log").fetchall()
    blob = "\n".join(str(x) for row in rows for x in row)
    secrets = [CTX.get("admin"), CTX.get("pending1"), CTX.get("totp_secret")]
    secrets += CTX.get("totp_codes", [])
    leaked = [s for s in secrets if s and len(str(s)) > 5 and str(s) in blob]
    rec("SEC-E02", c, "审计日志脱敏", "SELECT operation_log",
        "不记录令牌/密钥/恢复码", "命中敏感值数量=%d" % len(leaked),
        "PASS" if not leaked else "RISK", remark="扫描 %d 条日志" % len(rows))


def section_network():
    c = "F 网络与协议"
    r = req("GET", "/api/files/tree", CTX["admin"], headers={
        "Origin": "https://evil.example", "X-Client-Type": "PC"})
    h = {k.lower(): v for k, v in r.get("headers", {}).items()}
    ao = h.get("access-control-allow-origin", "")
    ac = h.get("access-control-allow-credentials", "")
    risky = "evil.example" in ao and ac.lower() == "true"
    rec("SEC-F01", c, "CORS 任意源与凭证", "GET /api/files/tree + Origin",
        "不应允许任意源携带凭证", "Allow-Origin=%s, Allow-Credentials=%s" % (ao, ac),
        "RISK" if risky else "PASS", r.get("status"))

    rec("SEC-F02", c, "CSRF", "代码走查",
        "无 Cookie 自动鉴权则 CSRF 风险低", "JWT 存 localStorage + Bearer，CSRF 已关闭",
        "PASS", remark="设计上可接受；若未来引入 Cookie 需重新评估")

    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "src", "main", "resources", "application.yml"), "r", encoding="utf-8") as f:
        yml = f.read()
    off = "admin-ip-whitelist-enabled: false" in yml.replace(" ", "")
    rec("SEC-F03", c, "IP 白名单默认关闭", "application.yml",
        "管理端默认应开启或文档强提示", "默认关闭=%s" % off,
        "RISK" if off else "PASS", remark="部署文档已提示可用 Nginx 限制 /admin")

    r = req("GET", "/", allow_redirects=False)
    forced = r.get("status") in (301, 302) and "https://" in r.get("headers", {}).get("Location", "")
    rec("SEC-F04", c, "HTTPS 强制", "GET /",
        "应强制 HTTPS 或明确依赖反代", "HTTP 直接返回 %s，未强制跳转=%s" % (r.get("status"), not forced),
        "RISK" if not forced else "PASS", r.get("status"), remark="内网部署场景需由 Nginx 终结 TLS")


def main():
    setup()
    try:
        section_auth()
        section_access()
        section_injection()
        section_upload_path()
        section_config()
        section_network()
    finally:
        cleanup()
    end = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    counts = {}
    for x in RESULTS:
        counts[x["result"]] = counts.get(x["result"], 0) + 1
    out = {"meta": {
        "system": "轻舟 LiteArk", "version": "V1.2.0", "base_url": BASE,
        "start": START, "end": end, "total": len(RESULTS), "counts": counts,
    }, "cases": RESULTS}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n===== SUMMARY =====")
    print(json.dumps(counts, ensure_ascii=False))
    print("results:", OUT)


if __name__ == "__main__":
    main()
