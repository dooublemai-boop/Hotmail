# Hotmail 账号管理

一个面向 Windows 的 Hotmail / Outlook 邮箱管理工具。

它支持批量导入账号文本、识别账号信息、在本地启动可视化管理页面，并尝试通过多种认证方式读取邮件内容。

## 功能概览

- 批量导入账号文本
- 支持拖拽 `.txt`、`.csv`、`.log` 文件
- 支持手动粘贴账号内容
- 自动识别邮箱、密码、密钥、OAuth2 token、Graph token、refresh token
- 去重并显示未识别行
- 图形化表格查看账号状态
- 邮件弹窗预览
  - 左侧邮件列表
  - 右侧正文预览
  - 支持 `HTML / 纯文本` 切换
- 支持打包为免安装 `.exe`

## 当前支持的读取方式

程序会按下面的顺序尝试读取邮件：

1. `refresh_token + client_id`
   - 先尝试换取 `Graph Mail.Read` 访问令牌
   - 如果 Graph 失败，再回退尝试 `IMAP.AccessAsUser.All`
2. `Graph access token`
   - 直接调用 Microsoft Graph 读取邮件
3. `OAuth2 token`
   - 通过 IMAP `XOAUTH2` 读取邮件
4. 传统 IMAP 登录
   - 使用邮箱 + 密码 / 密钥

说明：

- 由于微软已经逐步限制 Basic Auth，传统 IMAP 登录对很多 Hotmail / Outlook.com 账号可能失效。
- 如果账号已经有 Graph / OAuth2 / refresh token，建议优先使用令牌方式。

## 支持的导入格式

### 1. 基础格式

```text
邮箱----密码
邮箱----密码----密钥
邮箱:密码:密钥
邮箱 密码 密钥
```

### 2. 带访问令牌

```text
邮箱----密码----OAuth2Token
邮箱----密码----密钥----OAuth2Token----GraphToken
```

### 3. 当前常见四段格式

```text
邮箱----密码----client_id----refresh_token
```

例如：

```text
someone@hotmail.com----your_password----xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx----M.C...
```

## 运行方式

### 方式一：直接运行免安装版

双击：

```text
Hotmail账号管理.exe
```

程序会自动：

- 启动本地服务
- 打开浏览器页面
- 优先使用 Chrome；如果没有 Chrome，则使用系统默认浏览器

### 方式二：源码运行

进入项目目录后执行：

```powershell
python app.py
```

然后访问：

```text
http://127.0.0.1:5000/
```

### 方式三：一键启动脚本

双击：

```text
start_hotmail.bat
```

## 打包发布

如果你要重新打包 `.exe`，使用：

```powershell
build_release.bat
```

当前项目通过 `PyInstaller` 的 `spec` 文件进行打包：

- `Hotmail账号管理.spec`

## 项目结构

```text
app.py                  Flask 后端
templates/index.html    前端页面
start_hotmail.pyw       Windows 启动入口
start_hotmail.bat       一键启动脚本
build_release.bat       一键打包脚本
Hotmail账号管理.spec      PyInstaller 打包配置
generate_icon.py        图标生成脚本
app_icon.ico            应用图标
```

## 注意事项

- 读取邮件依赖微软接口或 Outlook IMAP 服务可用
- 如果 refresh token 已过期，程序无法自动读取邮件
- 如果 client_id 没有对应资源权限，微软会返回授权错误
- 如果页面导入正常但读取失败，优先检查：
  - 令牌是否过期
  - 令牌的目标资源是否正确
  - 是否具备 `Mail.Read` 或 `IMAP.AccessAsUser.All`

## 已知情况

- 部分 Hotmail / Outlook.com 账号不再支持 Basic IMAP 登录
- 某些 refresh token 只能兑换指定资源的 access token，不能混用
- 如果本地已有旧版服务占用 `5000` 端口，启动器会优先复用或重启该服务

## License

当前仓库未单独附带 License 文件，如需开源发布，建议补充 `LICENSE`。
