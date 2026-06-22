"""
冒泡排序 (Bubble Sort) 演示
===========================
时间复杂度: O(n²)  最坏/平均
              O(n)    最好（已有序，靠 swapped 标记提前退场）
空间复杂度: O(1)（原地排序）
稳定性: 稳定
"""

from typing import List


def bubble_sort(arr: List[int]) -> List[int]:
    """原地冒泡排序，返回排序后的列表（同时修改原列表）。"""
    n = len(arr)
    if n <= 1:
        return arr

    for i in range(n - 1):
        swapped = False
        # 每轮把剩余元素中最大的 "冒泡" 到末尾
        for j in range(n - 1 - i):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
                swapped = True
        # 一次交换都没有 → 已有序，提前退出
        if not swapped:
            break

    return arr


if __name__ == "__main__":
    test_cases = [
        [64, 34, 25, 12, 22, 11, 90],
        [1, 2, 3, 4, 5],          # 已有序
        [5, 4, 3, 2, 1],          # 逆序
        [3],                       # 单元素
        [],                        # 空列表
        [4, 2, -1, 7, 2],         # 含重复
    ]

    for case in test_cases:
        original = case[:]
        result = bubble_sort(case)
        print(f"{original}  →  {result}")
