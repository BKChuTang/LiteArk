package com.liteark.service;

import com.liteark.common.BizException;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;

/** 统一认证失败计数与临时锁定：登录 / 恢复码 / 分享密码 / 注册共用。 */
@Service
@RequiredArgsConstructor
public class RateLimitService {
    public static final String LOGIN = "login";
    public static final String RECOVERY = "recovery";
    public static final String SHARE_PASSWORD = "share_password";
    public static final String REGISTER = "register";

    private final JdbcTemplate jdbc;

    /** 校验是否处于锁定窗口，锁定中直接抛业务异常。 */
    public void ensureAllowed(String scope, String target, String ip) {
        long now = now();
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT locked_until FROM auth_attempt WHERE scope=? AND target=? AND ip=?",
                scope, safe(target), safe(ip));
        if (!rows.isEmpty()) {
            Object v = rows.get(0).get("locked_until");
            long until = v instanceof Number ? ((Number) v).longValue() : 0;
            if (until > now) {
                throw new BizException(429, "尝试次数过多，请 " + ((until - now + 59) / 60) + " 分钟后再试");
            }
        }
    }

    /** 记录一次失败；达到阈值后锁定。 */
    public void recordFailure(String scope, String target, String ip) {
        long now = now();
        int max = configInt("auth_max_attempts", 5);
        int minutes = configInt("auth_lock_minutes", 15);
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT failed_count FROM auth_attempt WHERE scope=? AND target=? AND ip=?",
                scope, safe(target), safe(ip));
        int failed = 1;
        long locked = 0;
        if (!rows.isEmpty()) {
            Object v = rows.get(0).get("failed_count");
            failed = (v instanceof Number ? ((Number) v).intValue() : 0) + 1;
            if (failed >= max) locked = now + minutes * 60L;
            jdbc.update("UPDATE auth_attempt SET failed_count=?, locked_until=?, updated_at=datetime('now','localtime') "
                            + "WHERE scope=? AND target=? AND ip=?",
                    failed, locked, scope, safe(target), safe(ip));
        } else {
            if (failed >= max) locked = now + minutes * 60L;
            jdbc.update("INSERT INTO auth_attempt(scope,target,ip,failed_count,locked_until) VALUES(?,?,?,?,?)",
                    scope, safe(target), safe(ip), failed, locked);
        }
    }

    /** 认证成功后清除该维度计数。 */
    public void clear(String scope, String target, String ip) {
        jdbc.update("DELETE FROM auth_attempt WHERE scope=? AND target=? AND ip=?", scope, safe(target), safe(ip));
    }

    /** 分享链接被封锁时用于展示剩余时间（秒），0 表示未锁定。 */
    public long lockedSeconds(String scope, String target, String ip) {
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT locked_until FROM auth_attempt WHERE scope=? AND target=? AND ip=?",
                scope, safe(target), safe(ip));
        if (rows.isEmpty()) return 0;
        Object v = rows.get(0).get("locked_until");
        long until = v instanceof Number ? ((Number) v).longValue() : 0;
        return Math.max(0, until - now());
    }

    private int configInt(String key, int def) {
        try {
            List<Map<String, Object>> rows = jdbc.queryForList(
                    "SELECT config_value FROM system_config WHERE config_key=?", key);
            return rows.isEmpty() ? def : Integer.parseInt(String.valueOf(rows.get(0).get("config_value")));
        } catch (Exception e) {
            return def;
        }
    }

    private static String safe(String s) {
        return s == null ? "" : s.length() > 200 ? s.substring(0, 200) : s;
    }

    private static long now() {
        return System.currentTimeMillis() / 1000;
    }
}
