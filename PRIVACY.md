# SpaceTrend privacy policy

Applies to SpaceTrend 1.0.1 and later. Last changed: 31 December 2026.

**In short:** SpaceTrend works only on your own NAS. The developer receives no data, there is
no account, no advertising, no analytics and no network connection.

## 1. What is processed, and why

| Data | Purpose |
|---|---|
| Names, sizes and dates of folders and files in the shared folders **you** tick | Show what grew and why. Only folders down to three levels and large files are recorded |
| File numbers (inode) of large files | Recognize a file that was moved |
| Total and used space of the volumes | Estimate when a volume fills up |
| Your settings: ticked folders, scan time, limits | Run the daily scan |
| Time, result and number of files of each scan in the system journal | Find faults. The journal entries contain no folder or file names |

SpaceTrend never opens the contents of files. It does not record who uses it. The TOS session
cookie and security token are only checked for each request and never stored. The browser
remembers the chosen page language in its own storage (`spacetrend-language`).

Folder and file names can contain personal information. Everything is used only for the
purposes above, on the instruction of the person who ticks the folders.

## 2. Where it is stored and how long

Everything lies in `/usr/local/spacetrend/data/` on the volume where you installed the app.

| Data | Kept for |
|---|---|
| Folder sizes, large files and scan results | 180 days, then deleted automatically; earlier if the database would exceed 200 MB |
| Daily volume readings | 800 days, then deleted automatically |
| Settings | Until you change or delete them |
| Entries in the system journal | As long as TOS keeps its journal |

Unticking a folder stops new readings; its older ones expire after the time above unless you
delete them earlier. The newest completed scan is kept until a newer one replaces it.

## 3. Your rights and how to use them

- **See** the data: everything recorded is shown in the app.
- **Restrict or object**: untick folders in Settings, or withdraw the read permission of the
  user `spacetrend` in the TOS Control Panel. Scanning is voluntary: nothing is ticked at first.
- **Correct**: rename or move the files; the next scan records the new state.
- **Delete**: see section 6.
- **Take along**: an administrator can copy the database file `spacetrend.db` (SQLite).

You use these rights directly on your NAS, without asking the developer, who has no access to
your data. If somebody else runs the NAS, please contact that administrator. Rights under the
law of your country, such as a complaint to a data protection authority, are not affected.

## 4. Security

- The service runs as its own user `spacetrend` without administrator rights. It can read only
  shared folders for which an administrator gave it read permission.
- Data folder: open to this user only (mode 700), database: mode 600.
- No network port, no outgoing connection; the system blocks every internet socket of the service.
- The page is reached only through the TOS sign-in; requests without a session and security
  token are refused.
- Everyone who may open SpaceTrend can see folder and file names from the ticked folders. Give
  access only to people who may see them. By default only administrators can open it.

## 5. Sharing with third parties

None. No data is sold, passed on, sent to the developer, TerraMaster or anyone else, or
transferred to other countries. SpaceTrend contains no third-party components that collect data.

## 6. How to delete the data

- **In the app:** Settings > Privacy > "Delete all history and settings". Effective at once and final.
- **By removing the app** in the TOS App Center: the history, settings, logs and program files are
  deleted. An update keeps them.
- Your own files are never changed or deleted.
- Backups or snapshots of the volume that you made yourself are not affected; delete them in TOS.

## 7. Children, changes and contact

SpaceTrend is a tool for people who manage a NAS and is not directed at children. Changes to
this policy are published here and in the [changelog](CHANGELOG.md) together with a new version.
Questions and requests: https://github.com/spacetrend-app/spacetrend/issues (public; please do
not post personal data there).

---

# SpaceTrend 隐私政策（简体中文）

适用于 SpaceTrend 1.0.1 及以后版本。最近修改：2026 年 12 月 31 日。

**概要：** SpaceTrend 只在你自己的 NAS 上运行。开发者收不到任何数据；没有账号、广告、统计分析，也不联网。

