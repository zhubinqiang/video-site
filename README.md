# 本地 / 局域网视频点播网站（video-site）

一个轻量、开箱即用的个人视频点播网页。把 `.mp4` 视频放进 `videos/` 文件夹，就能在电脑和手机浏览器里流畅观看。

---

## 核心功能

- **自动扫描视频列表与子文件夹分类**：递归扫描 `videos/` 及子文件夹下的 `.mp4` 文件（自动跳过 `.` 开头的隐藏文件如 macOS `._*`），左侧支持按文件夹折叠/展开与搜索过滤。
- **支持外接硬盘 / 多目录挂载**：通过项目根目录的 `extra_dirs.txt` 引入外部文件夹（如外接 SSD），无需拷贝即可合并显示与播放。
- **HTTP Range 分段传输**：后端支持 `206 Partial Content` 分块流式传输，大视频也能秒开，拖动进度条不卡死。
- **断点续播**：利用浏览器 `localStorage` 自动记住每个视频上次看到第几秒，刷新或重开后接着播放。
- **自动连播与单集循环**：默认播完自动连播下一集；控制栏提供「单集循环」开关，开启后循环播放当前视频。
- **折叠式 7 档倍速**：平时收起为单个「倍速 1.0x」按钮，点击向上弹出 `0.5x`、`0.75x`、`1.0x`、`1.25x`、`1.5x`、`2.0x`、`3.0x`，适配手机端不溢出。
- **手机端长按临时加速**：在视频画面区域长按可临时开启 `2x` 倍速，松手即恢复原倍速（已拦截系统长按弹窗）。
- **画中画（PiP）**：支持一键缩成桌面小浮窗，边看视频边做其他事。
- **电脑端键盘快捷键**：
  - `空格`：播放 / 暂停
  - `←` / `→`：后退 / 前进 5 秒
  - `↑` / `↓`：音量加 / 减 10%
  - `F`：进入 / 退出全屏

---

## 本地开发运行（Mac / Linux）

1. **进入项目目录并创建虚拟环境**：
   ```bash
   cd video-site
   python3 -m venv .venv
   ```

2. **安装依赖**：
   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

3. **放入测试视频**：
   把 `.mp4` 文件放到项目根目录下的 `videos/` 文件夹中。

4. **启动本地服务**：
   ```bash
   .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   - 本机浏览器访问：`http://127.0.0.1:8000`
   - 同一 Wi-Fi 下的手机访问：`http://<你的电脑局域网IP>:8000`

### 挂载外接硬盘 / 多目录视频（可选）

如果视频放在外接 SSD 或电脑其他目录，不想拷贝到 `videos/`，可以在项目根目录新建 `extra_dirs.txt`（该文件已加入 `.gitignore`，不会提交到 Git）：

```text
# 每行写一个额外目录路径，支持 # 注释和空行
/Volumes/MySSD/剧集
~/Movies/公开课
```

- 路径不存在时（例如外接硬盘未插入）会自动跳过，不会报错。
- 额外目录会以它的文件夹名作为分类展示在左侧列表中，修改后在网页点击 **「刷新」** 即可生效。

---

## 视频目录摆放与命名规范

为了让列表分类清晰、集数排序正确，建议按以下结构摆放 `videos/`（或 `extra_dirs.txt` 挂载目录）中的文件：

```text
videos/
├── 电影/
│   ├── 盗梦空间.mp4
│   └── 大话西游之月光宝盒.mp4
└── 剧集/
    ├── 权力的游戏/                # 多季剧集：按 剧集/剧名/S01/S01E01.mp4 摆放
    │   ├── cover.jpg              # 可预留封面图（海报墙功能规划中/待上线）
    │   ├── S01/
    │   │   ├── S01E01.mp4
    │   │   ├── S01E02.mp4
    │   │   └── S01E10.mp4
    │   └── S02/
    │       └── S02E01.mp4
    └── 三国演义/                  # 单季剧集：可直接放在 剧集/剧名/ 下
        ├── cover.jpg              # 可预留封面图（海报墙功能规划中/待上线）
        ├── 01.mp4
        ├── 02.mp4
        └── 84.mp4
```

