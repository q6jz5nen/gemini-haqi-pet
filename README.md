# Gemini娘哈气小桌宠

一只趴在 Windows 任务栏边缘暗中观察的轻量化 Gemini 娘小桌宠。  
平时乖巧扒边、摸头呼噜摇尾巴——但如果你手欠一直戳她，她会一路害羞、炸毛、4 倍探头大哈气，最后直接**终极鬼突脸**扑上来咬你！

![Gemini娘哈气小桌宠 关键帧预览](docs/preview.png)

## ✨ 特性

- **7 段式递增互动（越戳越生气）**
  1. 第 1 下：呼噜一下（摇尾巴）
  2. 第 2 下：呼噜双耳耸动（耳朵 & 呆毛实时形变）
  3. 第 3 下：害羞挡脸
  4. 第 4 下：害羞双耳耸动
  5. 第 5 下：炸毛哈气
  6. 第 6 下：4 倍探头大哈气
  7. 第 7 下：终极鬼突脸（伸爪 / 炸尾）
- **极简轻量**：单文件纯 Python 实现（`tkinter` + `Pillow` + 原生 Win32 API），**零 Electron / 零 WebView**，几乎不吃内存。
- **贴合任务栏**：支持自由拖动、一键回到任务栏边缘、切换置顶、透明抠色置顶显示。
- **防多开 & 无黑框启动**：内置 Windows 互斥锁单实例保护，附带 `启动桌宠.vbs` 无命令行窗口启动脚本。
- **右键直达动作**：右键菜单可直接触发任意一段表情/动作，或恢复暗中观察、回到边缘、切换置顶与退出。

## 🖥️ 运行环境

- Windows 10 / 11
- Python 3.10+（需包含 `tkinter`）
- 依赖库：`Pillow`

## 🚀 快速开始

1. 克隆仓库并安装依赖：

```powershell
git clone https://github.com/q6jz5nen/gemini-haqi-pet.git
cd gemini-haqi-pet
pip install -r requirements.txt
```

2. 启动桌宠：

- **双击 `启动桌宠.vbs`**：静默启动（无黑框），会自动查找系统 `PATH` 中的 `pythonw.exe`。
- **命令行启动**：

```powershell
python pet.py
```

## 📁 目录结构

```text
gemini-haqi-pet/
├── pet.py            # 主程序（单文件）
├── 启动桌宠.vbs       # Windows 无黑框启动脚本
├── requirements.txt  # Python 依赖（Pillow）
├── assets/           # 贴纸与图标素材
├── docs/preview.png  # 关键帧展示总览图
├── LICENSE           # 代码开源协议（MIT）
└── README.md         # 项目说明
```

## 📜 开源协议与素材说明

- **代码部分**：采用 [MIT License](LICENSE) 开源，欢迎 Fork、魔改和提交 PR。
- **素材部分**：`assets/` 目录下的角色立绘与表情贴纸为二创衍生素材，仅限个人学习、交流与非商业展示使用；如需二次分发或商用，请自行替换素材。