## 1. 处理哪些数据、为什么

| 数据 | 用途 |
|---|---|
| **你**勾选的共享文件夹中，文件夹和文件的名称、大小、日期 | 显示哪里变大及原因。只记录三层以内的文件夹和大文件 |
| 大文件的文件编号（inode） | 识别被移动的文件 |
| 存储卷的总容量和已用空间 | 估算何时写满 |
| 你的设置：勾选的文件夹、扫描时间、各项界限 | 执行每日扫描 |
| 系统日志中每次扫描的时间、结果和文件数量 | 排查故障；日志中没有文件夹名或文件名 |

SpaceTrend 从不打开文件内容，也不记录谁在使用它。TOS 登录 Cookie 和安全令牌只在每次请求时核对，不保存。浏览器会在自己的存储中记住页面语言（`spacetrend-language`）。

文件夹名和文件名可能含有个人信息。所有数据只按勾选文件夹的人的指示，用于上述用途。

## 2. 存放位置和保留期限

全部数据都在安装应用的存储卷上，位于 `/usr/local/spacetrend/data/`。

| 数据 | 保留期限 |
|---|---|
| 文件夹大小、大文件和扫描结果 | 180 天后自动删除；数据库将超过 200 MB 时会更早删除 |
| 每日存储卷读数 | 800 天后自动删除 |
| 设置 | 直到你更改或删除 |
| 系统日志中的记录 | 由 TOS 的日志保留时间决定 |

取消勾选后不再产生新记录；旧记录按上述期限到期删除，你也可以提前删除。最近一次完成的扫描会保留到被新的扫描取代。

## 3. 你的权利和行使方法

- **查看：** 记录的内容都显示在应用中。
- **限制或反对：** 在“设置”中取消勾选，或在 TOS 控制面板中收回用户 `spacetrend` 的读取权限。扫描完全自愿，初始时没有勾选任何文件夹。
- **更正：** 重命名或移动文件后，下次扫描会记录新状态。
- **删除：** 见第 6 节。
- **带走：** 管理员可以复制数据库文件 `spacetrend.db`（SQLite 格式）。

这些权利可以直接在你的 NAS 上行使，不需要经过开发者，开发者也无法接触你的数据。如果 NAS 由他人管理，请联系该管理员。你所在地法律赋予的权利（例如向数据保护机构投诉）不受影响。

## 4. 安全措施

- 服务以独立用户 `spacetrend` 运行，没有管理员权限，只能读取管理员授予只读权限的共享文件夹。
- 数据文件夹只有该用户能打开（权限 700），数据库权限为 600。
- 不开放网络端口，不对外连接；系统会阻止该服务使用任何互联网套接字。
- 页面只能通过 TOS 登录访问；没有会话和安全令牌的请求会被拒绝。
- 凡是能打开 SpaceTrend 的用户，都能看到已勾选文件夹中的文件夹名和文件名，请只授权给可以看到这些名称的人。默认只有管理员能打开。

## 5. 与第三方共享

没有。数据不会出售或转交，不会发送给开发者、TerraMaster 或任何其他人，也不会传到其他国家或地区。SpaceTrend 不含收集数据的第三方组件。

## 6. 删除渠道

- **在应用内：** 设置 > 隐私 >“删除全部历史和设置”，立即生效，无法恢复。
- **卸载应用：** 在 TOS 应用中心卸载时，历史、设置、日志和程序文件都会删除；更新版本时会保留。
- 你自己的文件从不会被更改或删除。
- 你自己做的存储卷备份或快照不受影响，请在 TOS 中删除。

## 7. 儿童、变更和联系方式

SpaceTrend 面向管理 NAS 的用户，不针对儿童。政策变更会随新版本在本页和[更新日志](CHANGELOG.md)中公布。问题和请求：https://github.com/spacetrend-app/spacetrend/issues （公开页面，请勿在其中填写个人数据）。
