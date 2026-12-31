"""
Python 协程（Coroutine）详解
一、什么是协程
协程（Coroutine） 是一种用户态的轻量级线程，由程序自身控制调度，而非操作系统内核抢占式调度。
核心特点：
协作式调度：协程主动通过 await 让出控制权
极低开销：创建/切换协程的成本远低于线程（微秒级 vs 毫秒级）
适用场景：I/O 密集型（网络请求、文件读写、数据库查询）；不适用于 CPU 密集型（应用多进程或 ProcessPoolExecutor）。
"""
import asyncio
import time

import aiohttp


async def hello():
    """原生协程"""
    print("start")
    await asyncio.sleep(1)  # 挂起点
    print("end")
    return "OK"

async def agen():
    """特殊形式：异步生成器 / 异步上下文管理器"""
    for i in range(3):
        await asyncio.sleep(1)
        yield i
    # 异步上下文管理器
    async with aiohttp.ClientSession() as s:
        ...

"""
三、核心语法
    语法	                说明
async def	定义协程函数，调用后返回协程对象（不会立即执行）
await expr	挂起当前协程，等待 awaitable 完成
async for	异步迭代
async with	异步上下文管理
关键理解：调用 async def 函数只返回一个协程对象，必须交给时间循环（await或run）才会执行
"""

# hel =  hello()      # 只是写成对象，未执行
# print(hel)          # <coroutine object hello at 0x137be9f00>
# asyncio.run(hel)    # 这样才会执行


# ==========================
# 事件循环（Event Loop）
# ==========================
"""
事件循环是协程的"调度器"，负责：
1、维护任务队列
2、运行协程，遇到 await 时挂起当前协程
3、当 I/O 就绪时，唤醒对应协程
"""
async def main():
    print("start main")
    await asyncio.sleep(1)
    print("end main")

# 方式1:一次性运行
# asyncio.run(main())
# 方式2:手动创建循环（旧式，一般不用）
# loop = asyncio.new_event_loop()
# asyncio.set_event_loop(loop)
# loop.run_until_complete(main())
# loop.close()


# ==========================
# 并发执行：Task与gather
# ==========================
"""
1. asyncio.create_task() —— 把协程包装成任务并调度
"""
async def worker(name, t):
    print(f"{name} start")
    await asyncio.sleep(t)
    print(f"{name} done")
    # if name == "B":
    #     raise ValueError("B抛错")
    return name

async def main():
    # 创建任务，立即开始调度，不阻塞
    task_a = asyncio.create_task(worker("A", 2))
    task_b = asyncio.create_task(worker("B", 1))
    # 等待任务完成
    result1 = await task_a
    result2 = await task_b
    print("result1:", result1, "\nresult2:", result2)

# asyncio.run(main())

"""
2. asyncio.gather()：并发运行多个 awaitable
    函数	                                                行为
gather(...)	                        是非结构化并发，并发执行全部，按顺序返回结果；若 return_exceptions=True 则异常作为结果返回,没有“失败即取消”的语义，程序不会报错。异常被静默地混进了数据里。如果下游代码没有逐个 isinstance(r, Exception) 检查，这个错误就永远消失了
asyncio.TaskGroup() (3.11+)	        结构化并发，任一任务异常可取消其他任务
asyncio.wait(...)	                可控制 FIRST_COMPLETED / FIRST_EXCEPTION / ALL_COMPLETED
"""
async def main():
    results = await asyncio.gather(
        worker("A", 2),
        worker("B", 1),
        worker("C", 3),
        return_exceptions=True
    )
    print(results)  # ['A', 'B', 'C']

# asyncio.run(main())

"""
3. TaskGroup（Python 3.11+，推荐）
对比之下：
维度	            gather(return_exceptions=True)	        TaskGroup
异常处理	        异常混入结果列表，静默失败	            以 ExceptionGroup 抛出，不会被忽略
失败时其他任务	继续运行，浪费资源	                    自动取消其余任务
并发结构	        非结构化，生命周期难追踪	            结构化，async with 块内全部收敛
取消传播	        语义模糊	                            清晰、可靠
可读性	        需手动分流结果	                    直接 t.result() 取结果
"""
async def main():
    async with asyncio.TaskGroup() as tg:
        t1 = tg.create_task(worker("A", 2))
        t2 = tg.create_task(worker("B", 1))
        t3 = tg.create_task(worker("C", 3))
    results = {t1.result(), t2.result(), t3.result()}
    print(results)

