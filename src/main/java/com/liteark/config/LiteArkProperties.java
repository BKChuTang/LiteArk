package com.liteark.config;

import lombok.Data;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import javax.annotation.PostConstruct;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

@Data
@Component
@ConfigurationProperties(prefix = "liteark")
public class LiteArkProperties {
    private String dataDir = "./data";
    private String filesDir = "./data/files";
    private String tempDir = "./data/temp";
    private String jwtSecret = "liteark-dev-secret-change-me-in-production";
    /** TOTP 密钥与恢复码哈希的主密钥；留空时由 jwtSecret 派生，生产建议单独配置 */
    private String totpMasterKey = "";
    private long jwtExpireMs = 604800000L;
    private long maxFileSize = 2147483648L;
    private long defaultQuota = 21474836480L;
    private String conflictStrategy = "rename";
    private boolean adminIpWhitelistEnabled = false;
    private List<String> adminIpWhitelist = new ArrayList<>();
    /** CORS 允许的来源，默认同源。跨域部署时显式配置完整 origin。 */
    private List<String> corsAllowedOrigins = new ArrayList<>(java.util.Arrays.asList(
            "http://localhost:5173", "http://127.0.0.1:5173"));
    /** 仅当直连客户端命中可信代理 CIDR 时才读取 X-Forwarded-For/X-Real-IP */
    private boolean trustedProxyEnabled = false;
    private List<String> trustedProxyCidrs = new ArrayList<>();
    /** 设备信任 Cookie 是否带 Secure 属性（生产 HTTPS 必须为 true） */
    private boolean secureCookies = true;
    /** 开发环境显式允许使用内置 JWT 密钥；生产必须 false */
    private boolean allowDevJwtSecret = false;

    /**
     * 目录配置统一转成绝对路径。
     * <p>默认配置为相对路径（./data），而 MultipartFile#transferTo 对相对路径的 File
     * 会按 Servlet 容器的 multipart 临时目录解析，导致上传落盘到
     * {tomcat-work}/data/files/... 并抛 FileNotFoundException。转绝对路径可避免该问题。
     */
    @PostConstruct
    public void normalizeDirs() {
        dataDir = absolute(dataDir);
        filesDir = absolute(filesDir);
        tempDir = absolute(tempDir);
        com.liteark.util.ClientUtil.configure(this);
    }

    private static String absolute(String p) {
        if (p == null || p.trim().isEmpty()) return p;
        Path path = Paths.get(p.trim());
        return (path.isAbsolute() ? path : path.toAbsolutePath()).normalize().toString();
    }
}
