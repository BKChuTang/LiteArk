package com.liteark.config;

import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;

/** 后台可写系统配置键白名单，防止任意键污染配置表。 */
public final class ConfigKeys {
    private ConfigKeys() {}

    private static final Set<String> ALLOWED = Collections.unmodifiableSet(new LinkedHashSet<>(Arrays.asList(
            "site_name", "default_quota", "max_file_size",
            "chunk_size_pc", "chunk_size_mobile", "conflict_strategy",
            "upload_concurrency_pc", "upload_concurrency_mobile",
            "default_share_expire", "recycle_retention_days", "log_retention_days",
            "online_edit_enabled", "edit_ext_whitelist", "office_preview_enabled",
            "totp_global_enabled", "totp_max_attempts", "totp_lock_minutes",
            "totp_window", "totp_recovery_count", "totp_disable_policy",
            "trusted_device_ttl_days", "registration_enabled",
            "auth_max_attempts", "auth_lock_minutes"
    )));

    public static boolean allowed(String key) {
        return key != null && ALLOWED.contains(key);
    }
}
