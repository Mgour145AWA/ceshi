# 推送到 Git 仓库 & 宝塔导入指引

本目录是一个「Git 仓库就绪」目录：仓库根目录直接就是 `apphub/onebot-v11/`，
不含任何外层说明文件或 zip，克隆后可直接被宝塔识别。

## 目录结构（推送后仓库根）

```
apphub/
└── onebot-v11/
    ├── app.json
    ├── icon.png
    └── latest/
        ├── docker-compose.yml
        ├── .env
        ├── Dockerfile
        ├── requirements.txt
        ├── app/
        └── config/
```

> 关键：仓库根必须**直接**是 `apphub/onebot-v11/`，不能再多套一层（例如
> `bt-apphub-git-ready/apphub/...` 或 `repo/apphub/...` 之外的包装目录都不行）。
> 本目录已经是正确的层级，进入本目录执行 `git init` 即可，不要在其上层初始化。

## 一、推送到 Git 仓库

在本目录（`bt-apphub-git-ready/`）下打开终端，依次执行：

```bash
cd bt-apphub-git-ready

git init
git add .
git commit -m "chore: add onebot-v11 baota apphub template"

# 仓库地址用占位符，替换为你的真实 HTTPS 地址
git remote add origin <仓库地址>
git branch -M main
git push -u origin main
```

说明：

- `<仓库地址>` 占位，例如 `https://github.com/<你的账号>/<你的仓库>.git`，请按实际替换。
- 私有仓库：推送前按平台要求配置凭据（HTTPS 用个人访问令牌/用户名+密码，SSH 用密钥），
  不要在命令或文件里写明文密码。
- `.gitignore` 已忽略 `__pycache__/`、`*.pyc`、`.DS_Store`、`.env.local`、`*.log`。

## 二、宝塔面板导入（Git 仓库方式）

1. 登录宝塔面板 → **Docker** → **应用商店** → **更多** → **外部应用** → **导入应用**。
2. 选择 **Git 仓库** 方式。
3. 填入仓库 **HTTPS 地址**（即上面的 `<仓库地址>`）；私有仓库同时填写用户名 + 密钥
   （密钥指平台的个人访问令牌 / Access Token，不是登录密码）。
4. 分支保持默认 `main`（如平台默认分支为其它名称，请与推送分支一致）。
5. 宝塔解析到 `apphub/onebot-v11/app.json` 后，点击 **安装**，按提示填写域名、端口、
   CPU / 内存限制等参数。

## 常见问题

- **解析不到 app.json**：九成是目录层级错了——仓库根必须是 `apphub/onebot-v11/`，
  不能有额外的包装目录。
- **私有仓库拉取失败**：确认填的是 HTTPS 地址 + 用户名 + 访问令牌，令牌需具备仓库读取权限。
- **凭据安全**：所有 QQ 号 / APPID / Secret / 令牌均为占位，请勿写入代码后提交；
  生产环境用环境变量或密钥管理注入。

## 本机验证状态

上游框架工程已通过 6/6 冒烟测试及真实 uvicorn 启动验证。本机无 Docker，未实际构建镜像；
镜像构建将在宝塔服务端安装时完成。
