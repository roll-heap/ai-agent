import json
from collections import deque
from dataclasses import dataclass


@dataclass
class Entity:
    # 实体唯一标识
    id: str
    # 实体名称
    name:str
    # 实体类型
    type:str = ''
    # 实体描述
    description:str = ''

@dataclass
class RelationShip:
    # 关系唯一标识
    id:str
    # 起始实体 ID
    source:str
    # 目标实体 ID
    target:str
    # 关系类型
    type:str

entities = [
    Entity(id='CPUID', name='CPUID', type='a', description='CPUID'),
    Entity(id='SSE', name='SSE', type='b', description='SSE'),
    Entity(id='XMM', name='XMM', type='c', description='XMM'),
]

relation_ships = [
    RelationShip(id='CPUID_SSE', source='CPUID', target='SSE', type='detects'),
    RelationShip(id='SSE_XMM', source='SSE', target='XMM', type='uses_register'),
]

graph: dict[str, list[dict[str, str]]] = {}
for entity in entities:
    graph[entity.id] = []

for relation in relation_ships:
    graph[relation.source].append({
        "target":relation.target,
        "relation":relation.type
    })

print(json.dumps(graph, ensure_ascii=False, indent=2))

def find_path(graph: dict, start: str, target: str) -> list[str] | None:
    # 起点和终点相同
    if start == target:
        return [start]
    # 起点不存在
    if start not in graph:
        return None
    # BFS 队列
    queue = deque([start])
    # 记录已访问节点
    visited = {start}
    # 记录每个节点的前驱节点
    parent = {}
    while queue:
        current = queue.popleft()
        # 遍历当前节点的所有出边
        for edge in graph[current]:
            neighbor = edge["target"]
            # 跳过无效节点和已经访问的节点
            if not neighbor or neighbor in visited:
                continue
            visited.add(neighbor)
            parent[neighbor] = current
            # 找到目标节点
            if neighbor == target:
                path = [target]
                # 根据前驱节点反向还原路径
                while path[-1] != start:
                    path.append(parent[path[-1]])
                return path[::-1]
            queue.append(neighbor)
    return None

print(find_path(graph, "CPUID", "XMM"))
print(find_path(graph, "CPUID", "SSE"))
print(find_path(graph, "XMM", "CPUID"))
print(find_path(graph, "CPUID", "CPUID"))

def multi_hop_search(graph: dict[str, list[dict[str, str]]], start: str, max_hops: int) -> list[dict]:
    """从指定实体出发，搜索最大跳数范围内的关系路径"""
    # 起点不存在或最大跳数不合法
    if start not in graph or max_hops <= 0:
        return []
    # 队列元素：
    # 当前实体、实体路径、关系路径
    queue = [(start, [start], [])]
    results = []
    while queue:
        current, entity_path, relation_path = queue.pop(0)
        # 遍历当前实体的所有关系
        for edge in graph[current]:
            neighbor = edge["target"]
            relation = edge["relation"]
            # 避免当前路径形成环
            if neighbor in entity_path:
                continue
            # 构造新的实体路径和关系路径
            new_entity_path = entity_path + [neighbor]
            new_relation_path = relation_path + [relation]
            depth = len(new_relation_path)
            # 保存本次找到的路径
            results.append({
                "entities": new_entity_path,
                "relations": new_relation_path,
                "depth": depth
            })
            # 未达到最大深度，继续向外搜索
            if depth < max_hops and neighbor in graph:
                queue.append((
                    neighbor,
                    new_entity_path,
                    new_relation_path
                ))
    return results

print(multi_hop_search(graph, "CPUID", 2))
print(multi_hop_search(graph, "CPUID", 2))
print(multi_hop_search(graph, "XMM",  2))
print(multi_hop_search(graph, "CPUID",  2))

from collections import deque


def multi_hop_search(
    graph: dict[str, list[dict[str, str]]],
    start: str,
    max_hops: int = 2,
    relation_filter: str | None = None,
    top_k: int = 10
) -> list[dict]:
    """
    从指定实体出发，执行有限深度的多跳关系搜索。

    Args:
        graph: 知识图谱邻接表
        start: 起始实体 ID
        max_hops: 最大搜索跳数
        relation_filter: 关系类型过滤条件
        top_k: 最多返回多少条路径

    Returns:
        多跳搜索结果，每条结果包含实体路径、关系路径和跳数
    """

    # 参数校验：起点不存在、跳数或返回数量无效时，直接返回
    if start not in graph or max_hops <= 0 or top_k <= 0:
        return []

    # BFS 队列：
    # current       当前遍历到的实体
    # entity_path   从起点到当前实体的完整实体路径
    # relation_path 从起点到当前实体的完整关系路径
    queue = deque([(start, [start], [])])

    results = []

    while queue:
        current, entity_path, relation_path = queue.popleft()

        # 遍历当前实体的所有关联关系
        for edge in graph[current]:
            neighbor = edge["target"]
            relation = edge["relation"]

            # 防止同一条路径重复经过实体，避免出现环路
            if neighbor in entity_path:
                continue

            # 构建新的实体路径和关系路径
            new_entity_path = entity_path + [neighbor]
            new_relation_path = relation_path + [relation]

            # 当前路径的跳数等于关系数量
            depth = len(new_relation_path)

            # 关系过滤只决定是否收录结果，不影响后续遍历
            if relation_filter is None or relation == relation_filter:
                results.append({
                    "entities": new_entity_path,
                    "relations": new_relation_path,
                    "depth": depth
                })

            # 尚未达到最大跳数时，继续向下搜索
            # neighbor 必须存在于邻接表中，才能继续遍历
            if depth < max_hops and neighbor in graph:
                queue.append((
                    neighbor,
                    new_entity_path,
                    new_relation_path
                ))

    # 按路径长度排序，优先返回较短的关系路径
    results.sort(key=lambda item: item["depth"])

    # 限制最终返回数量
    return results[:top_k]

print("="*30)
# 1. 默认搜索：返回所有关系路径
result = multi_hop_search(graph, "CPUID")
print(result)

# 2. 限制最大跳数
result = multi_hop_search(graph, "CPUID", max_hops=3)
print(result)

# 3. 只返回指定关系类型的路径
result = multi_hop_search(graph, "CPUID", max_hops=3, relation_filter="uses_register")
print(result)

# 4. 限制最多返回 1 条路径
result = multi_hop_search(graph, "CPUID", max_hops=3, top_k=1)
print(result)

# 5. 组合使用
result = multi_hop_search(graph, "CPUID", max_hops=3, relation_filter="uses_register", top_k=5)
print(result)