# 发布与应用更新

版本定义在 `app/build.gradle.kts`。日常 `assembleDebug`、调试和测试不递增 versionCode。应用只比较 versionCode；versionName 用于展示，可以不变。同版本修复必须使用更高构建号。关于页同时展示版本、构建号和 Git commit。

## 检查更新

入口为设置 → 关于 → 检查更新。启动或 Activity 进入前台时自动检查，每 24 小时至多发起一次（失败也记录请求发起时间；系统时间倒退时允许重新检查）。手动检查立即开始，已有请求则复用该请求，不受间隔或跳过限制。请求运行于进程级单线程执行器，连接/读取超时各 10 秒，响应有大小上限；Activity 暂停时关闭弹窗并移除 UI 回调，网络线程不持有 Activity，结果可在返回前台后处理。没有后台调度、常驻检查服务或推送。

仓库从 origin 在构建时推导，本项目为 `w8y56f/pinshot`。公开 GitHub API `/repos/<owner>/<repo>/releases/latest` 获取最新正式 Release，从 Assets 的 update.json 读取元数据，说明取 Release 正文。仅用 HTTPS，不嵌入 Token，INTERNET 为普通权限。GitHub 网络不可达会导致失败，无镜像/服务器。自动失败静默；手动显示无正式 Release、限流、超时、连接失败、缺失/无效元数据、安装包未就绪或系统不兼容，并允许重试。

更新弹窗展示版本、构建号、说明；同名版本标记“修复构建”。跳过按构建号记录，只屏蔽该构建自动提醒。下载按钮打开对应 Release 页面，由用户下载 APK 并确认安装，不做应用内下载或安装。客户端检查必需字段、APK 附件状态/大小、minSdk，并在 GitHub 提供 asset digest 时核对 SHA-256；不下载 APK 做客户端校验，发布脚本负责完整校验。

**此前没有检查更新功能的旧版，需要用户先手动安装一次带此功能的新包。** 1.1.0 起 Release 附带 update.json；检查不含元数据的历史 Release 时，手动检查明确提示元数据缺失，自动检查保持安静。

## 发布命令与授权

遵循 `.agents/skills/pinshot-release/SKILL.md`。脚本不会提交或推送代码/版本 Tag。真实发布前按原规则获取待提交变更的批准；用户已授权相同变更时不重复询问。仅打包不意味着允许发布。下面的 publish 会修改 GitHub，只有明确发布授权后才执行。

```sh
python3 scripts/release.py plan
python3 scripts/release.py prepare
# 如果修改了 versionCode：先审阅，并按既有授权规则提交全部发布代码，再重新 prepare。
python3 scripts/release.py prepare
# 经授权推送当前分支；首次版本创建并推送同名 annotated tag，已有版本保留原 Tag。
python3 scripts/release.py publish --notes app/build/release/changes.md
```

`plan` 只读 GitHub，下载历史 APK 到本地忽略目录用于回溯。`prepare` 优先复用高于历史的未发布构建号，否则写入 max(history)+1 后停止，等变更提交后再构建。所有历史 Release APK 均使用 aapt/apksigner 提取并验证实际 code、包名、minSdk、签名；没有 update.json 的历史版本兼容读取 APK，无法确定就停止，不猜测。历史元数据存在时还核对其与 APK 一致。

构建输出位于被忽略的 `app/build/release/`，不将 update.json 放进源码：

```json
{
  "versionCode": 1003,
  "versionName": "1.0.2",
  "minSdk": 30,
  "apkName": "pinshot-1.0.2-1003.apk",
  "sha256": "<实际 APK 的 64 位 SHA-256>",
  "commit": "<完整 40 位构建提交>"
}
```

脚本从实际 APK 提取版本、包名、最低系统版本；校验 debug 签名与每个历史 APK 一致，计算 SHA-256，验证构建期间 HEAD/工作区未改变。当前使用 Android Debug key，不是生产签名；跨电脑的 debug 密钥可能不同，不能擅自换密钥。首次版本 Tag 使用已有规则，即 versionName 本身，不加 v（历史 v0.9.0 保留）。原 Tag 指向首次发布代码，修复包实际提交写入元数据及说明。修复继续使用原 Release。

