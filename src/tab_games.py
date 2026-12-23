"""Вкладка «Партии»: список сыгранных партий, добавление (по желанию с PGN)."""
import datetime
import re

import flet as ft

RESULT_TEXT = {"1-0": "Победили белые (1-0)", "½": "Ничья (½)", "0-1": "Победили чёрные (0-1)"}
PGN_RESULT = {"1-0": "1-0", "0-1": "0-1", "1/2-1/2": "½"}


def show_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def parse_date(text: str) -> str:
    """ДД.ММ.ГГГГ -> ISO; ValueError с текстом для экрана."""
    try:
        return datetime.datetime.strptime(text.strip(), "%d.%m.%Y").date().isoformat()
    except ValueError:
        raise ValueError("Дата в формате ДД.ММ.ГГГГ") from None


def parse_pgn(text: str) -> dict:
    """Достаёт из PGN теги White, Black, Result, Date (без библиотеки chess)."""
    tags = dict(re.findall(r'\[(\w+)\s+"([^"]*)"\]', text))
    out = {"white": tags.get("White", ""), "black": tags.get("Black", ""),
           "result": PGN_RESULT.get(tags.get("Result", "")), "date": None}
    m = re.fullmatch(r"(\d{4})\.(\d{2})\.(\d{2})", tags.get("Date", ""))
    if m:
        out["date"] = f"{m[3]}.{m[2]}.{m[1]}"
    return out


