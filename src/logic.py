"""Подбор пар и турнир «за все места». Без интерфейса, чтобы легко проверять.

Турнир: в каждой группе все играют по парам; победители образуют верхнюю
половину группы (борются за верхние места), проигравшие — нижнюю (борются за
следующие места). Так продолжается, пока в группе не останется один человек:
его место и есть итог. В конце определены все места 1, 2, 3 ...
"""
import datetime
import random
from itertools import combinations

DRAW = "½"
RECENT = 3          # «недавно» = среди последних N партий любого из двоих
MEET_PENALTY = 30   # штраф к «разнице Эло» за каждую уже сыгранную встречу
RECENT_PENALTY = 10_000


# ---------- подбор ----------

def meetings(games: list[dict], a: str, b: str) -> int:
    return sum(1 for g in games if {g["white"], g["black"]} == {a, b})


def recently_met(games: list[dict], a: str, b: str) -> bool:
    """Играли друг с другом среди последних RECENT партий кого-то из двоих."""
    for pid in (a, b):
        last = [g for g in games if pid in (g["white"], g["black"])][-RECENT:]
        if any({g["white"], g["black"]} == {a, b} for g in last):
            return True
    return False


def balance(games: list[dict], pid: str) -> int:
    """Сколько раз белыми минус сколько раз чёрными."""
    return sum((g["white"] == pid) - (g["black"] == pid) for g in games)


def pick_white(games: list[dict], a: str, b: str) -> str:
    """Белые — тому, кто реже ими играл; при равенстве — кто был чёрным в прошлый раз."""
    diff = balance(games, a) - balance(games, b)
    if diff:
        return a if diff < 0 else b
    last = [g for g in games if {g["white"], g["black"]} == {a, b}]
    if last:
        return last[-1]["black"]
    return a


def rank_pairs(players: dict, games: list[dict], pairs) -> list[dict]:
    """Пары от самой подходящей. Недавние встречи уходят в конец (но не пропадают)."""
    out = []
    for a, b in pairs:
        n = meetings(games, a, b)
        recent = recently_met(games, a, b)
        score = (abs(players[a]["elo"] - players[b]["elo"]) + MEET_PENALTY * n
                 + (RECENT_PENALTY if recent else 0))
        out.append({"a": a, "b": b, "white": pick_white(games, a, b), "meetings": n,
                    "recent": recent, "score": score})
    out.sort(key=lambda x: (x["score"], players[x["a"]]["name"], players[x["b"]]["name"]))
    return out


def opponents_for(players: dict, games: list[dict], pid: str) -> list[dict]:
    return rank_pairs(players, games, [(pid, i) for i in players if i != pid])


def best_pairs(players: dict, games: list[dict]) -> list[dict]:
    return rank_pairs(players, games, combinations(players, 2))


# ---------- турнир ----------
# Форматы: "rr" — круговой, "sw" — швейцарская система, "ko" — сетка за все места.

FORMATS = {"rr": "Круговой: каждый с каждым",
           "sw": "Швейцарская система: пары по очкам",
           "ko": "Сетка: проигравшие играют за места"}


def seed_order(size: int) -> list[int]:
    """Порядок посева: 1-й и 2-й сильнейшие могут встретиться только в финале."""
    order = [0]
    while len(order) < size:
        n = len(order) * 2
        order = [s for seed in order for s in (seed, n - 1 - seed)]
    return order


def default_rounds(n: int) -> int:
    """Швейцарка: примерно log2(n) туров, но не меньше 3 и не больше n-1."""
    return max(1, min(max_rounds(n), max(3, (n - 1).bit_length())))


def max_rounds(n: int) -> int:
    """Больше туров швейцарка без повторных встреч не гарантирует; для такого случая лучше круговой."""
    return max(min(n - 1, 3), n - 2 if n % 2 else n - 3)


