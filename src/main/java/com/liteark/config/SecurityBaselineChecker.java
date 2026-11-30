package com.liteark.config;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

/** 启动安全自检：拒绝开发占位密钥进入生产，避免伪造 JWT。 */
@Slf4j
@Component
@RequiredArgsConstructor
public class SecurityBaselineChecker implements ApplicationRunner {
    private static final String LEGACY_DEV_SECRET = "liteark-dev-secret-change-me-in-production";

    private final LiteArkProperties props;
    private final Environment env;

    @Override
    public void run(ApplicationArguments args) {
        String secret = props.getJwtSecret();
        boolean dev = env.acceptsProfiles("dev") || props.isAllowDevJwtSecret();
        boolean bad = secret == null || secret.trim().length() < 32
                || LEGACY_DEV_SECRET.equals(secret) || secret.contains("CHANGE-ME");
        if (bad && !dev) {
            throw new IllegalStateException("liteark.jwt-secret 未配置或不安全：请设置 LITEARK_JWT_SECRET 为至少 32 字节的随机字符串");
        }
        if (bad) {
            log.warn("当前使用开发占位 JWT 密钥，仅限本机开发/测试；生产请设置 LITEARK_JWT_SECRET");
        } else {
            log.info("JWT 密钥安全自检通过");
        }
    }
}
