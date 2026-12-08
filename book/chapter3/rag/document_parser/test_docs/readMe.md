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
## 2.1. 切换到conda项目：
```bash
conda activate 你的环境名称
```

## 2.2. 切换到uv项目
```shell
#  退出Conda 环境
conda deactivate
# 创建uv环境并安装python
uv venv --python 3.13
# 激活uv虚拟环境
cd book/chapter3/rag/structure_index/openviking/sdk_practice
source .venv/bin/activate
# 退出uv环境
deactivate
```

# 3、安装openviking客户端
```shell
# 创建 pyproject.toml 文件
uv init --bare
# 安装openviking-sdk
uv add openviking-sdk
```

# 4、安装openviking服务端
终端执行
```shell
uv python install 3.13
uv tool install --python 3.13 openviking --upgrade
openviking-server --help
```
# 4.1 初始化服务
```shell
openviking-server init
```
# 4.2 启动和停止
```shell
# 后台启动
nohup openviking-server > openviking.log 2>&1 &
# 停止
ps aux | grep 'openviking-server'
```