def create_tournament(players: dict, ids: list[str], rated: bool = True,
                      fmt: str = "rr", draw: bool = False, name: str = "",
                      control: str = "", rounds: int | None = None) -> dict:
    """draw=True — жеребьёвка вместо посева по Эло. rounds — число туров швейцарки."""
    if len(ids) < 2:
        raise ValueError("Нужно минимум 2 участника")
    ranked = sorted(ids, key=lambda i: (-players[i]["elo"], players[i]["name"]))
    if draw:
        random.shuffle(ranked)
    if fmt == "ko":
        size = 2
        while size < len(ranked):
            size *= 2
        ranked += [None] * (size - len(ranked))
    t = {"format": fmt, "seeds": ranked,
         "names": {i: players[i]["name"] for i in ids},
         "base": {i: players[i]["elo"] for i in ids},  # Эло на старте турнира
         "rated": rated, "games": [], "out": {}, "away": [], "away_rounds": {}, "manual": {},
         "name": " ".join(name.split())[:60], "control": " ".join(control.split())[:30],
         "date": datetime.date.today().strftime("%d.%m.%Y")}
    if fmt == "sw":
        t["rounds"] = max(1, min(rounds or default_rounds(len(ids)), max_rounds(len(ids))))
    return t


def _balance(t: dict, pid: str, depth: int) -> int:
    return sum((g["white"] == pid) - (g["black"] == pid)
               for g in t["games"] if g["d"] < depth)


def _match(t: dict, a, b, depth: int, index: int) -> dict:
    """Пара сетки на вылет. Ничья — переигровка; неявка выбывшего — победа соперника."""
    out = t.get("out") or {}
    m = {"a": a, "b": b, "depth": depth, "index": index, "bye": False, "phantom": False,
         "done": False, "winner": None, "loser": None, "white": None, "games": [],
         "forfeit": False}
    if a is None or b is None:
        m.update(done=True, bye=a is not None or b is not None, phantom=a is None and b is None)
        m["winner"] = a if b is None else b
        return m
    m["games"] = [g for g in t["games"] if g["d"] == depth and {g["white"], g["black"]} == {a, b}]
    last = m["games"][-1] if m["games"] else None
    if last and last["result"] != DRAW:
        m["done"] = True
        m["winner"] = last["white"] if last["result"] == "1-0" else last["black"]
        m["loser"] = b if m["winner"] == a else a
        m["white"] = last["white"]
    elif a in out or b in out:  # выбыл: партия не играется (a — выше в посеве)
        winner = b if a in out and b not in out else a
        m.update(done=True, forfeit=True, winner=winner, loser=b if winner == a else a)
    elif last:  # ничья: переигровка со сменой цвета
        m["white"] = last["black"]
    else:
        diff = _balance(t, a, depth) - _balance(t, b, depth)
        m["white"] = a if diff < 0 else b if diff > 0 else (a if index % 2 == 0 else b)
    return m


def _rr_match(t: dict, w, b, r: int, i: int) -> dict:
    """Пара кругового/швейцарского турнира: ничья окончательна, выбывший — партия отменена."""
    out = t.get("out") or {}
    m = {"a": w, "b": b, "depth": r, "index": i, "bye": w is None or b is None,
         "phantom": False, "done": False, "winner": None, "loser": None,
         "white": w, "games": [], "cancelled": False}
    if m["bye"]:
        m.update(done=True, winner=w if b is None else b)
        return m
    m["games"] = [g for g in t["games"] if g["d"] == r and {g["white"], g["black"]} == {w, b}]
    if m["games"]:
        res = m["games"][-1]["result"]
        m["done"] = True
        if res != DRAW:
            m["winner"] = w if res == "1-0" else b
            m["loser"] = b if res == "1-0" else w
    elif w in out or b in out:
        m.update(done=True, cancelled=True)
    return m


