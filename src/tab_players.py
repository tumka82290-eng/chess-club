"""Вкладка «Игроки»."""
import flet as ft

import store as store_mod
import flet.canvas as cv


def fields(name="", elo="1500"):
    return (ft.TextField(label="Имя", value=name),
            ft.TextField(label="Эло", value=elo, keyboard_type=ft.KeyboardType.NUMBER))


def show_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def elo_chart(series: list[float], width=320, height=160) -> ft.Control:
    """График Эло после каждой партии (первая точка — до первой партии)."""
    if len(series) < 2:
        return ft.Text("График появится после первой партии", size=12)
    series = series[-40:]
    lo, hi = min(series), max(series)
    if hi - lo < 10:  # плоский ряд не растягиваем на весь экран
        lo, hi = lo - 5, hi + 5
    left, right, top, bottom = 38, 8, 10, 10
    w, h = width - left - right, height - top - bottom
    pts = [(left + w * i / (len(series) - 1), top + h * (1 - (v - lo) / (hi - lo)))
           for i, v in enumerate(series)]
    line = ft.Paint(color=ft.Colors.BLUE, stroke_width=2)
    grid = ft.Paint(color=ft.Colors.GREY_400, stroke_width=1)
    label = ft.TextStyle(size=10, color=ft.Colors.GREY)
    shapes = [cv.Line(left, top, left, top + h, grid),
              cv.Line(left, top + h, left + w, top + h, grid),
              cv.Text(0, top - 6, f"{hi:.0f}", label),
              cv.Text(0, top + h - 6, f"{lo:.0f}", label)]
    shapes += [cv.Line(*a, *b, line) for a, b in zip(pts, pts[1:])]
    shapes += [cv.Circle(x, y, 3, ft.Paint(color=ft.Colors.BLUE)) for x, y in pts]
    return cv.Canvas(shapes, width=width, height=height)


def extras(player: dict | None = None):
    """Комментарий и коэффициент изменения рейтинга (K)."""
    k = store_mod.k_of(player) if player else store_mod.AUTO
    options = [ft.DropdownOption(key=store_mod.AUTO, text="Авто (по правилам FIDE)")]
    options += [ft.DropdownOption(key=str(x), text=str(x))
                for x in sorted({*store_mod.K_CHOICES, *([k] if k != store_mod.AUTO else [])})]
    comment = ft.TextField(label="Комментарий", value=(player or {}).get("comment", ""),
                           dense=True)
    coef = ft.Dropdown(label="Коэффициент K (скорость смены Эло)", width=320,
                       value=str(k), options=options)
    return comment, coef


SORTS = {"elo": "По Эло", "name": "По имени", "games": "По числу партий", "new": "Сначала новые"}