class GamesTab:
    def __init__(self, page: ft.Page, store, on_change, picker=None):
        self.page, self.store, self.on_change, self.picker = page, store, on_change, picker
        self.list = ft.ListView(expand=True)
        self.f_player = ft.Dropdown(value="", width=180, dense=True,
                                    on_select=lambda e: self.refresh_list())
        self.f_src = ft.Dropdown(value="", width=180, dense=True,
                                 on_select=lambda e: self.refresh_list(),
                                 options=[ft.DropdownOption(key="", text="Все партии"),
                                          ft.DropdownOption(key="manual", text="Ручные"),
                                          ft.DropdownOption(key="turnir", text="Турнирные")])
        self.f_period = ft.Dropdown(value="", width=180, dense=True,
                                    on_select=lambda e: self.refresh_list(),
                                    options=[ft.DropdownOption(key="", text="За всё время"),
                                             ft.DropdownOption(key="7", text="7 дней"),
                                             ft.DropdownOption(key="30", text="30 дней"),
                                             ft.DropdownOption(key="365", text="Год")])
        self.count = ft.Text("", size=12)
        self.control = ft.Column([
            ft.Row([ft.FilledButton("Добавить партию", icon=ft.Icons.ADD, on_click=self.add),
                    ft.TextButton("Очистить", icon=ft.Icons.DELETE_SWEEP,
                                  on_click=self.ask_clear)], wrap=True),
            ft.Row([self.f_player, self.f_src, self.f_period], wrap=True, spacing=8),
            self.count,
            self.list,
        ], expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.refresh()

    def locked(self, gid: int) -> bool:
        """Партии идущего турнира удаляются только отменой результата в турнире."""
        t = self.store.tournament
        return bool(t) and any(g["gid"] == gid for g in t["games"])

    def refresh(self):
        keep = self.f_player.value
        self.f_player.options = [ft.DropdownOption(key="", text="Все игроки")] + [
            ft.DropdownOption(key=i, text=p["name"]) for i, p in self.store.ranking()]
        if keep and keep not in self.store.players:
            self.f_player.value = ""
        self.refresh_list()

    def refresh_list(self):
        games = sorted(self.store.games, key=lambda g: (g["date"], g["id"]), reverse=True)
        if self.f_player.value:
            games = [g for g in games if self.f_player.value in (g["white"], g["black"])]
        if self.f_src.value:
            games = [g for g in games if g["src"] == self.f_src.value]
        if self.f_period.value:
            since = (datetime.date.today()
                     - datetime.timedelta(days=int(self.f_period.value))).isoformat()
            games = [g for g in games if g["date"] >= since]
        self.count.value = (f"Показано {len(games)} из {len(self.store.games)}"
                            if len(games) != len(self.store.games) else "")
        self.list.controls = [self.tile(g) for g in games] or [
            ft.Text("Партий пока нет" if not self.store.games else "Под фильтр ничего не подошло")]
        try:
            self.count.update()
            self.list.update()
        except RuntimeError:  # вкладка ещё не добавлена на экран
            pass

    def tile(self, g: dict) -> ft.Control:
        extra = []
        if g["delta"]:
            extra.append(f"Эло {g['delta'].get(g['white'], 0):+.0f} / "
                         f"{g['delta'].get(g['black'], 0):+.0f}")
        if g["pgn"]:
            extra.append("PGN")
        if g["src"] == "turnir":
            extra.append("турнир")
        return ft.ListTile(
            key=f"game-{g['id']}", data=g["id"],
            title=ft.Text(f"{g['wn']} — {g['bn']}"),
            subtitle=ft.Text(" · ".join([show_date(g["date"]), g["result"]] + extra)),
            on_click=lambda e: self.detail(e.control.data))

    def ask_clear(self, e):
        def yes(e):
            self.page.pop_dialog()
            self.store.clear_games()
            self.on_change()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Очистить список партий?"),
            content=ft.Text(f"Будет удалено партий: {len(self.store.games)}. Текущее Эло игроков "
                            "не изменится, но графики и статистика в профилях обнулятся. "
                            "Партии идущего турнира останутся. Это нельзя отменить."),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Очистить", on_click=yes)]))

    # ---------- просмотр ----------

    def detail(self, gid: int):
        g = self.store.game(gid)
        if not g:
            return

        def delete(e):
            self.page.pop_dialog()
            self.store.delete_game(gid)
            self.on_change()

        body = [ft.Text(f"{show_date(g['date'])}   {g['result']}")]
        if g["pgn"]:
            body.append(ft.TextField(value=g["pgn"], multiline=True, read_only=True,
                                     min_lines=3, max_lines=10))
        if self.locked(gid):
            body.append(ft.Text("Партия идущего турнира: отменить её можно в «Турнире»",
                                size=12))
        def edit(e):
            self.page.pop_dialog()
            self.add(preset={"white": g["white"], "black": g["black"], "result": g["result"],
                             "date": show_date(g["date"]), "pgn": g["pgn"],
                             "rated": g["rated"]}, edit_gid=gid)

        actions = [ft.TextButton("Закрыть", on_click=lambda e: self.page.pop_dialog())]
        if not self.locked(gid):
            actions[:0] = [ft.TextButton("Удалить", icon=ft.Icons.DELETE_OUTLINE, on_click=delete),
                           ft.TextButton("Изменить", icon=ft.Icons.EDIT, on_click=edit)]
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"{g['wn']} — {g['bn']}"),
            content=ft.Column(body, tight=True, width=320), actions=actions))

    # ---------- добавление ----------

    def add(self, e=None, preset: dict | None = None, edit_gid: int | None = None):
        players = self.store.ranking()
        if len(players) < 2:
            self.page.show_dialog(ft.AlertDialog(
                title=ft.Text("Нужно минимум 2 игрока"),
                actions=[ft.TextButton("Ок", on_click=lambda e: self.page.pop_dialog())]))
            return
        preset = preset or {}
        options = [ft.DropdownOption(key=i, text=f"{p['name']} ({p['elo']:.0f})")
                   for i, p in players]
        white = ft.Dropdown(label="Белые", width=300, options=options, value=preset.get("white"))
        black = ft.Dropdown(label="Чёрные", width=300, options=list(options), value=preset.get("black"))
        result = ft.Dropdown(label="Результат", width=300, value=preset.get("result"),
                             options=[ft.DropdownOption(key=k, text=v)
                                      for k, v in RESULT_TEXT.items()])
        date = ft.TextField(label="Дата", value=preset.get("date") or
                            datetime.date.today().strftime("%d.%m.%Y"))
        rated = ft.Switch(label="Пересчитать Эло", value=preset.get("rated", True))
        pgn = ft.TextField(label="PGN (по желанию)", multiline=True, min_lines=2, max_lines=6,
                           value=preset.get("pgn", ""))
        error = ft.Text(color=ft.Colors.RED)

        def fill(e=None):
            info = parse_pgn(pgn.value or "")
            by_name = {p["name"].casefold(): i for i, p in self.store.players.items()}
            missing = []
            for field, key in ((white, "white"), (black, "black")):
                if info[key]:
                    pid = by_name.get(info[key].casefold())
                    if pid:
                        field.value = pid
                    else:
                        missing.append(info[key])
            if info["result"]:
                result.value = info["result"]
            if info["date"]:
                date.value = info["date"]
            error.value = ("Нет в списке игроков: " + ", ".join(missing)) if missing else ""
            self.page.update()

        async def from_file(e):
            if self.picker is None:
                return
            files = await self.picker.pick_files(allowed_extensions=["pgn", "txt"],
                                                 with_data=True)
            if not files:
                return
            f = files[0]
            try:
                raw = f.bytes if f.bytes is not None else open(f.path, "rb").read()
                pgn.value = raw.decode("utf-8", errors="replace")
            except (OSError, TypeError):
                error.value = "Не удалось прочитать файл"
                self.page.update()
                return
            fill()

        def save(e):
            try:
                if not (white.value and black.value):
                    raise ValueError("Выберите белых и чёрных")
                args = (white.value, black.value, result.value, parse_date(date.value),
                        pgn.value or "", rated.value)
                if edit_gid:
                    self.store.edit_game(edit_gid, *args)
                else:
                    self.store.add_game(*args)
            except (ValueError, OSError) as ex:
                error.value = str(ex)
                self.page.update()
                return
            self.page.pop_dialog()
            self.on_change()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Изменить партию" if edit_gid else "Новая партия"),
            content=ft.Column([
                white, black, result, date, rated, pgn,
                ft.Row([ft.TextButton("Из файла", icon=ft.Icons.FILE_OPEN, on_click=from_file),
                        ft.TextButton("Заполнить из PGN", on_click=fill)], wrap=True),
                error], tight=True, scroll=ft.ScrollMode.AUTO, width=340),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Сохранить", on_click=save)]))