# asyncio.run(main())

# ==========================
# 异步 I/O 常用库
# ==========================
"""
   库	                            用途	                        备注
asyncio	            标准库事件循环与 TCP/UDP/子进程	            内置
aiohttp	            异步 HTTP 客户端/服务端	                最常用
httpx异步              HTTP 客户端	                        现代、支持 HTTP/2
aiofiles	            异步文件读写	                            底层线程池
asyncpg	            PostgreSQL 异步驱动	                    高性能
aiomysql / aioredis	MySQL / Redis 异步	                        —
aiosqlite	            SQLite 异步	                            底层线程池
"""
async def fetch(url, session):
    async with session.get(url) as resp:
        return await resp.text()

async def main():
    async with aiohttp.ClientSession() as session:
        htmls = await asyncio.gather(*[fetch(f"https://example.com/{i}", session) for i in range(5)])
    print([len(h) for h in htmls])

# asyncio.run(main())

# ==========================
# 七、超时、取消与异常处理
# ==========================
"""1、超时  """
async def slow():
    await asyncio.sleep(10)

async def main():
    try:
        await asyncio.wait_for(slow(), timeout=2)
    except asyncio.TimeoutError:
        print("超时")

# Python3.11+ 推荐
async def main2():
    async with asyncio.timeout(2):
        await slow()

# asyncio.run(main2())


"""
2、取消任务
取消是协作式的：协程必须在 await 处才会收到 CancelledError
若需要在取消时清理资源，用 try/finally 或 asyncio.shield
"""
async def main():
    task = asyncio.create_task(slow())
    await asyncio.sleep(0.5)
    task.cancel()   # 请求取消
    try:
        await task
    except asyncio.CancelledError:
        print("已取消")

# asyncio.run(main())

"""3、异常传播"""
async def bad():
    raise ValueError("boom")

async def main():
    try:
        await bad()
    except ValueError as e:
        print(f"捕获：{e}")
    # results 中含 ValueError 实例，不抛出
    results = await asyncio.gather(bad(), worker("A", 1), return_exceptions=True)
    return results
# results = asyncio.run(main())
# print("results:", results)

# ==========================
# 七、超时、取消与异常处理
# ==========================
"""陷阱1:在协程里用同步阻塞调用"""
async def bad():
    time.sleep(1)          # 阻塞整个事件循环！所有协程都被卡住

async def good():
    await asyncio.sleep(1) # 正确
# 若必须调用同步阻塞函数，用 loop.run_in_executor() 或 asyncio.to_thread()：
def block_to_function(t:int):
    time.sleep(t)
    return t

async def main():
    result = await asyncio.to_thread(block_to_function, 3)  # 3.9+
    return result

result = asyncio.run(main())
print(result)

"""陷阱 2：忘记 await;若想并发，必须 create_task 或 gather。"""
async def main():
    # worker("A", 1) # 只是创建协程对象，永远不会执行，还会警告
    # await worker("A", 1)

    # 正确做法
    result1 = await asyncio.create_task(worker("A", 1))
    result2 = await asyncio.create_task(worker("B", 1))
    return [result1, result2]

# result = asyncio.run(main())
# print(result)

"""陷阱 3：create_task 后不保存引用  做法：保存到集合，或使用 TaskGroup。"""
async def main():
    # asyncio.create_task(worker("A", 1))  # 任务可能被 GC 回收，导致"fire and forget"丢失

    # 正确做法
    async with asyncio.TaskGroup() as group:
        t1 = group.create_task(worker("A", 1))
        t2 = group.create_task(worker("B", 2))
    return [t1.result(), t2.result()]

result = asyncio.run(main())
print(result)

""" 陷阱 4：在协程中调用 asyncio.run"""
async def main():
    asyncio.run(worker("A", 1))  # RuntimeError: asyncio.run() cannot be called from a running event loop

"""
最佳实践速查
1、统一入口：asyncio.run(main())，不要手动管理 loop
2、并发用 gather / TaskGroup，别顺序 await
3、I/O 库要异步化：aiohttp/asyncpg/aiofiles 等
4、阻塞函数用 to_thread 包装
5、设置超时，防止卡死
6、结构化并发：优先 TaskGroup（3.11+）
7、避免在协程里做 CPU 重计算，用 ProcessPoolExecutor 或 to_thread
8、异常处理要显式：gather 默认会抛异常，需要 return_exceptions=True 时明确表达意图
"""
