package com.liteark.service;

import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.UUID;

/** 一次性安全票据：TOTP 中间态令牌、下载/预览短期票据。 */
@Service
@RequiredArgsConstructor
public class SecurityNonceService {
    public static final String TOTP_PENDING = "totp_pending";
    public static final String DOWNLOAD_TICKET = "download_ticket";

    private final JdbcTemplate jdbc;

    /** 签发 nonce，返回唯一编号（写入 JWT jti 或票据）。 */
    public String issue(String purpose, Long userId, int ttlSeconds) {
        String nonce = UUID.randomUUID().toString().replace("-", "");
        jdbc.update("INSERT INTO security_nonce(nonce,purpose,user_id,expire_at) VALUES(?,?,?,?)",
                nonce, purpose, userId, System.currentTimeMillis() / 1000 + ttlSeconds);
        return nonce;
    }

    /** 原子消费：仅当未使用且未过期时生效。 */
    public boolean consume(String nonce, String purpose, Long userId) {
        if (nonce == null || nonce.isEmpty()) return false;
        long now = System.currentTimeMillis() / 1000;
        int n;
        if (userId == null) {
            n = jdbc.update("UPDATE security_nonce SET used=1 WHERE nonce=? AND purpose=? AND used=0 AND expire_at>=?",
                    nonce, purpose, now);
        } else {
            n = jdbc.update("UPDATE security_nonce SET used=1 WHERE nonce=? AND purpose=? AND user_id=? AND used=0 AND expire_at>=?",
                    nonce, purpose, userId, now);
        }
        return n > 0;
    }

    /** 下载票据允许同一文件在有效期内多次访问（预览 iframe 会重复请求），仅校验未过期。 */
    public boolean valid(String nonce, String purpose, Long userId) {
        if (nonce == null || nonce.isEmpty()) return false;
        long now = System.currentTimeMillis() / 1000;
        Integer n = jdbc.queryForObject(
                "SELECT COUNT(*) FROM security_nonce WHERE nonce=? AND purpose=? AND user_id=? AND expire_at>=?",
                Integer.class, nonce, purpose, userId, now);
        return n != null && n > 0;
    }

    public void purgeExpired() {
        jdbc.update("DELETE FROM security_nonce WHERE expire_at < ?", System.currentTimeMillis() / 1000);
    }
}
