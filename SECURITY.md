# Security and privacy · 安全与隐私

The supported distribution is the latest public 3.6.x release. This is a **single-user desktop application**. Do not expose the loopback server to your LAN or the Internet, or place a live SQLite database on a shared network drive.

Report sensitive issues using [GitHub private vulnerability reporting](https://github.com/Cheeeer7/paper-studio/security/advisories/new). If unavailable, open an issue titled “Private contact requested” with no sensitive details. Provide only the affected release, OS, a synthetic reproduction, expected behavior and impact in the private channel. Do not attach a working library, real keys, cookies or third-party documents.

- Personal records, backups and old exports need filesystem protection. Local-first does not mean encrypted. On Windows, saved provider secrets use current-user DPAPI. Do not share your Windows account or profile.
- Mark sensitive papers as restricted **before** import. Reclassification does not recall prior exports or past requests. AI requests can send selected content, page images, instructions and quotes to the configured service; external DOI lookups also use the network. Review provider retention policies and costs before enabling these features.
- Do not run unreviewed code or enable untrusted extensions. The web lesson is static and has no connected AI account. Desktop experiments require isolation. Failure to establish isolation must not cause host execution.
- Download unsigned executables only from the project release page. Verify checksums. Back up your library before upgrading. If a key was exposed, revoke it with its provider before reporting.

请使用上方私密报告入口。公开Issue只用于非敏感复现步骤；不要上传私人论文、登录信息、数据库、服务商配置或原始日志。首发版未购买代码签名，不要把SHA-256视为身份认证。
