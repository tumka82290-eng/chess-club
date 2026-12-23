"""Игроки, текущий турнир и история турниров в одном JSON-файле.

Linux:   ~/.local/share/chess-club/club.json
Android: личная папка приложения (удаляется вместе с приложением)
"""
import datetime
import json
import os
import sys
from pathlib import Path

K = 20  # обычный коэффициент
K_CHOICES = (10, 20, 30, 40)
AUTO = "auto"  # K по правилам FIDE: 40 первые 30 партий, 10 с Эло 2400, иначе 20


def k_of(player: dict):
    """Выбранный коэффициент: число или "auto" (у старых игроков — 20)."""
    return player.get("k", K)


RESULTS = ("1-0", "0-1", "½")

APP = "chess-club"
# ANDROID_ROOT бывает задан и на ПК с Android SDK, на устройстве он равен /system
ANDROID = sys.platform == "android" or os.environ.get("ANDROID_ROOT") == "/system"


def old_data_dir() -> Path:
    """Где данные лежали раньше (на Android это и сейчас основное место)."""
    return Path(os.environ.get("FLET_APP_STORAGE_DATA")
                or Path(__file__).resolve().parent.parent / "storage" / "data")


def data_dir() -> Path:
    if ANDROID:
        return old_data_dir()
    if sys.platform.startswith("linux"):
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
        return Path(base) / APP
    return Path.home() / f".{APP}"  # Windows, macOS


