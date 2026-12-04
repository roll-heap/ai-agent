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