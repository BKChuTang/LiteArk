# 轻舟 LiteArk V1.2.0 · 直接部署包

单 fat jar 交付的私有网盘。前端已内嵌在 jar 中，目标机器**只需 JDK 1.8**，无需 Maven、Node、Nginx，也无需联网拉依赖。

**V1.2.0 包含两项重点能力：**

1. **登录二次验证（TOTP）**：兼容 Google Authenticator / Microsoft Authenticator 等标准验证器；支持三级管控、信任设备、一次性恢复码、管理员应急重置与审计。默认关闭，不影响存量账号登录。
2. **安全加固**：依据安全测试报告修复全部 17 项风险。会话令牌支持即时失效（改密/重置/禁用/登出），信任设备改为服务端签名 Cookie，登录/注册/恢复码/分享密码统一限流，分享口令哈希存储，CORS 白名单、可信代理、异常脱敏、HSTS 均已生效。

## 1. 环境要求

- **JDK 1.8（必须）**；高版本 JDK 可能出现兼容性问题。
- 建议 2 核 2GB 以上内存，磁盘空间按实际文件量规划。
- 端口默认 `8080`，可用环境变量 `LITEARK_PORT` 修改。
- 启用二次验证时，建议通过 HTTPS 访问，并确保服务器时间已同步 NTP（TOTP 依赖时间窗口）。

## 2. 快速启动

```bash
# Linux / macOS
chmod +x start.sh
./start.sh

# Windows
start.bat

# 也可直接运行
java -jar liteark.jar
```

浏览器访问：

| 入口 | 地址 |
|---|---|
| 前台网盘 | http://服务器IP:8080/ |
| 管理后台 | http://服务器IP:8080/admin/overview |
| 二次验证输入页 | http://服务器IP:8080/totp |
| 强制改密页 | http://服务器IP:8080/change-password |
| 免登录分享页 | http://服务器IP:8080/s/{分享令牌} |

## 3. 默认账号与安全（正式部署必做）

- 管理员：`admin / admin123`
- 演示用户：`demo / 123456`

**正式部署前请务必：**

1. **修改 JWT 密钥**：编辑 `conf/application.yml`，把 `jwt-secret` 改为长随机字符串（或设置环境变量 `LITEARK_JWT_SECRET`，如 `openssl rand -hex 32` 的输出）。**启动自检会拒绝开发占位密钥**，未替换将无法启动。
2. **保持 `allow-dev-jwt-secret: false` 与 `secure-cookies: true`**（外置配置模板已默认如此）。前者拒绝占位密钥，后者让信任设备 Cookie 带 Secure 属性，需配合 HTTPS。
3. **修改初始密码**：admin/admin123 与 demo/123456 必须更换；管理员可在后台「用户管理」重置，或由用户在强制改密页修改。
4. **设置二次验证主密钥**：如计划启用二次验证，单独设置 `LITEARK_TOTP_MASTER_KEY`（如 `openssl rand -hex 32` 的输出）；该主密钥用于加密验证器密钥与哈希恢复码，修改后已绑定用户需管理员重置。
5. **HTTPS 终结**：本包不内置 TLS，请在 Nginx 等反向代理层终结 TLS 并跳转 HTTP；如代理传递 `X-Forwarded-For` 给审计使用，需同时设置 `trusted-proxy-enabled: true` 并配置 `trusted-proxy-cidrs` 可信网段。
6. **跨域白名单**：仅当需要从其他域名携带凭证访问 API 时，设置 `LITEARK_CORS_ORIGINS`（如 `https://pan.example.com`）；留空即不允许跨域凭证请求。
7. 如不需要开放接口文档，保持 `springdoc.api-docs.enabled=false`（默认已关闭）。
8. 二次验证总开关默认关闭；在管理后台「系统配置」中开启后，用户才可在「账号安全」页自主绑定。
9. 认证失败阈值可在后台「系统配置」调整（`auth_max_attempts` / `auth_lock_minutes`），用于登录、注册、恢复码与分享密码的统一限流。

## 4. 数据与备份

- 所有数据集中在 `./data/`：SQLite 数据库 `liteark.db`、文件实体 `files/`、临时目录 `temp/`；日志在 `./logs/`。
- **备份只需打包 `data/` 与 `logs/`**；恢复时解压回同目录即可。
- 可通过 `LITEARK_DATA_DIR`、`LITEARK_FILES_DIR`、`LITEARK_TEMP_DIR` 指向外置存储。
- 二次验证新增三张表及用户字段，安全加固新增 `auth_attempt`、`security_nonce` 与用户令牌版本字段，均在启动时自动建表/迁移；无需手工执行 SQL。

## 5. 外置配置

`conf/application.yml` 存在时由启动脚本自动加载，覆盖 jar 内默认配置。全部配置项均可通过同名环境变量覆盖，常用：

| 环境变量 | 说明 | 默认 |
|---|---|---|
| `LITEARK_PORT` | 服务端口 | `8080` |
| `LITEARK_DATA_DIR` | 数据根目录 | `./data` |
| `LITEARK_JWT_SECRET` | JWT 签名密钥（生产必改） | 见配置文件 |
| `LITEARK_TOTP_MASTER_KEY` | 二次验证主密钥 | 空（由 JWT 密钥派生） |
| `LITEARK_MAX_FILE` | 单文件上传上限 | `2048MB` |
| `LITEARK_API_DOCS` | 是否开启接口文档 | `false` |
| `LITEARK_CORS_ORIGINS` | 允许携带凭证的跨域来源 | 空 |
| `LITEARK_TRUSTED_PROXY` | 是否信任代理转发头 | `false` |
| `LITEARK_TRUSTED_PROXY_CIDRS` | 可信代理网段 | `127.0.0.1/32` |

后台运行示例（Linux）：

```bash
nohup ./start.sh > /dev/null 2>&1 &
```

## 6. 升级说明

**从 V1.1 / 早期 V1.2.0 升级时请注意：**

1. 停止旧服务，备份 `data/` 与 `logs/`。
2. 用本包中的 `liteark.jar` 替换旧 jar；可保留原 `conf/application.yml` 与 `data/`、`logs/`，但建议按第 3 节核对安全配置。
3. **升级后所有旧登录令牌与存量信任设备立即失效，全部用户需重新登录**（会话版本机制生效）；建议安排维护窗口一次性完成。
4. 历史分享链接若使用明文口令，首次校验成功后会自动升级为哈希存储，无需人工干预。
5. 如需启用二次验证，补充 `LITEARK_TOTP_MASTER_KEY`，并在管理后台开启总开关。
6. 重新启动，数据库结构自动迁移；未启用二次验证的账号登录流程除重新登录外不变。

## 7. 目录结构

```
LiteArk-V1.2.0-deploy/
├── liteark.jar              # 可执行 fat jar（含前端）
├── start.sh / start.bat     # 启动脚本
├── conf/application.yml     # 外置配置模板（可选）
├── README.md                # 本说明
└── docs/                    # 功能、配置、权限、二次验证说明
```

详细配置项与二次验证管控策略见 `docs/配置说明.md` 与 `docs/二次验证功能说明.md`；安全加固内容与复测结论见项目仓库 `docs/安全加固复测报告.md`。
