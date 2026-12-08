# claudeCode安装

## 1、下载插件

node.js

git

CC-switch git上搜索下载，切换大模型工具，核心配置文件`claude.json`，它是 cc-switch（claude-code-switch）管理 Claude 配置的核心文件

## 2、安装

```shell
npm install -g @anthropic-ai/claude-code
```



输入 claude

如果登录报错跟国外的网络连接不上，那么就添加如下配置

```shell
# 打开claude的配置文件
cat ~/.claude.json
# 在文件中添加如下配置
"hasCompletedOnboarding": true,
```

## 3、安装CC-switch

下载地址：https://github.com/farion1231/cc-switch/releases/tag/v3.12.2，选择对应的系统进行下载

## 4、安装skills

### 4.1、skill仓库地址：https://github.com/markschwandt/claude-skills-package.git

```shell
# 复制所有技能到全局目录
cp -r claude-skills-package/skills/* ~/.claude/skills/
```

### 4.2、通过 Claude Code 界面添加自定义路径（推荐）

1. 打开 Claude Code 应用
2. 进入**Settings（设置）** → **Skills（技能）**
3. 在**Global（全局）** 或 **Project（项目）** 部分点击**Add Directory（添加目录）**
4. 输入名称并选择包含技能的文件夹路径
5. 点击**OK**确认，启用对应复选框JetBrains

**优势**：可灵活管理多个技能目录，随时启用 / 禁用特定目录

### 4.3、使用

以presentation-deck 为例子

| 文件夹名称        | 完整路径                  | 核心用途                                                 | 适用场景                     |
| ----------------- | ------------------------- | -------------------------------------------------------- | ---------------------------- |
| presentation-deck | skills/presentation-deck/ | 通用演示文稿制作，支持幻灯片结构设计、内容规划、视觉布局 | 商务汇报、产品演示、项目提案 |

在Claude code界面中输入

```
/presentation-deck 具体描述
```

