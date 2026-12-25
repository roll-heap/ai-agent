import inspect
from functools import wraps
from time import perf_counter

from loguru import logger


def log(func):
    """记录 Service 方法的入参、出参、耗时和异常。"""
    signature = inspect.signature(func)
    method_name = func.__qualname__

    def get_arguments(args, kwargs):
        bound = signature.bind_partial(*args, **kwargs)
        return {key: value for key, value in bound.arguments.items() if key not in ("self", "cls")}

    if inspect.iscoroutinefunction(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start = perf_counter()
            arguments = get_arguments(args, kwargs)
            try:
                logger.bind(service_args=arguments).info("Service 开始调用 | method={}", method_name)
                result = await func(*args, **kwargs)
                (logger.bind(service_args=arguments, service_result=result, elapsed_seconds=round(perf_counter() - start, 3))
                .info("Service 调用成功 | method={}", method_name))
                return result
            except Exception:
                (logger.bind(service_args=arguments, elapsed_seconds=round(perf_counter() - start, 3))
                 .exception("Service 调用异常 | method={}", method_name))
                raise
        return async_wrapper

    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        start = perf_counter()
        arguments = get_arguments(args, kwargs)
        try:
            logger.bind(service_args=arguments).info("Service 开始调用 | method={}", method_name)
            result = func(*args, **kwargs)
            (logger.bind(service_args=arguments, service_result=result, elapsed_seconds=round(perf_counter() - start, 3))
            .info("Service 调用成功 | method={}", method_name,))
            return result
        except Exception:
            (logger.bind(service_args=arguments, elapsed_seconds=round(perf_counter() - start, 3))
                        .exception("Service 调用异常 | method={}", method_name))
            raise
    return sync_wrapper