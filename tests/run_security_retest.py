# -*- coding: utf-8 -*-
"""LiteArk 安全加固复测：验证原 17 项 RISK 与新增加固项。
运行：python3 tests/run_security_retest.py
输出：docs/security-retest-results.json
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
from datetime import datetime

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("LITEARK_BASE", "http://127.0.0.1:8080")
DB = os.path.join(ROOT, "data", "liteark.db")
OUT = os.path.join(ROOT, "docs", "security-retest-results.json")
SUFFIX = datetime.now().strftime("%H%M%S")
RESULTS = []
CREATED_USERS = []
CREATED_SHARES = []
START = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def rec(cid, title, expected, actual, ok, http=0, code=None, remark=""):
    result = "PASS" if ok else ("INFO" if remark.startswith("INFO") else "RISK")
    RESULTS.append({"id": cid, "title": title, "expected": expected, "actual": actual,
                    "result": result, "http": http, "code": code, "remark": remark,
                    "time": datetime.now().strftime("%H:%M:%S")})
    print("[%s] %s %s | %s" % (result, cid, title, actual))


def req(method, path, token=None, body=None, params=None, headers=None, cookies=None, files=None):
    h = dict(headers or {})
    if token:
        h["Authorization"] = "Bearer " + token
    kw = {"files": files} if files is not None else {"json": body}
    r = requests.request(method, BASE + path, headers=h, params=params,
                         cookies=cookies, timeout=30, **kw)
    try:
        j = r.json()
    except Exception:
        j = None
    return {"status": r.status_code, "json": j, "text": r.text,
            "content": r.content, "headers": dict(r.headers), "cookies": dict(r.cookies)}


def code_of(r):
    j = r.get("json")
    return j.get("code") if isinstance(j, dict) else None


def msg_of(r):
    j = r.get("json")
    return j.get("msg") if isinstance(j, dict) else r.get("text", "")[:160]


def data_of(r):
    j = r.get("json")
    return j.get("data") if isinstance(j, dict) else None


def login(u, p, headers=None):
    r = req("POST", "/api/auth/login", body={"username": u, "password": p}, headers=headers)
    return (data_of(r) or {}).get("token"), r


def make_user(admin, name, password="Sec2@123456"):
    req("POST", "/api/admin/users", admin, body={"username": name, "password": password,
        "nickname": name, "roleId": 2, "quota": 2147483648, "status": 1, "totpAllowed": 1})
    users = data_of(req("GET", "/api/admin/users", admin)) or []
    uid = next((x["id"] for x in users if x.get("username") == name), None)
    if uid:
        CREATED_USERS.append((uid, name))
    tok, _ = login(name, password)
    return uid, tok


def b32decode(secret):
    return base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))


def totp_code(secret, offset=0):
    step = int(time.time()) // 30 + offset
    digest = hmac.new(b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    return "%06d" % ((struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def forge_jwt(secret, uid, username):
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": str(uid), "username": username, "iat": int(time.time()),
               "exp": int(time.time()) + 3600}
    h = b64url(json.dumps(header, separators=(",", ":")).encode())
    p = b64url(json.dumps(payload, separators=(",", ":")).encode())
    return h + "." + p + "." + b64url(hmac.new(secret.encode(), (h + "." + p).encode(), hashlib.sha256).digest())


def db_set_pwd_flag(username, value):
    c = sqlite3.connect(DB)
    c.execute("UPDATE user SET must_change_password=? WHERE username=?", (value, username))
    c.commit()
    c.close()


def db_share_password(token):
    c = sqlite3.connect(DB)
    row = c.execute("SELECT password FROM share WHERE token=?", (token,)).fetchone()
    c.close()
    return row[0] if row else None


def cleanup(admin):
    for tok, st in CREATED_SHARES:
        rows = data_of(req("GET", "/api/shares", tok)) or []
        sid = next((x["id"] for x in rows if x.get("token") == st), None)
        if sid:
            req("DELETE", "/api/shares/%s" % sid, tok)
    for uid, _ in CREATED_USERS:
        req("DELETE", "/api/admin/users/%s" % uid, admin)
    c = sqlite3.connect(DB)
    c.execute("DELETE FROM system_config WHERE config_key='__sec_probe__'")
    c.execute("DELETE FROM auth_attempt WHERE target LIKE 'sec2_%'")
    c.commit()
    c.close()


def main():
    admin, ar = login("admin", "admin123")
    if not admin:
        raise RuntimeError("admin 登录失败: " + msg_of(ar))

    # A01 首次登录强制改密
    uid, tok = make_user(admin, "sec2_pwd_" + SUFFIX)
    db_set_pwd_flag("sec2_pwd_" + SUFFIX, 1)
    t2, _ = login("sec2_pwd_" + SUFFIX, "Sec2@123456")
    blocked = req("GET", "/api/files/list", t2)
    me = req("GET", "/api/auth/me", t2)
    changed = req("PUT", "/api/auth/password", t2, body={"oldPassword": "Sec2@123456",
                                                          "newPassword": "New2@123456"})
    after = req("GET", "/api/files/list", (data_of(changed) or {}).get("token"))
    rec("SEC-A01", "首次登录强制改密", "改密前业务接口 403，改密后可用",
        "业务接口 http=%s，me 标志=%s，改密 code=%s，改密后 http=%s" % (
            blocked["status"], (data_of(me) or {}).get("mustChangePassword"), code_of(changed), after["status"]),
        blocked["status"] == 403 and code_of(changed) == 0 and after["status"] == 200)

    # A02 注册开关
    r = req("POST", "/api/auth/register", body={"username": "sec2_open_" + SUFFIX, "password": "Reg@123456"})
    rec("SEC-A02", "开放注册默认关闭", "未登录注册被拒绝", "code=%s, msg=%s" % (code_of(r), msg_of(r)),
        code_of(r) != 0)

    # A05 登录爆破防护
    name = "sec2_brute_" + SUFFIX
    make_user(admin, name)
    codes = [code_of(req("POST", "/api/auth/login", body={"username": name, "password": "Wrong@123"}))
             for _ in range(20)]
    rec("SEC-A05", "登录爆破防护", "连续失败触发 429 锁定",
        "响应 code 集合=%s" % sorted(set(x for x in codes if x is not None)),
        429 in codes)

    # A06 默认密钥伪造
    forged = forge_jwt("liteark-dev-secret-change-me-in-production", 1, "admin")
    r = req("GET", "/api/admin/users", forged)
    rec("SEC-A06", "JWT 默认密钥伪造", "历史默认密钥签发的令牌无效",
        "http=%s code=%s" % (r["status"], code_of(r)), code_of(r) != 0)

    # A07 query token 与短期下载票据
    r = req("GET", "/api/files/tree?token=" + admin)
    owner, _ = login("qa_owner", "Test@123456")
    ticket = (data_of(req("GET", "/api/auth/download-ticket", owner)) or {}).get("ticket", "")
    upload = req("POST", "/api/files/upload", owner, params={"parentId": 0},
                 files={"files": ("sec2_ticket.txt", io.BytesIO(b"ticket-test"), "text/plain")})
    d = data_of(upload) or []
    if isinstance(d, dict): d = d.get("files") or []
    fid = d[0].get("id") if d and isinstance(d[0], dict) else None
    ticket_use = req("GET", "/api/files/%s/download?token=%s" % (fid, ticket)) if fid else {"status": 0}
    rec("SEC-A07", "query token 收紧", "裸 JWT 被拒，短期票据可下载",
        "裸 JWT http=%s；票据 http=%s" % (r["status"], ticket_use["status"]),
        r["status"] == 401 and ticket_use["status"] == 200)

    # A08 改密后旧令牌失效
    uid, tok = make_user(admin, "sec2_chg_" + SUFFIX)
    req("PUT", "/api/admin/users/%s/password" % uid, admin, body={"password": "Reset2@123456"})
    r = req("GET", "/api/auth/me", tok)
    rec("SEC-A08", "改密后旧令牌失效", "重置密码后旧 token 401",
        "http=%s code=%s" % (r["status"], code_of(r)), r["status"] == 401)

    # A09 登出撤销
    uid, tok = make_user(admin, "sec2_logout_" + SUFFIX)
    lo = req("POST", "/api/auth/logout", tok)
    r = req("GET", "/api/auth/me", tok)
    rec("SEC-A09", "登出撤销令牌", "登出成功且旧 token 401",
        "logout http=%s；旧 token http=%s" % (lo["status"], r["status"]),
        lo["status"] == 200 and r["status"] == 401)

    # TOTP 用户准备
    tname = "sec2_totp_" + SUFFIX
    tuid, ttok = make_user(admin, tname)
    bind = req("POST", "/api/auth/totp/bind", ttok)
    secret = (data_of(bind) or {}).get("secret")
    recovery = []
    if secret:
        vr = req("POST", "/api/auth/totp/bind/verify", ttok, body={"code": totp_code(secret)})
        recovery = (data_of(vr) or {}).get("recoveryCodes") or []

    # A11b pendingToken 一次性
    if secret:
        _, first = login(tname, "Sec2@123456")
        pt = (data_of(first) or {}).get("pendingToken")
        ok1 = req("POST", "/api/auth/totp/verify-login", body={"pendingToken": pt, "code": totp_code(secret, offset=1)})
        reuse = req("POST", "/api/auth/totp/recovery-login", body={
            "pendingToken": pt, "recoveryCode": recovery[0] if recovery else "X"})
        rec("SEC-A11b", "pendingToken 一次性", "复用返回 401",
            "首次 code=%s，复用 http=%s code=%s" % (code_of(ok1), reuse["status"], code_of(reuse)),
            code_of(reuse) == 401)
        # A13 信任设备：使用独立 TOTP 用户，避免与 A11b 共用动态码时间步
        t2name = "sec2_dev_" + SUFFIX
        _, t2tok = make_user(admin, t2name)
        b2 = req("POST", "/api/auth/totp/bind", t2tok)
        s2 = (data_of(b2) or {}).get("secret")
        if s2:
            req("POST", "/api/auth/totp/bind/verify", t2tok, body={"code": totp_code(s2)})
        _, second = login(t2name, "Sec2@123456")
        pt2 = (data_of(second) or {}).get("pendingToken")
        trusted = req("POST", "/api/auth/totp/verify-login", body={
            "pendingToken": pt2, "code": totp_code(s2, offset=1), "trustDevice": True}) if s2 else {"headers": {}}
        cookie = ""
        set_cookie = trusted["headers"].get("Set-Cookie", "")
        if set_cookie:
            cookie = set_cookie.split(";")[0]
        again = login(t2name, "Sec2@123456", headers={"X-Device-Id": "sec2-forged",
                                                     "User-Agent": "Different-UA"})
        with_cookie = login(t2name, "Sec2@123456", headers={
            "Cookie": "liteark_dt=" + cookie.split("=")[-1]}) if cookie else (None, {"json": None})
        forged_ok = bool((data_of(again[1]) or {}).get("token"))
        cookie_ok = bool((data_of(with_cookie[1]) or {}).get("token"))
        rec("SEC-A13", "信任设备签名 Cookie", "伪造设备头无效，签名 Cookie 免验证",
            "伪造头直登=%s，签名 Cookie 直登=%s" % (forged_ok, cookie_ok),
            not forged_ok and cookie_ok)

        # A12 恢复码爆破防护（每次用新 pendingToken）
        wrong_codes, good_after = [], None
        for i in range(8):
            _, pr = login(tname, "Sec2@123456")
            pt = (data_of(pr) or {}).get("pendingToken")
            if not pt:
                break
            wrong_codes.append(code_of(req("POST", "/api/auth/totp/recovery-login", body={
                "pendingToken": pt, "recoveryCode": "WRONG%02d" % i})))
        _, pr = login(tname, "Sec2@123456")
        pt = (data_of(pr) or {}).get("pendingToken")
        good_after = code_of(req("POST", "/api/auth/totp/recovery-login", body={
            "pendingToken": pt, "recoveryCode": recovery[1] if len(recovery) > 1 else "X"}))
        rec("SEC-A12", "恢复码爆破防护", "连续错误后锁定且正确码被拒",
            "错误 code=%s，正确码 code=%s" % (sorted(set(wrong_codes)), good_after),
            429 in wrong_codes and good_after != 0)
    else:
        for cid, title in [("SEC-A11b", "pendingToken 一次性"), ("SEC-A13", "信任设备签名 Cookie"),
                           ("SEC-A12", "恢复码爆破防护")]:
            rec(cid, title, "需完成 TOTP 绑定", "绑定失败", False, remark="TOTP 绑定未完成")

    # A14 XFF 伪造
    login("qa_guest", "Test@123456", headers={"X-Forwarded-For": "1.2.3.4"})
    logs = data_of(req("GET", "/api/admin/logs?pageSize=500&username=qa_guest", admin)) or {}
    ip = ((logs.get("list") or [{}])[0]).get("ip")
    rec("SEC-A14", "XFF 伪造防护", "审计 IP 不为伪造值", "审计 IP=%s" % ip, ip != "1.2.3.4")

    # B11/B12 分享密码限流与哈希
    owner, _ = login("qa_owner", "Test@123456")
    up = req("POST", "/api/files/upload", owner, params={"parentId": 0},
             files={"files": ("sec2_share.txt", io.BytesIO(b"share-secret"), "text/plain")})
    d = data_of(up) or []
    if isinstance(d, dict): d = d.get("files") or []
    fid = d[0].get("id") if d and isinstance(d[0], dict) else None
    st, sr = req("POST", "/api/shares", owner, body={"fileId": fid, "permission": "download",
                                                      "expireDays": 7, "password": "Share@1234"}), None
    st = (data_of(st) or {}).get("token")
    if st:
        CREATED_SHARES.append((owner, st))
    share_codes = [code_of(req("GET", "/api/share/%s/info" % st, params={"password": "Wrong@123"}))
                   for _ in range(8)] if st else []
    rec("SEC-B11", "分享密码爆破防护", "连续错误触发 429",
        "响应 code=%s" % sorted(set(share_codes)), 429 in share_codes)

    stored = db_share_password(st) if st else None
    admin_shares = data_of(req("GET", "/api/admin/shares", admin)) or []
    leaked = any("password" in x for x in admin_shares if x.get("token") == st)
    rec("SEC-B12", "分享密码哈希存储", "数据库为哈希且管理端不回显",
        "DB 前缀=%s，管理端回显=%s" % ((stored or "")[:8], leaked),
        bool(stored and stored.startswith("{bcrypt}")) and not leaked)

    # C07 异常回显
    r = req("GET", "/api/files/list", owner, params={"parentId": "abc"})
    leak = any(x in msg_of(r) for x in ("Exception", "NumberFormat", "Failed to convert", "For input string"))
    rec("SEC-C07", "异常信息回显", "不返回原始异常", "msg=%s" % msg_of(r), not leak)

    # E01 配置键白名单
    r = req("PUT", "/api/admin/config", admin, body={"__sec_probe__": "1"})
    rec("SEC-E01", "配置键白名单", "非法配置键被拒", "code=%s, msg=%s" % (code_of(r), msg_of(r)),
        code_of(r) != 0)

    # F01 CORS 白名单
    r = req("GET", "/api/files/tree", owner, headers={"Origin": "https://evil.example"})
    allow = r["headers"].get("Access-Control-Allow-Origin", "")
    rec("SEC-F01", "CORS 白名单", "恶意来源不返回允许头", "Allow-Origin=%s" % allow, not allow)

    # F04 HSTS
    r = req("GET", "/")
    hsts = r["headers"].get("Strict-Transport-Security", "")
    rec("SEC-F04", "HSTS 响应头", "响应带 HSTS（TLS 由反代终结）", "HSTS=%s" % hsts[:60],
        bool(hsts), remark="INFO: HTTPS 跳转仍需 Nginx 配置")

    cleanup(admin)

    end = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    passed = sum(1 for x in RESULTS if x["result"] == "PASS")
    out = {"meta": {"system": "轻舟 LiteArk", "version": "V1.2.0-security-hardened",
                    "base_url": BASE, "start": START, "end": end, "total": len(RESULTS),
                    "passed": passed, "risk": sum(1 for x in RESULTS if x["result"] == "RISK")},
           "cases": RESULTS}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n===== RETEST: %d/%d PASS, %d RISK =====" % (passed, len(RESULTS), out["meta"]["risk"]))
    print("results ->", OUT)


if __name__ == "__main__":
    main()