def _rr_rounds(ids: list) -> list[list[tuple]]:
    """Метод кругов: каждый с каждым, в нечётном составе кто-то отдыхает (None)."""
    ps = list(ids) + ([None] if len(ids) % 2 else [])
    n, rounds = len(ps), []
    bal = {p: 0 for p in ps}  # белые минус чёрные по уже расписанным турам
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            x, y = ps[i], ps[n - 1 - i]
            if bal[x] == bal[y]:
                w, b = (x, y) if (r + i) % 2 == 0 else (y, x)
            else:
                w, b = (x, y) if bal[x] < bal[y] else (y, x)  # белые тому, у кого их меньше
            bal[w] += 1
            bal[b] -= 1
            pairs.append((w, b))
        rounds.append(pairs)
        ps = [ps[0], ps[-1]] + ps[1:-1]
    return rounds


def _build_rr(t: dict) -> dict:
    groups = []
    for r, pairs in enumerate(_rr_rounds(t["seeds"])):
        matches = [_rr_match(t, w, b, r, i) for i, (w, b) in enumerate(pairs)]
        groups.append({"depth": r, "start": 1, "size": len(pairs) * 2, "matches": matches})
    done = all(m["done"] for g in groups for m in g["matches"])
    return {"groups": groups, "places": {}, "done": done, "byes": []}


def _pair(order: list, played: set, strict: bool = False) -> list[tuple] | None:
    """Пары сверху вниз без повторных встреч (перебор с возвратом). Если иначе нельзя —
    None при strict, иначе пары с повторами."""
    steps = [0]

    def solve(rest):
        if not rest:
            return []
        steps[0] += 1
        if steps[0] > 20_000:
            return None
        a = rest[0]
        for j in range(1, len(rest)):
            if frozenset((a, rest[j])) in played:
                continue
            tail = solve(rest[1:j] + rest[j + 1:])
            if tail is not None:
                return [(a, rest[j])] + tail
        return None

    found = solve(order)
    if strict:
        return found
    return found if found is not None else [(order[i], order[i + 1])
                                            for i in range(0, len(order), 2)]


def _build_sw(t: dict) -> dict:
    """Швейцарка: тур создаётся, когда сыгран предыдущий. Пары зависят только от
    результатов прошлых туров, поэтому сетку можно пересчитывать в любой момент."""
    out = t.get("out") or {}
    rank = {p: i for i, p in enumerate(t["seeds"])}
    pts = {p: 0.0 for p in rank}
    played, had_bye, byes, groups = set(), set(), [], []
    for r in range(t["rounds"]):
        away_r = set((t.get("away_rounds") or {}).get(str(r), []))  # нет в зале в этом туре
        order = sorted((p for p in rank if (p not in out or out[p] >= r) and p not in away_r),
                       key=lambda p: (-pts[p], rank[p]))
        bye, pairs = None, None
        if len(order) % 2:  # пропуск тура — слабому из тех, кто его ещё не получал,
            # но так, чтобы остальным нашлись пары без повторов
            cands = [p for p in reversed(order) if p not in had_bye] or [order[-1]]
            for cand in cands:
                rest = [p for p in order if p != cand]
                pairs = _pair(rest, played, strict=True) if rest else []
                if pairs is not None:
                    bye = cand
                    break
            if bye is None:
                bye = cands[0]
            order.remove(bye)
        if not order:
            break
        pairs = pairs if pairs is not None else _pair(order, played)
        colored = []
        for i, (x, y) in enumerate(pairs):
            diff = _balance(t, x, r) - _balance(t, y, r)
            colored.append((x, y) if diff < 0 else (y, x) if diff > 0 else
                           ((x, y) if (r + i) % 2 == 0 else (y, x)))
        man = (t.get("manual") or {}).get(str(r))  # ручная расстановка ведущего
        if man:
            wanted = sorted(order + ([bye] if bye is not None else []))
            given = sorted([p for pair in man["pairs"] for p in pair]
                           + ([man["bye"]] if man.get("bye") else []))
            if wanted == given:
                colored, bye = [tuple(p) for p in man["pairs"]], man.get("bye")
                order = [p for pair in colored for p in pair]
        matches = [_rr_match(t, w, b, r, i) for i, (w, b) in enumerate(colored)]
        if bye is not None:
            matches.append(_rr_match(t, bye, None, r, len(matches)))
        groups.append({"depth": r, "start": 1, "size": len(order) + (bye is not None),
                       "matches": matches, "away": sorted(away_r)})
        if not all(m["done"] for m in matches):
            return {"groups": groups, "places": {}, "done": False, "byes": byes}
        for m in matches:
            if m["bye"]:
                pts[m["winner"]] += 1
                had_bye.add(m["winner"])
                byes.append(m["winner"])
            elif m["games"]:
                played.add(frozenset((m["a"], m["b"])))
                res = m["games"][-1]["result"]
                pts[m["a"]] += {"1-0": 1, "0-1": 0, DRAW: .5}[res]
                pts[m["b"]] += {"1-0": 0, "0-1": 1, DRAW: .5}[res]
    return {"groups": groups, "places": {}, "done": True, "byes": byes}


