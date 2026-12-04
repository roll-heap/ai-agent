# 一、创建uv环境
## 1.1、退出 Conda
```shell
conda deactivate
```

## 1.2、进入 SDK 实践目录
```shell
cd book/chapter3/rag/structure_index/openviking/sdk_practice
```
## 1.3、创建 uv 环境
```shell
uv venv --python 3.13
```

## 1.4、激活 uv 环境
```shell
source .venv/bin/activate
```

## 1.5、验证 Python 路径
```shell
which python
python --version
```

# 2.环境切换
## 2.1. 开发 OpenViking SDK
进入 sdk_practice：
```bash
cd book/chapter3/rag/structure_index/openviking/sdk_practice

uv run python test.py
```

## 2.2、开发其他 Conda 项目
切换到其他项目：
```bash
cd ~/workspace/other-project
conda activate 你的环境名称
python main.py
```

## 2.3. 两种环境如何切换
| 场景                  | 操作                    |
|-----------------------|-------------------------|
| OpenViking SDK        | uv run python test.py   |
| Conda 项目            | conda activate 环境名称 |
| 从 Conda 切回普通终端 | conda deactivate        |

记住一个原则：
- uv run：明确使用当前 uv 项目的虚拟环境。
- conda activate：明确使用指定的 Conda 环境。
两套环境可以共存，不需要迁移，也不需要每次切换项目都先退出 Conda。
