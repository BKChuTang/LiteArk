package com.liteark.util;

import com.liteark.config.LiteArkProperties;
import com.liteark.entity.User;
import com.liteark.service.SecurityNonceService;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.SignatureAlgorithm;
import io.jsonwebtoken.security.Keys;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.security.Key;
import java.util.Date;
import java.util.UUID;

@Component
@RequiredArgsConstructor
public class JwtUtil {
    public static final String ISSUER = "liteark";
    private final LiteArkProperties props;
    private final SecurityNonceService nonces;

    private Key key() {
        return Keys.hmacShaKeyFor(props.getJwtSecret().getBytes(StandardCharsets.UTF_8));
    }

    /** 正式令牌：携带签发者、唯一编号与用户令牌版本。 */
    public String generate(User u) {
        return Jwts.builder()
                .setSubject(String.valueOf(u.getId()))
                .claim("username", u.getUsername())
                .claim("iss", ISSUER)
                .claim("jti", UUID.randomUUID().toString().replace("-", ""))
                .claim("tv", u.getTokenVersion() == null ? 0 : u.getTokenVersion())
                .setIssuedAt(new Date())
                .setExpiration(new Date(System.currentTimeMillis() + props.getJwtExpireMs()))
                .signWith(key(), SignatureAlgorithm.HS256)
                .compact();
    }

    /** 二次验证中间态令牌：仅能用于验证码校验接口，一次性消费。 */
    public String generatePending(User u) {
        String nonce = nonces.issue(SecurityNonceService.TOTP_PENDING, u.getId(), 300);
        return Jwts.builder()
                .setSubject(String.valueOf(u.getId()))
                .claim("username", u.getUsername())
                .claim("purpose", "totp")
                .claim("iss", ISSUER)
                .claim("jti", nonce)
                .setIssuedAt(new Date())
                .setExpiration(new Date(System.currentTimeMillis() + 5 * 60 * 1000L))
                .signWith(key(), SignatureAlgorithm.HS256)
                .compact();
    }

    /** 短期下载/预览票据：仅用于 query token 场景，5 分钟有效。 */
    public String generateDownloadTicket(User u) {
        String nonce = nonces.issue(SecurityNonceService.DOWNLOAD_TICKET, u.getId(), 300);
        return Jwts.builder()
                .setSubject(String.valueOf(u.getId()))
                .claim("purpose", "download")
                .claim("iss", ISSUER)
                .claim("jti", nonce)
                .setIssuedAt(new Date())
                .setExpiration(new Date(System.currentTimeMillis() + 5 * 60 * 1000L))
                .signWith(key(), SignatureAlgorithm.HS256)
                .compact();
    }

    public boolean isPending(String token) {
        try {
            return "totp".equals(parse(token).get("purpose", String.class));
        } catch (Exception e) {
            return false;
        }
    }

    /** 校验并解析二次验证中间态令牌，过期或类型不符返回 null。 */
    public Claims parsePending(String token) {
        try {
            Claims c = parse(token);
            return "totp".equals(c.get("purpose", String.class)) ? c : null;
        } catch (Exception e) {
            return null;
        }
    }

    /** 解析下载票据：必须签名正确、签发者匹配、票据未过期且 nonce 有效。 */
    public Long downloadUserId(String token) {
        try {
            Claims c = parse(token);
            if (!"download".equals(c.get("purpose", String.class))) return null;
            Long uid = Long.valueOf(c.getSubject());
            if (!nonces.valid(c.get("jti", String.class), SecurityNonceService.DOWNLOAD_TICKET, uid)) return null;
            return uid;
        } catch (Exception e) {
            return null;
        }
    }

    public Claims parse(String token) {
        Claims c = Jwts.parserBuilder().setSigningKey(key()).build().parseClaimsJws(token).getBody();
        if (!ISSUER.equals(c.get("iss", String.class))) throw new IllegalArgumentException("令牌签发者不匹配");
        return c;
    }

    public Long userId(String token) {
        return Long.valueOf(parse(token).getSubject());
    }

    public int tokenVersion(String token) {
        Object v = parse(token).get("tv");
        return v instanceof Number ? ((Number) v).intValue() : -1;
    }
}