def _table(t: dict) -> list[dict]:
    """Таблица кругового/швейцарского турнира. Порядок: очки, затем
    (круговой) личные встречи и коэффициент Бергера / (швейцарка) Бухгольц;
    потом победы и Эло. Выбывшие — в конце."""
    ids = list(t["names"])
    out = t.get("out") or {}
    score = {i: {"pts": 0.0, "wins": 0, "draws": 0} for i in ids}
    vs = {i: {} for i in ids}  # vs[a][b] = очки a против b
    for g in t["games"]:
        pts = {"1-0": (1, 0), "0-1": (0, 1), DRAW: (.5, .5)}[g["result"]]
        for pid, other, p in ((g["white"], g["black"], pts[0]), (g["black"], g["white"], pts[1])):
            score[pid]["pts"] += p
            score[pid]["wins"] += p == 1
            score[pid]["draws"] += p == .5
            vs[pid][other] = vs[pid].get(other, 0) + p
    swiss = t.get("format") == "sw"
    if swiss:
        for pid in build(t)["byes"]:
            score[pid]["pts"] += 1

    def key(i):
        if swiss:
            second = sum(score[o]["pts"] for o in vs[i])  # Бухгольц
            third = 0
        else:
            tied = [j for j in ids if score[j]["pts"] == score[i]["pts"]]
            second = sum(vs[i].get(j, 0) for j in tied if j != i)  # личные встречи
            third = sum(score[o]["pts"] * p for o, p in vs[i].items())  # Бергер
        return (i in out, -score[i]["pts"], -second, -third, -score[i]["wins"],
                -t["base"].get(i, 0), t["names"][i])

    return [{"id": i, "out": i in out, **score[i]} for i in sorted(ids, key=key)]


_rr_table = _table  # прежнее имя


