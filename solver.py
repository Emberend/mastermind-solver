import itertools
import json
import os
import collections
import sys
import tempfile
from typing import List, Tuple, Dict

Color = int
Code = Tuple[Color, ...]


def multiset_intersection(a, b) -> int:
    """两个多重集的交集大小。"""
    ca = collections.Counter(a)
    cb = collections.Counter(b)
    return sum(min(ca[k], cb[k]) for k in ca.keys() & cb.keys())


def calculate_feedback(secret: Code, guess: Code, groups: List[List[int]]) -> Tuple[int, int]:
    """
    按 Embers 的 AlchemyRecipeBase#getResult 逻辑计算黑白点。

    - groups 把基座位置按材料分组，同一材料的基座不可区分；
    - 黑点：每个材料组内，secret 与 guess 的象征多重集交集之和；
    - 白点：全局象征多重集交集减去黑点。

    当所有材料都不同时，groups 是 n 个单元素组，这里等价于标准 Mastermind。
    """
    n = len(secret)

    # 材料全不同时退化为标准 Mastermind，用数组计数比 Counter 快很多
    if len(groups) == n:
        max_color = max(max(secret), max(guess))
        secret_count = [0] * (max_color + 1)
        guess_count = [0] * (max_color + 1)

        black = 0
        for s, g in zip(secret, guess):
            if s == g:
                black += 1
            else:
                secret_count[s] += 1
                guess_count[g] += 1

        white = sum(min(a, b) for a, b in zip(secret_count, guess_count))
        return black, white

    black = 0
    for group in groups:
        secret_group = [secret[i] for i in group]
        guess_group = [guess[i] for i in group]
        black += multiset_intersection(secret_group, guess_group)

    white = multiset_intersection(secret, guess) - black
    return black, white


def parse_groups(labels: List[str], n: int) -> List[List[int]]:
    """按材料标签分组，返回每个材料对应的基座位置列表。"""
    if len(labels) != n:
        raise ValueError(f"需要 {n} 个材料标签，但你输入了 {len(labels)} 个")

    groups_by_label: Dict[str, List[int]] = {}
    for index, label in enumerate(labels):
        groups_by_label.setdefault(label, []).append(index)
    return list(groups_by_label.values())


def build_candidates(m: int, groups: List[List[int]]) -> List[Code]:
    """
    生成所有候选答案。

    同一材料组内的象征顺序没有意义，所以每组只生成
    combinations_with_replacement，组内数值保持升序作为规范形式。
    """
    n = sum(len(group) for group in groups)
    options = [
        list(itertools.combinations_with_replacement(range(m), len(group)))
        for group in groups
    ]

    candidates: List[Code] = []
    for combo in itertools.product(*options):
        values = [0] * n
        for group, vals in zip(groups, combo):
            for index, value in zip(group, vals):
                values[index] = value
        candidates.append(tuple(values))
    return candidates