def default_path() -> Path:
    return data_dir() / "club.json"


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or default_path()
        self.players: dict[str, dict] = {}  # id -> {"name", "elo"}
        self.tournament: dict | None = None
        self.history: list[dict] = []  # таблицы законченных турниров
        self.next_id = 1
        self.games: list[dict] = []  # все партии по порядку добавления
        self.next_game = 1
        self.settings: dict = {"theme": "system"}
        self.warning = ""
        self.load()

    def old_file(self) -> Path | None:
        """Файл со старыми данными (прежнее место хранения), если он есть."""
        old = old_data_dir() / "club.json"
        try:
            if old.is_file() and old.resolve() != self.path.resolve():
                return old
        except OSError:
            pass
        return None

    def import_old(self, old: Path) -> str:
        """Переносит данные из старого файла и удаляет его. Возвращает сообщение."""
        try:
            data = json.loads(old.read_text("utf-8"))
            players, history = data["players"], data.get("history", [])
            games, tournament = data.get("games", []), data.get("tournament")
            next_id = data["next_id"]
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError("Старый файл не читается. Его можно только удалить") from None
        if not self.players and not self.games and not self.history and not self.tournament:
            self.players, self.history, self.games = players, history, games
            self.tournament = tournament if tournament and "seeds" in tournament else None
            self.next_id = next_id
            self.next_game = data.get("next_game", len(games) + 1)
            text = f"Перенесено: игроков {len(players)}, партий {len(games)}"
        else:  # в новом месте уже есть данные: добавляем только недостающих игроков и историю
            have = {p["name"].casefold() for p in self.players.values()}
            added = 0
            for p in players.values():
                if p["name"].casefold() not in have:
                    self.players[str(self.next_id)] = p
                    self.next_id += 1
                    added += 1
            self.history += history
            text = (f"Добавлено игроков: {added}, прошлых турниров: {len(history)}. "
                    "Партии старого файла не переносятся: у игроков другие номера")
        self.save()
        old.unlink(missing_ok=True)
        return text

    def load(self):
        if not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text("utf-8"))
            self.players, self.tournament, self.next_id = (
                data["players"], data["tournament"], data["next_id"])
            self.history = data.get("history", [])
            self.games = data.get("games", [])
            self.next_game = data.get("next_game", len(self.games) + 1)
            self.settings.update(data.get("settings", {}))
            if self.tournament and "seeds" not in self.tournament:
                self.tournament = None  # турнир старого формата не продолжить
                self.warning = "Незаконченный турнир старой версии удалён"
        except (ValueError, KeyError, TypeError):
            backup = self.path.with_suffix(".broken")
            os.replace(self.path, backup)  # не затираем повреждённый файл
            self.warning = f"Файл данных повреждён, сохранён как {backup.name}"

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(
            {"players": self.players, "tournament": self.tournament,
             "history": self.history, "next_id": self.next_id,
             "games": self.games, "next_game": self.next_game,
             "settings": self.settings},
            ensure_ascii=False, indent=1), "utf-8")
        os.replace(temp, self.path)

    def set_player(self, name: str, elo: str, pid: str | None = None,
                   comment: str | None = None, k: int | str | None = None) -> str:
        """Добавляет (pid=None) или меняет игрока. ValueError с текстом для экрана."""
        name = " ".join((name or "").split())
        if not name:
            raise ValueError("Введите имя")
        if any(p["name"].casefold() == name.casefold() and i != pid
               for i, p in self.players.items()):
            raise ValueError("Такой игрок уже есть")
        try:
            rating = float(str(elo).replace(",", "."))
        except ValueError:
            raise ValueError("Эло должно быть числом") from None
        if not 0 <= rating <= 4000:
            raise ValueError("Эло от 0 до 4000")
        old = self.players.get(pid, {})
        if k in (None, ""):
            coef = k_of(old) if old else AUTO  # новым игрокам — автоматический K
        elif k == AUTO:
            coef = AUTO
        else:
            try:
                coef = int(k)
            except ValueError:
                raise ValueError("Коэффициент — целое число") from None
            if not 1 <= coef <= 100:
                raise ValueError("Коэффициент от 1 до 100")
        if comment is None:
            comment = old.get("comment", "")
        if pid is None:
            pid, self.next_id = str(self.next_id), self.next_id + 1
        self.players[pid] = {"name": name, "elo": rating, "k": coef,
                             "comment": " ".join(comment.split())[:200]}
        self.save()
        return pid

    def delete_player(self, pid: str):
        self.players.pop(pid, None)
        self.save()

    def restore_player(self, pid: str, player: dict):
        if any(p["name"].casefold() == player["name"].casefold() for p in self.players.values()):
            raise ValueError("Игрок с таким именем уже есть")
        self.players[pid] = player
        self.save()

    def clear(self, tournaments: bool = False, games: bool = False, players: bool = False):
        """Очистка данных. Игроки тянут за собой всё; партии — идущий турнир (он на них ссылается).
        Эло оставшихся игроков не откатывается."""
        if players:
            tournaments = games = True
            self.players = {}
        if games:
            self.games, self.tournament = [], None
        if tournaments:
            self.history, self.tournament = [], None
        self.save()

    # ---------- партии ----------

    def game(self, gid: int) -> dict | None:
        return next((g for g in self.games if g["id"] == gid), None)

    def games_by_id(self) -> dict:
        return {g["id"]: g for g in self.games}

    def rated_count(self, pid: str) -> int:
        return sum(1 for g in self.games if g["rated"] and pid in (g["white"], g["black"]))

    def k_for(self, pid: str) -> int:
        """Коэффициент игрока сейчас (для «авто» зависит от числа партий и Эло)."""
        player = self.players[pid]
        k = k_of(player)
        if k != AUTO:
            return int(k)
        if self.rated_count(pid) < 30:
            return 40
        return 10 if player["elo"] >= 2400 else 20

    def k_label(self, pid: str) -> str:
        k = k_of(self.players[pid])
        return f"авто ({self.k_for(pid)})" if k == AUTO else str(k)

    def _delta(self, white: str, black: str, result: str, rated: bool,
               base: dict | None = None) -> dict:
        if not rated:
            return {}
        from tab_elo import expected
        score = {"1-0": 1, "0-1": 0, "½": 0.5}[result]
        # в турнире ожидание считается по Эло на старте, а не по «плавающему»
        rating = (lambda p: base[p]) if base and white in base and black in base \
            else (lambda p: self.players[p]["elo"])
        exp = expected(rating(white), rating(black))
        # у каждого игрока свой коэффициент, поэтому изменения не обязаны быть зеркальными
        return {white: self.k_for(white) * (score - exp),
                black: self.k_for(black) * ((1 - score) - (1 - exp))}

    def _check_game(self, white, black, result, date):
        if white == black or white not in self.players or black not in self.players:
            raise ValueError("Выберите двух разных игроков")
        if result not in RESULTS:
            raise ValueError("Выберите результат")
        try:
            return datetime.date.fromisoformat(date).isoformat() if date \
                else datetime.date.today().isoformat()
        except ValueError:
            raise ValueError("Дата в формате ДД.ММ.ГГГГ") from None

    def add_game(self, white: str, black: str, result: str, date: str | None = None,
                 pgn: str = "", rated: bool = True, src: str = "manual",
                 base: dict | None = None) -> dict:
        """date — ISO ГГГГ-ММ-ДД. Эло меняется сразу, если rated."""
        date = self._check_game(white, black, result, date)
        delta = self._delta(white, black, result, rated, base)
        for pid, value in delta.items():
            self.players[pid]["elo"] += value
        game = {"id": self.next_game, "date": date, "white": white, "black": black,
                "wn": self.players[white]["name"], "bn": self.players[black]["name"],
                "result": result, "pgn": pgn.strip(), "delta": delta, "rated": rated,
                "src": src}
        self.next_game += 1
        self.games.append(game)
        self.save()
        return game

    def edit_game(self, gid: int, white: str, black: str, result: str, date: str,
                  pgn: str = "", rated: bool = True) -> dict:
        """Меняет партию: прежнее изменение Эло откатывается, новое считается по
        текущим рейтингам. Номер и место в списке сохраняются."""
        game = self.game(gid)
        if not game:
            raise ValueError("Партия не найдена")
        date = self._check_game(white, black, result, date)
        for pid, value in game["delta"].items():
            if pid in self.players:
                self.players[pid]["elo"] -= value
        delta = self._delta(white, black, result, rated)
        for pid, value in delta.items():
            self.players[pid]["elo"] += value
        game.update(date=date, white=white, black=black, result=result, pgn=pgn.strip(),
                    wn=self.players[white]["name"], bn=self.players[black]["name"],
                    delta=delta, rated=rated)
        self.save()
        return game

    def delete_game(self, gid: int):
        game = self.game(gid)
        if not game:
            return
        for pid, value in game["delta"].items():
            if pid in self.players:
                self.players[pid]["elo"] -= value
        self.games.remove(game)
        self.save()

    def clear_games(self) -> int:
        """Стирает список партий (Эло остаётся как есть). Партии идущего турнира не трогает."""
        keep = {g["gid"] for g in (self.tournament or {}).get("games", [])}
        before = len(self.games)
        self.games = [g for g in self.games if g["id"] in keep]
        self.save()
        return before - len(self.games)

    def clear_history(self):
        self.history = []
        self.save()

    def stats(self, pid: str) -> dict:
        """Партии, победы, ничьи, цвета, ряд Эло и последние соперники игрока."""
        mine = [g for g in self.games if pid in (g["white"], g["black"])]
        out = {"games": len(mine), "wins": 0, "draws": 0, "losses": 0,
               "white": 0, "black": 0, "recent": [], "series": []}
        for g in mine:
            white = g["white"] == pid
            out["white" if white else "black"] += 1
            if g["result"] == "½":
                out["draws"] += 1
            elif (g["result"] == "1-0") == white:
                out["wins"] += 1
            else:
                out["losses"] += 1
        # Эло «после каждой партии»: идём назад от текущего значения
        elo = self.players[pid]["elo"] if pid in self.players else 0
        series = [elo]
        for g in reversed(mine):
            elo -= g["delta"].get(pid, 0)
            series.append(elo)
        out["series"] = series[::-1]  # первая точка — до первой партии
        for g in reversed(mine[-5:]):
            white = g["white"] == pid
            other = g["bn"] if white else g["wn"]
            won = g["result"] == "½" and "½" or ("+" if (g["result"] == "1-0") == white else "−")
            out["recent"].append({"name": other, "res": won, "date": g["date"], "white": white})
        return out

    def timeline(self, pids: list[str]) -> dict[str, list[tuple[int, float]]]:
        """Эло по ходу всех партий клуба: {игрок: [(номер партии, Эло после неё)]}.
        Первая точка — Эло до первой партии игрока."""
        out = {}
        for pid in pids:
            if pid not in self.players:
                continue
            mine = [(i + 1, g) for i, g in enumerate(self.games)
                    if pid in (g["white"], g["black"])]
            elo, back = self.players[pid]["elo"], []
            for i, g in reversed(mine):
                back.append((i, elo))  # Эло после партии i
                elo -= g["delta"].get(pid, 0)
            pts = [(mine[0][0] - 1, elo)] if mine else [(0, elo)]
            pts += back[::-1]
            if pts[-1][0] < len(self.games):
                pts.append((len(self.games), pts[-1][1]))  # дальше рейтинг не менялся
            out[pid] = pts
        return out

    def backup(self) -> dict:
        return {"app": APP, "version": 1, "players": self.players, "next_id": self.next_id,
                "games": self.games, "next_game": self.next_game, "history": self.history,
                "tournament": self.tournament, "settings": self.settings}

    def restore_backup(self, raw: bytes):
        """Заменяет все данные копией. ValueError с текстом для экрана, данные не трогаются."""
        try:
            data = json.loads(raw.decode("utf-8-sig"))
            players, games = data["players"], data.get("games", [])
            history, tournament = data.get("history", []), data.get("tournament")
            if data.get("app") != APP or not isinstance(players, dict):
                raise ValueError
            for pid, p in players.items():
                str(pid), p["name"], float(p["elo"])
            for g in games:
                g["id"], g["white"], g["black"], g["result"], g["date"], g["delta"]
                g.setdefault("pgn", ""), g.setdefault("rated", True), g.setdefault("src", "manual")
                g.setdefault("wn", players.get(g["white"], {}).get("name", "?"))
                g.setdefault("bn", players.get(g["black"], {}).get("name", "?"))
            next_id = int(data.get("next_id", len(players) + 1))
        except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
            raise ValueError("Файл не похож на копию данных этого приложения") from None
        self.players, self.games, self.history = players, games, history
        self.tournament = tournament if tournament and "seeds" in tournament else None
        self.next_id = max(next_id, 1 + max((int(i) for i in players if str(i).isdigit()),
                                            default=0))
        self.next_game = max(int(data.get("next_game", 1)),
                             1 + max((g["id"] for g in games), default=0))
        self.settings.update(data.get("settings", {}))
        self.save()

    def archive_tournament(self, rows: list[dict], title: str = ""):
        """Убирает текущий турнир; rows (таблица законченного) уходит в историю."""
        if rows:
            self.history.insert(0, {
                "date": datetime.date.today().strftime("%d.%m.%Y"), "title": title,
                "rows": [{k: r[k] for k in ("place", "rank", "name", "wins", "draws", "elo",
                                            "points") if k in r} for r in rows]})
        self.tournament = None
        self.save()

    def ranking(self) -> list[tuple[str, dict]]:
        return sorted(self.players.items(),
                      key=lambda item: (-item[1]["elo"], item[1]["name"].casefold()))