def build(t: dict) -> dict:
    """Разворачивает турнир из посева и сыгранных партий.
    Возвращает {"groups": [...], "places": {id: место}, "done": bool, "byes": [...]}."""
    fmt = t.get("format")
    if fmt == "rr":
        return _build_rr(t)
    if fmt == "sw":
        return _build_sw(t)
    rank = {pid: i for i, pid in enumerate(t["seeds"])}
    groups, places = [], {}

    def by_seed(ids):
        return sorted(ids, key=lambda p: rank[p] if p is not None else 10 ** 9)

    def expand(ps, start, depth):
        n = len(ps)
        if n == 1:
            if ps[0] is not None:
                places[ps[0]] = start
            return
        order = seed_order(n)
        matches = [_match(t, ps[order[2 * i]], ps[order[2 * i + 1]], depth, i)
                   for i in range(n // 2)]
        groups.append({"depth": depth, "start": start, "size": n, "matches": matches})
        if not all(m["done"] for m in matches):
            return
        # пустые места (None) в конце группы: они всегда «проигрывают»
        winners = by_seed(m["winner"] for m in matches)
        losers = by_seed(m["loser"] for m in matches)
        expand(winners, start, depth + 1)
        expand(losers, start + n // 2, depth + 1)

    expand(by_seed(t["seeds"]), 1, 0)
    real = sum(1 for p in t["seeds"] if p is not None)
    return {"groups": sorted(groups, key=lambda g: (g["depth"], g["start"])),
            "places": places, "done": len(places) == real, "byes": []}


def active(t: dict) -> list[str]:
    return [i for i in t["names"] if i not in (t.get("out") or {})]


def withdraw(t: dict, pid: str):
    """Игрок выбыл: его несыгранные партии не играются (в сетке — победа соперника),
    в таблице он ниже всех. Сыгранные партии остаются."""
    if pid not in t["names"] or pid in (t.get("out") or {}):
        raise ValueError("Игрок уже выбыл")
    if len(active(t)) <= 2:
        raise ValueError("Должно остаться минимум два игрока")
    groups = build(t)["groups"]
    t.setdefault("out", {})[pid] = groups[-1]["depth"] if groups else 0
    if pid in (t.get("away") or ()):
        t["away"].remove(pid)
    sync_away(t)


# ---------- опоздавшие и ручная расстановка ----------

def current_round(t: dict) -> int:
    groups = build(t)["groups"]
    return groups[-1]["depth"] if groups else 0


def round_started(t: dict) -> bool:
    """В текущем туре/круге уже есть сыгранные партии (пары менять поздно)."""
    r = current_round(t)
    return any(g["d"] == r for g in t["games"])


def set_away(t: dict, pids: list[str]):
    """Кого сейчас нет в зале. В швейцарке, пока тур не начат, они не получают пару
    (0 очков за тур); иначе их партии просто ждут возвращения."""
    pids = [p for p in pids if p in t["names"] and p not in (t.get("out") or {})]
    if len(active(t)) - len(pids) < 2:
        raise ValueError("В зале должно остаться минимум два игрока")
    t["away"] = pids
    sync_away(t)


def sync_away(t: dict):
    """Переносит «нет в зале» в пары нового тура швейцарки (вызывать после каждого результата)."""
    if t.get("format") != "sw" or not t.get("away") and not t.get("away_rounds"):
        return
    info = build(t)
    if not info["groups"]:
        return
    r = info["groups"][-1]["depth"]
    if any(g["d"] == r for g in t["games"]):
        return
    want = sorted(set(t.get("away") or ()) & set(active(t)))
    store = t.setdefault("away_rounds", {})
    if store.get(str(r), []) != want:
        store[str(r)] = want
        (t.get("manual") or {}).pop(str(r), None)  # состав изменился: ручная расстановка устарела


def pairs_now(t: dict) -> tuple[list[tuple], str | None]:
    """Пары текущего тура швейцарки: ([(белые, чёрные)], пропускающий)."""
    groups = build(t)["groups"]
    if not groups:
        return [], None
    ms = groups[-1]["matches"]
    return ([(m["white"], m["b"] if m["white"] == m["a"] else m["a"]) for m in ms if not m["bye"]],
            next((m["winner"] for m in ms if m["bye"]), None))


def swap(t: dict, p1: str, p2: str):
    """Меняет двух игроков местами до начала тура (швейцарка) или игры (сетка).
    ValueError с пояснением для экрана, если нельзя."""
    fmt = t.get("format")
    if p1 == p2:
        raise ValueError("Выберите двух разных игроков")
    if fmt == "rr":
        raise ValueError("В круговом турнире пары менять нельзя")
    if fmt == "ko":
        if t["games"]:
            raise ValueError("В сетке менять места можно только до первой партии")
        seeds = t["seeds"]
        i, j = seeds.index(p1), seeds.index(p2)
        seeds[i], seeds[j] = seeds[j], seeds[i]
        return
    if round_started(t):
        raise ValueError("Тур уже начат: пары менять нельзя")
    r = current_round(t)
    pairs, bye = pairs_now(t)
    pairs = [list(p) for p in pairs]
    flat = [p for pair in pairs for p in pair] + ([bye] if bye else [])
    if p1 not in flat or p2 not in flat:
        raise ValueError("Оба игрока должны играть в этом туре")
    swap_map = {p1: p2, p2: p1}
    pairs = [[swap_map.get(p, p) for p in pair] for pair in pairs]
    bye = swap_map.get(bye, bye)
    played = {frozenset((g["white"], g["black"])) for g in t["games"]}
    for w, b in pairs:
        if frozenset((w, b)) in played:
            raise ValueError(f"{t['names'][w]} и {t['names'][b]} уже играли друг с другом")
    t.setdefault("manual", {})[str(r)] = {"pairs": pairs, "bye": bye}


def reset_manual(t: dict):
    """Возвращает автоматические пары текущего тура швейцарки."""
    (t.get("manual") or {}).pop(str(current_round(t)), None)


def record(t: dict, store, m: dict, result: str):
    """result: '1-0', '0-1' или '½'. Партия попадает и в общий список партий."""
    if m["done"] or m["white"] is None or {m["a"], m["b"]} & set(t.get("away") or ()):
        return  # партия ждёт отсутствующего игрока
    white = m["white"]
    black = m["b"] if white == m["a"] else m["a"]
    game = store.add_game(white, black, result, rated=t["rated"], src="turnir",
                          base=t.get("base"))
    t["games"].append({"gid": game["id"], "d": m["depth"], "white": white,
                       "black": black, "result": result})


def undo(t: dict, store, m: dict):
    if not can_undo(t, m):
        return
    last = t["games"].index(m["games"][-1])
    store.delete_game(t["games"].pop(last)["gid"])


def finished(t: dict) -> bool:
    return build(t)["done"]


def title(t: dict) -> str:
    """Название турнира для заголовков: «Пятничный блиц · 3+2»."""
    return " · ".join(x for x in (t.get("name"), t.get("control")) if x)


def group_title(g: dict, t: dict | None = None) -> str:
    if t and t.get("format") in ("rr", "sw"):
        return f"Тур {g['depth'] + 1}"
    if g["size"] == 2:
        return "Финал" if g["start"] == 1 else f"За {g['start']} место"
    return f"За места {g['start']}–{g['start'] + g['size'] - 1}"


def can_undo(t: dict, m: dict, groups: list[dict] | None = None) -> bool:
    """Отменить можно последнюю партию пары. В круговом — всегда, в остальных —
    пока не начался следующий круг/тур (иначе изменились бы уже сыгранные пары)."""
    if not m["games"]:
        return False
    if t.get("format") == "rr":
        return True
    return not any(g["d"] > m["depth"] for g in t["games"])


def standings(t: dict, players: dict, games: dict[str, dict]) -> list[dict]:
    """Таблица лидеров законченного турнира (пусто, пока места не определены).
    Удалённых игроков в таблице нет, места пересчитываются без них."""
    info = build(t)
    if not info["done"]:
        return []
    if t.get("format") in ("rr", "sw"):
        rows = []
        for row in _table(t):
            if row["id"] not in players:
                continue
            row.update(name=t["names"][row["id"]], points=row["pts"], delta=0.0,
                       wins=int(row["wins"]), draws=int(row["draws"]))
            for g in t["games"]:
                full = games.get(g["gid"])
                if full and row["id"] in (g["white"], g["black"]):
                    row["delta"] += full["delta"].get(row["id"], 0)
            rows.append(row)
        for number, row in enumerate(rows, start=1):
            row["place"], row["rank"] = str(number), number
        return rows
    rows = {pid: {"id": pid, "name": name, "wins": 0, "draws": 0, "delta": 0.0,
                  "pos": info["places"][pid], "out": pid in (t.get("out") or {})}
            for pid, name in t["names"].items() if pid in players}
    for g in t["games"]:
        full = games.get(g["gid"])
        for pid in (g["white"], g["black"]):
            if pid not in rows:
                continue
            row = rows[pid]
            if g["result"] == DRAW:
                row["draws"] += 1
            elif (g["result"] == "1-0") == (g["white"] == pid):
                row["wins"] += 1
            if full:
                row["delta"] += full["delta"].get(pid, 0)
    ordered = sorted(rows.values(), key=lambda r: r["pos"])
    for number, row in enumerate(ordered, start=1):
        row["place"], row["rank"] = str(number), number
    return ordered