### 命名小贴士
1. **电影（单个视频）**：直接放在 `电影/` 下即可。
2. **多季剧集**：按 `剧集/剧名/S01/S01E01.mp4` 层级摆放，季号使用 `S01`、`S02` 等格式。
3. **单季剧集**：不必多建一层 `S01/`，直接放在 `剧集/剧名/01.mp4` 下即可。
4. **集数数字务必补零**：按字符串排序时，`E10` 会排在 `E2` 前面。100 集以内补两位（`E01`、`E02`…`E10` 或 `01`、`02`…`10`），**超过 100 集请补三位**（`001`、`002`…`100`）。
5. **封面图**：可在剧集目录（或电影同级目录）放入 `cover.jpg` / `poster.jpg`（也支持 `.jpeg` / `.png` / `.webp`），海报墙会自动加载；无封面时自动生成暗色渐变文字封面。
6. **自动识别「电影 / 剧集」目录关键词（不区分大小写）**：
   - **电影 / 合集目录**（里面的每个 `.mp4` 均拆分为独立电影卡片，支持多层嵌套）：`电影`、`Movie`、`Movies`、`Film`、`Films`、`合集`。
   - **剧集目录**（命中目录关键词、包含 `S01`/`S02` 等季子目录，或文件名含 `S01E01`、`E01`、`EP01`、`第01集`、纯数字 `01` 时合并为剧集卡片）：`剧集`、`电视剧`、`动漫`、`纪录片`、`TV`、`TV Shows`、`TV Series`、`Series`、`Documentary`、`Documentaries`。
   - 其余不属于剧集特征的文件夹，里面的视频默认各自作为独立「电影」卡片展示，并将文件夹路径作为分类标签。

### 批量生成视频封面（`scripts/gen_covers.sh`）

如果本地视频没有现成海报，可以使用附带的脚本批量截取 `600×900` 竖版 `.jpg` 封面（需提前安装 `ffmpeg` / `ffprobe`）：

```bash
# 指定目录批量生成（支持外接 SSD 或电影文件夹）
bash scripts/gen_covers.sh /Volumes/你的SSD/电影

# 不传参数时默认扫描当前目录
bash scripts/gen_covers.sh
```

- 自动跳过以 `.` 开头的隐藏文件以及已有同名封面（`.jpg` / `.jpeg` / `.png` / `.webp`）的视频，不会覆盖原图。
- 默认截取视频时长 **10%** 处（短于 10 秒取第 0 秒，时长读取失败回退至 30 秒），等比放大居中裁剪为 `600×900`。

---

## Ubuntu + Docker 部署指南（配合 GitHub & Portainer）

> 本项目默认配置将宿主机 **8888** 端口映射到容器内 **8000** 端口（避开 Portainer 常用的 8000/9000/9443 端口）。

### 方式一：在 Ubuntu 命令行直接使用 Docker Compose

1. **拉取代码**：
   ```bash
   git clone <你的GitHub仓库地址>
   cd video-site
   ```

2. **准备视频目录**：
   ```bash
   mkdir -p videos
   # 把你的 .mp4 视频上传到这个 videos/ 目录里
   ```

3. **构建并启动容器**：
   ```bash
   docker compose up -d --build
   ```

4. **放行防火墙端口（如果开启了 UFW）**：
   ```bash
   sudo ufw allow 8888
   ```

5. **访问网页**：
   在电脑或手机浏览器打开：
   ```text
   http://<Ubuntu_IP>:8888
   ```

---

### 方式二：通过 Portainer 拉取 GHCR 镜像部署（推荐）

每次推送代码到 GitHub `main` 分支后，GitHub Actions 会自动构建最新镜像并推送到：
`ghcr.io/zhubinqiang/video-site:latest`（需在 GitHub Packages 中确认该镜像包为 Public，公开包无需配置登录凭据即可直接拉取）。

1. 在 Ubuntu 上先建好存放视频的目录（例如 `/opt/video-site/videos`），把 `.mp4` 文件放进去。
2. 登录 Portainer 后台 → 左侧点击 **Stacks** → **Add stack**。
3. 填写名称（如 `video-site`），选择 **Web editor**，粘贴以下内容：
   ```yaml
   services:
     video-site:
       image: ghcr.io/zhubinqiang/video-site:latest
       container_name: video-site
       ports:
         - "8888:8000"
       volumes:
         - /opt/video-site/videos:/app/videos
       restart: unless-stopped
   ```
4. 点击 **Deploy the stack** 完成部署。
5. 确保 Ubuntu 防火墙已放行 `8888` 端口（`sudo ufw allow 8888`），然后浏览器访问 `http://<Ubuntu_IP>:8888`。

---

## 后续如何更新代码？

当你往 GitHub 推送了新代码后，按下面任意一种方式更新即可（`videos/` 里的视频挂载在宿主机，重建容器不会丢失）：

- **Portainer 更新（使用 GHCR 镜像时）**：
  1. 先到 GitHub 仓库的 **Actions** 页面确认最新一次 `Build and Push Docker Image` 已跑通（绿色对勾）。
  2. 打开 Portainer → 进入 `video-site` Stack（或容器详情页）→ 点击 **Update the stack** 并开启 **Re-pull image and redeploy**（重新拉取镜像并部署）。
- **命令行更新（源码构建方式时）**：
  ```bash
  cd video-site
  git pull
  docker compose up -d --build
  ```
