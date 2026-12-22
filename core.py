"""Candidate parsing. No Windows dependencies."""

import re

from dataclasses import dataclass

LANGS = {'en': '英语', 'fr': '法语', 'de': '德语', 'ja': '日语', 'ru': '俄语'}
@dataclass(frozen=True)
class Node:
    text: str
    box: tuple
    role: int = 50007  # UIA ListItem

def parse(nodes, marked):
    """Trust numbering first. Without it require an identified IME list."""
    indexed, items, nums, labels = {}, [], [], []
    for node in nodes:
        v = node.text.strip()
        x, y, r, b = node.box
        if r <= x or b <= y:
            continue
        cy = (y+b)/2
        m = re.fullmatch(r'([1-9])[.、．:：\s]*([\u3400-\u9fff]{1,64})', v)
        if m:
            indexed.setdefault(int(m[1]), m[2])
        elif re.fullmatch(r'[1-9][.、．:：]?', v):
            nums.append((int(v[0]), r, cy, b-y))
        elif re.fullmatch(r'[\u3400-\u9fff]{1,64}', v):
            labels.append((x, cy, v))
            if node.role in (50007,50011,50029):  # ListItem, MenuItem, DataItem
                items.append((x, cy, v))
        elif node.role in (50007,50011,50029):
            # Preserve the slot of a Latin, numeric-mixed or emoji candidate.
            items.append((x, cy, None))
    for i, right, cy, h in nums:
        near = [(x, v) for x, y, v in labels if abs(y-cy) < h*.68 and -3 <= x-right <= max(16,h*1.5)]
        if near:
            indexed.setdefault(i, min(near)[1])
    if indexed and (marked or {1,2}.issubset(indexed)):
        return tuple(sorted(indexed.items()))
    if marked and not indexed and not nums and 1 <= len(items) <= 9:
        # Only infer indices from a single horizontal row of unambiguous list items.
        if max(y for _,y,_ in items)-min(y for _,y,_ in items) <= 7 and len({x for x,_,_ in items}) == len(items):
            return tuple((i,v) for i,(_,_,v) in enumerate(sorted(items),1) if v)
    return ()

def position(panel, work, width, height, gap=4):
    l,t,r,b = panel
    x0,y0,x1,y1 = work
    x = max(x0, min(l,x1-width))
    y = b+gap if b+gap+height <= y1 else t-gap-height
    return x, max(y0, min(y,y1-height))
