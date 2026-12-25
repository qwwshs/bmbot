"""Berry Melody 谱师查询与管理。

- ``/bmcharter``：按谱师查谱面（自动扩展基元谱师的关联名义组）
- 基元谱师名义（本名）+ 马甲/合作名义关联，持久化于 ``data/bm/charters.json``
- 谱师名义必须能在定数表（``charter`` 字段）中查到，管理命令仅白名单可用
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from .rating import normalize_n10_name, normalized_variants

if TYPE_CHECKING:
    from pathlib import Path

_SEARCH_LIMIT = 20

class CreditGroups:
    """每类创作者独立维护基元名义和合作署名。"""

    def __init__(self) -> None:
        self.groups: dict[str, list[str]] = {}

    def load(self, path: Path) -> None:
        """从文件加载基元创作者关联数据。"""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.groups.clear()
            return
        self.groups.clear()
        for raw_primitive, raw_related in data.items():
            primitive = str(raw_primitive).strip()
            if not primitive:
                continue
            related_list = raw_related if isinstance(raw_related, list) else []
            self.groups[primitive] = [
                str(item).strip() for item in related_list if str(item).strip()
            ]


    def save(self, path: Path) -> None:
        """持久化基元创作者关联数据。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self.groups, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        tmp.replace(path)


    def is_primitive(self, name: str) -> bool:
        """创作者名义是否为基元创作者（本名）。"""
        norm = normalize_n10_name(name)
        return any(normalize_n10_name(primitive) == norm for primitive in self.groups)


    def add_primitive(self, name: str) -> None:
        """把创作者名义设为基元创作者（本名）。"""
        self.groups.setdefault(name.strip(), [])


    def remove_primitive(self, name: str) -> bool:
        """移除基元创作者名义（连同其关联名义），成功返回 True。"""
        norm = normalize_n10_name(name)
        for primitive in list(self.groups):
            if normalize_n10_name(primitive) == norm:
                del self.groups[primitive]
                return True
        return False


    def add_related(self, primitive: str, related: str) -> bool:
        """给基元创作者添加关联名义（马甲/合作名义），已存在返回 False。"""
        primitive = primitive.strip()
        related = related.strip()
        rel_norm = normalize_n10_name(related)
        existing = self.groups.setdefault(primitive, [])
        if any(normalize_n10_name(item) == rel_norm for item in existing):
            return False
        existing.append(related)
        return True


    def remove_related(self, primitive: str, related: str) -> bool:
        """解除基元创作者与某关联名义的关联，成功返回 True。"""
        rel_norm = normalize_n10_name(related)
        existing = self.groups.get(primitive.strip(), [])
        for index, item in enumerate(existing):
            if normalize_n10_name(item) == rel_norm:
                del existing[index]
                return True
        return False


    def get_related(self, primitive: str) -> list[str]:
        """返回基元创作者的关联名义列表。"""
        return list(self.groups.get(primitive.strip(), []))


    def all_primitives(self) -> list[str]:
        """返回全部基元创作者名义。"""
        return list(self.groups)


    def group_of(self, name: str) -> frozenset[str]:
        """返回创作者名义所属的「名义组」：本名 + 全部关联。

        若 ``name`` 是基元或某基元的关联，返回整组；否则只含自身。
        """
        norm = normalize_n10_name(name)
        for primitive, related in self.groups.items():
            if normalize_n10_name(primitive) == norm:
                return frozenset((primitive, *related))
        for primitive, related in self.groups.items():
            for item in related:
                if normalize_n10_name(item) == norm:
                    return frozenset((primitive, *related))
        return frozenset((name,))


charters = CreditGroups()
load_charters = charters.load
save_charters = charters.save
is_primitive = charters.is_primitive
add_primitive = charters.add_primitive
remove_primitive = charters.remove_primitive
add_related = charters.add_related
remove_related = charters.remove_related
get_related = charters.get_related
all_primitives = charters.all_primitives
group_of = charters.group_of


def list_all_charters(constants: dict[str, dict]) -> list[str]:
    """收集定数表中出现的全部谱师名义（去重、排序）。"""
    names: set[str] = set()
    for entry in constants.values():
        for charter in (entry.get("charter") or {}).values():
            if charter:
                names.add(charter)
    return sorted(names)


def search_charters(constants: dict[str, dict], query: str) -> list[str]:
    """搜索谱师：归一化变体精确匹配优先，否则按子串位置排序的模糊匹配。"""
    return search_credits(list_all_charters(constants), query)


def search_credits(all_names: list[str], query: str) -> list[str]:
    q_variants = normalized_variants(query)
    if not any(q_variants):
        return []
    exact = [name for name in all_names if normalized_variants(name) & q_variants]
    if exact:
        return exact
    hits: list[tuple[int, str]] = []
    for name in all_names:
        best = -1
        for qv in q_variants:
            for nv in normalized_variants(name):
                pos = nv.find(qv)
                if pos != -1 and (best == -1 or pos < best):
                    best = pos
        if best != -1:
            hits.append((best, name))
    hits.sort(key=lambda item: (item[0], item[1]))
    return [name for _, name in hits][:_SEARCH_LIMIT]