class PlayersTab:
    def __init__(self, page: ft.Page, store, on_change):
        self.page, self.store, self.on_change = page, store, on_change
        self.name, self.elo = fields()
        self.name.on_submit = self.add
        self.comment, self.coef = extras()
        self.error = ft.Text(store.warning, color=ft.Colors.RED)
        self.list = ft.ListView(expand=True)
        self.deleted = None  # последний удалённый: (id, данные)
        self.undo_row = ft.Row(alignment=ft.MainAxisAlignment.CENTER, wrap=True)
        self.viewing = None  # id игрока, чей профиль открыт
        self.search = ft.TextField(label="Поиск по имени и комментарию", dense=True, expand=True,
                                   prefix_icon=ft.Icons.SEARCH,
                                   on_change=lambda e: self.refresh_list())
        self.sort = ft.Dropdown(value="elo", width=170, dense=True,
                                on_select=lambda e: self.refresh_list(),
                                options=[ft.DropdownOption(key=k, text=v)
                                         for k, v in SORTS.items()])
        self.main = [
            ft.ExpansionTile(
                title=ft.Text("Добавить игрока"), leading=ft.Icon(ft.Icons.PERSON_ADD),
                controls=[ft.Column([
                    self.name, self.elo, self.comment, self.coef,
                    ft.FilledButton("Добавить", icon=ft.Icons.PERSON_ADD, on_click=self.add)],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH)]),
            self.error, self.undo_row,
            ft.Row([self.search, self.sort], spacing=8),
            self.list,
            ft.Text("версия 3.1.1", size=11, color=ft.Colors.GREY),
        ]
        self.control = ft.Column(self.main, expand=True,
                                 horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.refresh()

    def add(self, e):
        try:
            self.store.set_player(self.name.value, self.elo.value, comment=self.comment.value,
                                  k=self.coef.value)
        except (ValueError, OSError) as ex:
            self.error.value = str(ex)
            return
        self.error.value, self.name.value, self.comment.value = "", "", ""
        self.on_change()

    def edit(self, pid: str):
        if pid not in self.store.players:
            return
        player = self.store.players[pid]
        name, elo = fields(player["name"], f"{player['elo']:.0f}")
        comment, coef = extras(player)
        error = ft.Text(color=ft.Colors.RED)

        def save(e):
            # не менял поле Эло — не теряем дробную часть рейтинга
            rating = player["elo"] if elo.value == f"{player['elo']:.0f}" else elo.value
            try:
                self.store.set_player(name.value, rating, pid, comment.value, coef.value)
            except (ValueError, OSError) as ex:
                error.value = str(ex)
                return
            self.page.pop_dialog()
            self.on_change()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Изменить игрока"),
            content=ft.Column([name, elo, comment, coef, error], tight=True, width=320),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Сохранить", on_click=save)]))

    def delete(self, pid: str):
        """Без диалога: удаляем сразу, ошибочное удаление можно вернуть."""
        player = self.store.players.get(pid)
        if player:
            self.store.delete_player(pid)
            self.deleted = (pid, player)
            self.error.value = ""
        self.on_change()

    def restore(self, e):
        if self.deleted:
            try:
                self.store.restore_player(*self.deleted)
                self.deleted, self.error.value = None, ""
            except (ValueError, OSError) as ex:
                self.error.value = str(ex)
        self.on_change()

    def open(self, pid: str):
        self.viewing = pid
        self.refresh()
        self.page.update()

    def close(self, e=None):
        self.viewing = None
        self.refresh()
        self.page.update()

    def profile(self, pid: str) -> list[ft.Control]:
        player, st = self.store.players[pid], self.store.stats(pid)
        bold = ft.FontWeight.BOLD
        recent = [ft.ListTile(
            title=ft.Text(f"{r['res']}  {r['name']}"),
            subtitle=ft.Text(f"{show_date(r['date'])}, {'белыми' if r['white'] else 'чёрными'}"),
            dense=True) for r in st["recent"]] or [ft.Text("Партий пока нет")]
        return [
            ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, tooltip="Назад", on_click=self.close),
                    ft.Text(player["name"], size=22, weight=bold, expand=True),
                    ft.TextButton("Изменить", icon=ft.Icons.EDIT,
                                  on_click=lambda e: self.edit(pid))]),
            ft.Text(f"Эло {player['elo']:.0f}  ·  K {self.store.k_label(pid)}", size=18),
            *([ft.Text(player["comment"], italic=True)] if player.get("comment") else []),
            ft.Text(f"Партий: {st['games']}  ·  побед: {st['wins']}  ·  "
                    f"ничьих: {st['draws']}  ·  поражений: {st['losses']}"),
            ft.Text(f"Белыми: {st['white']}, чёрными: {st['black']}"),
            ft.Text("Изменение Эло", weight=bold),
            elo_chart(st["series"]),
            ft.Text("Последние соперники", weight=bold),
            *recent,
        ]

    def refresh(self):
        if self.viewing and self.viewing not in self.store.players:
            self.viewing = None
        if self.viewing:
            self.control.controls = self.profile(self.viewing)
            return
        self.control.controls = self.main
        self.undo_row.controls = [
            ft.Text(f"Удалён: {self.deleted[1]['name']}"),
            ft.TextButton("Вернуть", icon=ft.Icons.UNDO, on_click=self.restore),
        ] if self.deleted else []
        self.refresh_list()

    def refresh_list(self):
        players = self.store.players
        rank = {pid: i for i, (pid, _) in enumerate(self.store.ranking(), start=1)}
        count = {pid: 0 for pid in players}
        for g in self.store.games:
            for pid in (g["white"], g["black"]):
                if pid in count:
                    count[pid] += 1
        query = (self.search.value or "").casefold().strip()
        ids = [pid for pid, p in players.items()
               if not query or query in p["name"].casefold()
               or query in p.get("comment", "").casefold()]
        sorting = {"elo": lambda i: rank[i],
                   "name": lambda i: players[i]["name"].casefold(),
                   "games": lambda i: (-count[i], rank[i]),
                   "new": lambda i: -int(i) if i.isdigit() else 0}[self.sort.value or "elo"]
        self.list.controls = [
            ft.ListTile(
                key=f"player-{pid}",
                leading=ft.Text(str(rank[pid]), size=16),
                title=ft.Text(players[pid]["name"]),
                subtitle=ft.Text(f"Эло {players[pid]['elo']:.0f}  ·  K {self.store.k_label(pid)}"
                                 f"  ·  партий {count[pid]}"
                                 + (f"  ·  {players[pid]['comment']}"
                                    if players[pid].get("comment") else "")),
                data=pid,
                on_click=lambda e: self.open(e.control.data),
                trailing=ft.IconButton(ft.Icons.DELETE_OUTLINE, data=pid,
                                       on_click=lambda e: self.delete(e.control.data)),
            )
            for pid in sorted(ids, key=sorting)
        ] or [ft.Text("Никого не найдено" if players else "Пока нет игроков")]
        try:
            self.list.update()
        except RuntimeError:  # вкладка ещё не добавлена на экран
            pass