def find_next_guess(
    S: List[Code],
    search_space: List[Code],
    groups: List[List[int]],
    only_a: bool = False,
) -> Code:
    """用 Minimax 选下一个猜测。S 是当前候选，search_space 是所有规范候选。

    only_a=True 时，只用黑点（A）作为反馈，不区分白点。
    """
    if len(S) == 1:
        return S[0]

    # 限制猜测池大小，避免大配方时 O(候选数 × 猜测数) 过慢
    MAX_GUESS_POOL = 500
    if len(search_space) > MAX_GUESS_POOL:
        step = max(1, len(search_space) // MAX_GUESS_POOL)
        pool: List[Code] = list(search_space[::step][:MAX_GUESS_POOL])
    else:
        pool = list(search_space)

    # 当前候选本身通常是不错的猜测，补充一部分进来
    pool_set = set(pool)
    if len(S) <= MAX_GUESS_POOL:
        pool.extend(g for g in S if g not in pool_set)
    else:
        step = max(1, len(S) // MAX_GUESS_POOL)
        pool.extend(g for g in S[::step][:MAX_GUESS_POOL] if g not in pool_set)

    min_max_score = float("inf")
    best_guesses: List[Code] = []
    S_set = set(S)

    for guess in pool:
        feedback_counts: Dict[object, int] = collections.defaultdict(int)
        for code in S:
            black, white = calculate_feedback(code, guess, groups)
            key = black if only_a else (black, white)
            feedback_counts[key] += 1

        max_score = max(feedback_counts.values()) if feedback_counts else 0
        if max_score < min_max_score:
            min_max_score = max_score
            best_guesses = [guess]
        elif max_score == min_max_score:
            best_guesses.append(guess)

    # 平分时优先选当前候选内的猜测
    for guess in best_guesses:
        if guess in S_set:
            return guess
    return best_guesses[0]


def get_first_guess(
    m: int,
    n: int,
    groups: List[List[int]],
    all_candidates: List[Code],
    only_a: bool = False,
) -> Code:
    """获取首猜，按 m、n、材料分组和反馈模式缓存，避免重复计算。"""
    signature = "_".join("-".join(map(str, group)) for group in groups)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cache_dir = os.path.join(base_dir, "cache")
    try:
        os.makedirs(cache_dir, exist_ok=True)
    except OSError:
        # 打包成单文件后程序目录可能只读，缓存不是必需功能
        cache_dir = os.path.join(tempfile.gettempdir(), "mastermind-solver-cache")
        os.makedirs(cache_dir, exist_ok=True)
    suffix = "_a" if only_a else ""
    filename = os.path.join(
        cache_dir, f"first_guess_{m}_{n}_{signature}{suffix}.json"
    )

    try:
        with open(filename, "r") as f:
            return tuple(json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"读取首猜缓存失败: {e}，将重新计算。")

    total = len(all_candidates)
    if total > 1000:
        # 候选较多时不计算完整 minimax，直接用启发式首猜
        guess_values = [min(i // 2, m - 1) for i in range(n)]
        for group in groups:
            sorted_values = sorted(guess_values[i] for i in group)
            for index, value in zip(group, sorted_values):
                guess_values[index] = value
        guess = tuple(guess_values)
    else:
        guess = find_next_guess(all_candidates, all_candidates, groups, only_a)

    try:
        with open(filename, "w") as f:
            json.dump(list(guess), f)
    except Exception as e:
        print(f"保存首猜缓存失败: {e}")

    return guess


def feedback_matches(
    secret: Code,
    guess: Code,
    groups: List[List[int]],
    a: int,
    b: int,
    only_a: bool = False,
) -> bool:
    """判断 secret 在猜测 guess 下是否会产生指定反馈。"""
    black, white = calculate_feedback(secret, guess, groups)
    if only_a:
        return black == a
    return black == a and white == b


def filter_candidates(
    all_candidates: List[Code],
    history: List[Tuple[Code, int, int]],
    groups: List[List[int]],
    only_a: bool = False,
) -> List[Code]:
    """根据已有的猜测和反馈过滤候选。"""
    return [
        code for code in all_candidates
        if all(
            feedback_matches(code, guess, groups, a, b, only_a)
            for guess, a, b in history
        )
    ]


def format_guess(guess: Code) -> str:
    return " ".join(map(str, guess))


def read_line(prompt: str) -> str:
    """读取一行输入；管道输入结束时优雅退出。"""
    try:
        return input(prompt)
    except EOFError:
        print("\n输入结束。")
        sys.exit(0)


def main():
    try:
        m_str, n_str = read_line("输入 m (象征池数量) 和 n (材料数量)，用空格分隔: ").split()
        m = int(m_str)
        n = int(n_str)
    except ValueError:
        print("输入无效")
        return

    if m <= 0 or n <= 0:
        print("m 和 n 必须是正整数。")
        return

    try:
        labels = read_line(
            f"按基座顺序输入 {n} 个材料标签（相同材料用同一标签，例如 a a b c）: "
        ).split()
        groups = parse_groups(labels, n)
    except ValueError as e:
        print(e)
        return

    print(f"{m} 种象征，{n} 个材料。")
    print(f"材料分组（按基座位置）: {groups}")

    mode = read_line("反馈模式（1=完整 A B，2=仅 A）[1]: ").strip()
    only_a = (mode == "2")
    if only_a:
        print("仅 A 模式：每轮只输入荧光斑点数，白点不参与判断。")

    try:
        all_candidates = build_candidates(m, groups)
    except MemoryError:
        print("候选空间过大，无法在内存中生成。")
        return

    print(f"总候选数: {len(all_candidates)}")
    if not all_candidates:
        print("没有候选。")
        return

    history: List[Tuple[Code, int, int]] = []

    # 支持补录之前的反馈，不用重新摆前面的轮次
    if read_line("是否有之前的反馈要补录？(y/N): ").strip().lower() == "y":
        if only_a:
            print(f"每行输入 {n} 个象征编号 + A，例如：0 0 1 1 1；空行结束。")
        else:
            print(f"每行输入 {n} 个象征编号 + A + B，例如：0 0 1 1 1 0；空行结束。")

        while True:
            line = read_line("补录> ").strip()
            if not line:
                break

            parts = line.split()
            expected = n + 1 if only_a else n + 2
            if len(parts) != expected:
                if only_a:
                    print(f"格式不对：需要 {n} 个猜测编号 + A")
                else:
                    print(f"格式不对：需要 {n} 个猜测编号 + A + B")
                continue

            try:
                guess = tuple(int(x) for x in parts[:n])
                a = int(parts[n])
                b = 0 if only_a else int(parts[n + 1])
            except ValueError:
                print("请输入整数。")
                continue

            if any(x < 0 or x >= m for x in guess):
                print(f"猜测编号必须在 0..{m - 1}。")
                continue
            if a < 0 or a > n:
                print(f"反馈不合法：A 必须在 0..{n}。")
                continue
            if not only_a and (b < 0 or a + b > n):
                print(f"反馈不合法：A+B 不能超过 {n}。")
                continue

            history.append((guess, a, b))

    S = filter_candidates(all_candidates, history, groups, only_a)
    if not S:
        print("补录的反馈无解。请检查材料分组、象征编号或斑点数是否读错。")
        return

    if history and history[-1][1] == n:
        print("补录历史中最后一轮已经成功。")
        return

    print(f"当前剩余 {len(S)} 种可能性。")

    guesses = len(history)
    while True:
        if len(S) == 1:
            current_guess = S[0]
        elif not history:
            # 首轮用缓存（或计算）的首猜
            current_guess = get_first_guess(m, n, groups, all_candidates, only_a)
        else:
            current_guess = find_next_guess(S, all_candidates, groups, only_a)

        guesses += 1
        print(f"\n第 {guesses} 次猜测: {format_guess(current_guess)}")
        print("同一材料组内的基座可以互换，数字顺序不重要。")

        if only_a:
            line = read_line("请输入 A（荧光斑点数，输入 u 撤销上一轮）: ").strip()
        else:
            line = read_line("请输入 A 和 B（荧光斑点 淡色斑点，输入 u 撤销上一轮）: ").strip()

        if line.lower() == "u":
            if history:
                history.pop()
                S = filter_candidates(all_candidates, history, groups, only_a)
                guesses -= 1
                print("已撤销上一轮。")
                continue
            else:
                print("没有可撤销的反馈。")
                continue

        if only_a:
            try:
                A = int(line)
            except Exception:
                print("输入无效，请输入一个整数。")
                continue
            B = 0
        else:
            try:
                a_str, b_str = line.split()
                A, B = int(a_str), int(b_str)
            except Exception:
                print("输入无效，请输入两个整数。")
                continue

        if A < 0 or A > n:
            print(f"反馈不合法：A 必须在 0..{n}。")
            continue
        if not only_a and (B < 0 or A + B > n):
            print(f"反馈不合法：A+B 不能超过 {n}。")
            continue

        if A == n:
            print(f"成功！答案是 {format_guess(current_guess)}，共用 {guesses} 次猜测。")
            break

        next_S = [
            code for code in S
            if feedback_matches(code, current_guess, groups, A, B, only_a)
        ]

        if not next_S:
            print("这个反馈和当前候选矛盾，没有匹配的可能性。")
            if only_a:
                print("请检查：荧光斑点数是否读对、材料是否补齐、基座数量是否恰好 n 个、材料分组是否正确。")
            else:
                print("请检查：荧光/淡色是否读反、材料是否补齐、基座数量是否恰好 n 个、材料分组是否正确。")
            print("本轮反馈没有计入，可以重新输入。")
            continue

        history.append((current_guess, A, B))
        S = next_S
        print(f"剩余 {len(S)} 种可能性。")


if __name__ == "__main__":
    main()