发布时先上传含版本与构建号的新 APK，再替换 update.json，下载线上二者核对后将 Release 设为最新正式版本，最后删除旧 APK。首次 Release 先创建 draft。不可变 Release 直接停止。已有同名 APK 只有 GitHub digest 与准备好的二进制完全一致才复用，禁止覆盖不同构建。元数据替换存在短暂不可用窗口，此时客户端静默失败或手动提示重试。

## 重试与并发

保留 `prepared.json`、APK 和 update.json，重试原命令复用同一已验证二进制，不重复增加 code。源码、提交、APK/hash 有变化则停止并处理为新构建。发布只允许一个进程：共同 Git 目录本地文件锁加 GitHub 原子创建的 `pinshot-release-lock` 分支。跨机器也会互斥。正常退出自动删除远端锁；崩溃后需先确认没有活动发布者，检查该分支提交，再显式删除陈旧锁后重试。不要自动删除/移动版本 Tag。

上传 APK 后失败：旧包保留，重试会复用新包。替换元数据后失败：线上可能已看到新包，重试验证并完成说明/最新标记及清理。清理失败：新包和元数据已可用，重试清理即可。准备记录丢失但同构建已上传时，不猜测或覆盖；先恢复原准备记录和二进制，无法恢复就准备更高构建号。脚本只能协调使用该脚本的发布者，发布期间不要手动并行改动 Release。

## 验证

```sh
./gradlew :app:assembleDebug :app:testDebugUnitTest :app:lintDebug --console=plain
python3 -m unittest discover -s scripts -p 'test_*.py'
```

策略与元数据测试覆盖相同/更低/更高 code、同名修复、24 小时间隔、跳过/手动覆盖/后续构建、错误元数据/附件/网络异常和 minSdk。发布测试使用模拟 GitHub，验证构建号复用、附件冲突、上传→元数据→验证→清理顺序及验证失败时保留旧 APK。真实发布前还应在设备上验证：用同签名高 code APK 覆盖安装，确认现有数据保留；手动/自动线上检查、跳过及浏览器下载链路。发布写操作仅在用户明确授权时执行。

## 初始实现验证记录（2026-12-14，发布前）

- Debug assemble、26 项 JVM 单元测试通过；Lint 为 0 errors / 20 warnings（包含项目既有依赖/弃用提示，以及为持久化检查时间主动使用 commit 的提示）。修复了现有 TextPinRenderer 的 WrongConstant：改用 LineBreaker 对应常量。
- 6 项发布脚本测试通过，覆盖递增/复用、不同附件拒绝覆盖、上传与清理顺序、失败保留旧包、APK 版本与签名防护、不可变 Release 和远端锁冲突。
- 对实际仓库执行只读 plan，读取历史 Release APK 后得到下一发布 code 1003；Gradle 仍保留 1.0.2 / 1002，日常验证构建没有递增。
- 用 aapt/apksigner 读取本次 Debug APK：包名 dev.stone.pinshot、minSdk 30；签名证书 SHA-256 为 `15bd9ab04a2636534e52af9c7869163483c94ce85765454ad7e5b27c418c950c`，与线上 1.0.2 APK 一致。当前工作区未提交，验证 APK 带 dirty 标记，不作为发布产物。
- adb 无设备/模拟器，未验证覆盖安装保留数据、实际设备弹窗和浏览器下载。线上最新版没有 update.json，尚无法完成设备上的成功更新检查；没有执行发布写操作。发布上传/替换/清理流程通过模拟测试验证。

## 1.1.0 发布准备（2026-12-14）

用户已授权提交、推送及发布。versionName 为 1.1.0；发布脚本回溯历史 APK 后将 versionCode 从 1002 递增至 1003。此配置的 Debug 构建、26 项 JVM 测试及 Lint 通过，6 项发布脚本测试通过。发布包从干净提交重新准备，签名继续沿用历史 Debug key；APK 和 update.json 仅生成于忽略的输出目录。设备验证仍受限于 adb 无连接设备，覆盖安装保留数据尚未验证。

### 草稿发布恢复

GitHub 的按 Tag 查询接口可能不返回草稿；脚本从 Release 列表解析新草稿，并使用 Release ID 查询附件。1.1.0 首次尝试已创建草稿和 Tag、尚未上传附件时发现此问题；修正发布工具后复用空草稿及未发布 code 1003，保留原 Tag。实际构建提交以 update.json 和发布说明为准。
