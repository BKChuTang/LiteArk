package com.liteark.util;

import com.liteark.config.LiteArkProperties;

import javax.servlet.http.HttpServletRequest;
import java.util.List;

/** 识别访问端类型与 IP（需求 §8.7 审计日志含 IP 与 UA）。 */
public final class ClientUtil {

    private ClientUtil() {}

    private static LiteArkProperties props;

    /** 由 LiteArkProperties 初始化时注入，避免各处静态调用重复传参。 */
    public static void configure(LiteArkProperties p) { props = p; }

    public static String ip(HttpServletRequest req) {
        String remote = normalizeIp(req.getRemoteAddr());
        if (props != null && props.isTrustedProxyEnabled() && trustedProxy(remote)) {
            String ip = req.getHeader("X-Forwarded-For");
            if (ip == null || ip.isEmpty() || "unknown".equalsIgnoreCase(ip)) {
                ip = req.getHeader("X-Real-IP");
            }
            if (ip != null && !ip.isEmpty() && !"unknown".equalsIgnoreCase(ip)) {
                if (ip.contains(",")) ip = ip.split(",")[0].trim();
                return normalizeIp(ip);
            }
        }
        return remote;
    }

    /** 仅信任明确配置的代理网段；默认不读取任何转发头。 */
    private static boolean trustedProxy(String ip) {
        if (ip == null || ip.isEmpty() || props == null) return false;
        List<String> cidrs = props.getTrustedProxyCidrs();
        if (cidrs == null || cidrs.isEmpty()) return false;
        for (String raw : cidrs) {
            String cidr = raw == null ? "" : raw.trim();
            if (cidr.isEmpty()) continue;
            if (cidr.equals(ip)) return true;
            if (cidr.contains("/") && cidr.startsWith(ip.substring(0, Math.min(ip.length(), cidr.indexOf('/'))))) {
                if (ipv4InCidr(ip, cidr)) return true;
            }
        }
        return false;
    }

    private static boolean ipv4InCidr(String ip, String cidr) {
        try {
            String[] parts = cidr.split("/");
            int prefix = Integer.parseInt(parts[1]);
            long mask = prefix == 0 ? 0 : (0xffffffffL << (32 - prefix)) & 0xffffffffL;
            return (ipv4(ip) & mask) == (ipv4(parts[0]) & mask);
        } catch (Exception e) {
            return false;
        }
    }

    private static long ipv4(String s) {
        String[] p = s.split("\\.");
        if (p.length != 4) throw new IllegalArgumentException(s);
        long v = 0;
        for (String part : p) v = (v << 8) | (Integer.parseInt(part) & 0xff);
        return v;
    }

    /**
     * 统一成 IPv4 可读形式，避免日志里出现 {@code 0:0:0:0:0:0:0:1} 这类本机回环写法。
     */
    public static String normalizeIp(String raw) {
        if (raw == null) return "";
        String ip = raw.trim();
        if (ip.isEmpty()) return "";

        if (ip.startsWith("[")) {
            int end = ip.indexOf(']');
            if (end > 0) ip = ip.substring(1, end);
        }

        String lower = ip.toLowerCase();
        if ("::1".equals(lower) || "0:0:0:0:0:0:0:1".equals(lower) || "::0.0.0.1".equals(lower)) {
            return "127.0.0.1";
        }

        for (String prefix : new String[]{"::ffff:", "0:0:0:0:0:ffff:", "0000:0000:0000:0000:0000:ffff:"}) {
            if (lower.startsWith(prefix)) {
                String tail = ip.substring(prefix.length());
                if (tail.contains(".")) return tail;
                String v4 = hexToIpv4(tail);
                return v4 == null ? ip : v4;
            }
        }

        if (ip.matches("\\d{1,3}(\\.\\d{1,3}){3}:\\d+")) {
            return ip.substring(0, ip.lastIndexOf(':'));
        }
        return ip;
    }

    private static String hexToIpv4(String hexPair) {
        String[] parts = hexPair.split(":");
        if (parts.length != 2) return null;
        try {
            int hi = Integer.parseInt(parts[0], 16);
            int lo = Integer.parseInt(parts[1], 16);
            return ((hi >> 8) & 0xFF) + "." + (hi & 0xFF) + "." + ((lo >> 8) & 0xFF) + "." + (lo & 0xFF);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    public static String ua(HttpServletRequest req) {
        String ua = req.getHeader("User-Agent");
        return ua == null ? "" : ua.length() > 300 ? ua.substring(0, 300) : ua;
    }

    /** PC / Mobile：按 UA 关键字判断（UA 仅作兜底，主判断由前端传 client_type） */
    public static String clientType(HttpServletRequest req) {
        String explicit = req.getHeader("X-Client-Type");
        if ("PC".equalsIgnoreCase(explicit) || "Mobile".equalsIgnoreCase(explicit)) {
            return explicit.toUpperCase();
        }
        String ua = ua(req).toLowerCase();
        if (ua.contains("mobile") || ua.contains("iphone") || ua.contains("android")
                || ua.contains("ipad") || ua.contains("harmony")) {
            return "Mobile";
        }
        return "PC";
    }
}
