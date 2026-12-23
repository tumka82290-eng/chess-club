"""Вкладка «Турнир»: выбор участников и сетка за все места."""
import flet as ft

import export
import logic

CARD_W = 250


class TournamentTab:
    def __init__(self, page: ft.Page, store, on_change, picker=None):
        self.page, self.store, self.on_change, self.picker = page, store, on_change, picker
        self.excluded: set[str] = set()
        self.rated = ft.Switch(label="Менять Эло по результатам", value=True)
        self.fmt = ft.Dropdown(
            label="Формат", width=320, value="rr", on_select=lambda e: self.draw_setup(),
            options=[ft.DropdownOption(key=k, text=v) for k, v in logic.FORMATS.items()])
        self.draw = ft.Switch(label="Жеребьёвка вместо посева по Эло", value=False)
        self.title = ft.TextField(label="Название (по желанию)", width=320, dense=True)
        self.control_time = ft.TextField(label="Контроль времени, например 10+5", width=320,
                                         dense=True)
        self.rounds = ft.Dropdown(label="Число туров", width=320)
        self.control = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO)
        self.refresh()

    def refresh(self):
        if self.store.tournament:
            self.draw_bracket()
        else:
            self.draw_setup()

    # ---------- участники ----------

    def draw_setup(self):
        self.excluded &= set(self.store.players)
        count = len(self.store.players) - len(self.excluded)
        boxes = [ft.Checkbox(label=f"{p['name']} ({p['elo']:.0f})", data=pid,
                             value=pid not in self.excluded, on_change=self.toggle)
                 for pid, p in self.store.ranking()]
        self.start = ft.FilledButton(f"Составить сетку ({count})", icon=ft.Icons.EMOJI_EVENTS,
                                     on_click=self.create, disabled=count < 2)
        fmt = self.fmt.value
        notes = {"rr": "Все играют одинаковое число партий, место определяют очки. "
                       "Самый честный вариант для небольшого клуба.",
                 "sw": "Каждый тур играют с соперниками примерно своей силы, без повторных "
                       "встреч. Подходит, когда игроков много, а времени мало. При нечётном "
                       "числе игроков кто-то пропускает тур и получает 1 очко.",
                 "ko": "Если игроков не 4, 8 или 16, кто-то пропускает круг без игры: "
                       "условия неравные."}
        if fmt == "sw":
            top = logic.max_rounds(max(count, 2))
            self.rounds.options = [ft.DropdownOption(key=str(n), text=str(n))
                                   for n in range(1, top + 1)]
            if self.rounds.value not in [o.key for o in self.rounds.options]:
                self.rounds.value = str(logic.default_rounds(max(count, 2)))
        self.control.controls = [
            ft.Text("Новый турнир", size=20, weight=ft.FontWeight.BOLD),
            self.title, self.control_time, self.fmt,
            ft.Text(notes[fmt], size=12),
            *([self.rounds] if fmt == "sw" else []),
            ft.Text("Кто участвует: снимите галочку с тех, кто не играет"),
            *boxes, self.rated, *([self.draw] if fmt != "rr" else []), self.start,
            *self.history(),
        ]

    def toggle(self, e):
        (self.excluded.discard if e.control.value else self.excluded.add)(e.control.data)
        self.draw_setup()

    def create(self, e):
        ids = [pid for pid, _ in self.store.ranking() if pid not in self.excluded]
        if len(ids) < 2:
            return
        self.store.tournament = logic.create_tournament(self.store.players, ids,
                                                        self.rated.value,
                                                        self.fmt.value, self.draw.value,
                                                        self.title.value or "",
                                                        self.control_time.value or "",
                                                        int(self.rounds.value or 0) or None)
        self.title.value = self.control_time.value = ""
        self.store.save()
        self.on_change()

    # ---------- сетка ----------

    def draw_bracket(self):
        t = self.store.tournament
        info = logic.build(t)
        self.info = info
        rows = self.rows()
        leaderboard = [ft.Text("Итоговые места", size=20, weight=ft.FontWeight.BOLD),
                       *self.tiles(rows), ft.Divider()] if rows else []
        rr = t.get("format") in ("rr", "sw")
        if info["done"]:
            title = f"Победитель: {t['names'][rows[0]['id']]}" if rows else "Турнир окончен"
        else:
            title = "Турнир идёт"
        blocks = []
        for g in info["groups"]:
            matches = [m for m in g["matches"] if not m["phantom"] and not m["bye"]]
            cancelled = [m for m in matches if m.get("cancelled")]
            matches = [m for m in matches if not m.get("cancelled")]
            byes = [t["names"].get(m["winner"], "?") for m in g["matches"] if m["bye"]]
            bye_text = ("Пропускает тур (1 очко): " if t.get("format") == "sw" else
                        "Отдыхает: " if rr else "Без соперника, проходят дальше: ")
            complete = all(m["done"] for m in g["matches"])
            blocks.append(ft.ExpansionTile(
                key=f"group-{g['depth']}-{g['start']}",
                title=ft.Text(logic.group_title(g, t) if rr else
                              f"{logic.group_title(g)}  ·  круг {g['depth'] + 1}",
                              weight=ft.FontWeight.BOLD),
                subtitle=ft.Text("сыграно" if complete else "идёт"),
                expanded=not complete,
                controls=[ft.Row([self.card(m) for m in matches], wrap=True,
                                 alignment=ft.MainAxisAlignment.CENTER),
                          *([ft.Text(bye_text + ", ".join(byes),
                                     size=12)] if byes else []),
                          *([ft.Text("Не играются, игрок выбыл: " + ", ".join(
                              f"{t['names'][m['a']]} — {t['names'][m['b']]}" for m in cancelled),
                                     size=12)] if cancelled else [])]))
        self.control.controls = [
            ft.Row([
                ft.Text(title, size=20, weight=ft.FontWeight.BOLD, expand=True),
                ft.IconButton(ft.Icons.PERSON_OFF, tooltip="Игрок выбыл",
                              on_click=self.ask_withdraw, disabled=info["done"]),
                ft.IconButton(ft.Icons.PRINT, tooltip="Печать / экспорт",
                              on_click=self.export),
                ft.TextButton("Новый", icon=ft.Icons.ADD, on_click=self.ask_new),
            ]),
            *([ft.Text(logic.title(t), size=14)] if logic.title(t) else []),
            ft.Text({"rr": "Победа 1 очко, ничья ½. Места по очкам, затем по личным встречам",
                     "sw": f"Швейцарская система, туров: {t.get('rounds', '?')}. Победа 1 очко, ничья ½. "
                           "Места по очкам, затем по Бухгольцу",
                     "ko": "Проигравшие играют дальше за следующие места"}[t.get("format", "ko")],
                    size=12),
            *([ft.Text("Выбыли: " + ", ".join(t["names"][i] for i in t["out"]), size=12)]
              if t.get("out") else []),
            *leaderboard, *blocks,
        ]

    def export(self, e):
        t = self.store.tournament
        export.show(self.page, self.picker, export.sheet(t, self.store))

    def ask_withdraw(self, e):
        t = self.store.tournament
        who = ft.Dropdown(label="Кто выбыл", width=300,
                          options=[ft.DropdownOption(key=i, text=t["names"][i])
                                   for i in logic.active(t)])
        error = ft.Text(color=ft.Colors.RED)

        def yes(e):
            try:
                if not who.value:
                    raise ValueError("Выберите игрока")
                logic.withdraw(t, who.value)
            except ValueError as ex:
                error.value = str(ex)
                self.page.update()
                return
            self.store.save()
            self.page.pop_dialog()
            self.on_change()

        text = {"ko": "Его несыгранные партии засчитаются соперникам без игры.",
                "rr": "Его несыгранные партии отменятся, в таблице он окажется ниже всех.",
                "sw": "Он не будет участвовать в следующих турах и окажется ниже всех."}
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Игрок выбыл из турнира"),
            content=ft.Column([who, ft.Text(text[t.get("format", "ko")] +
                                            " Это нельзя отменить. Сыгранные партии и Эло остаются.",
                                            size=12), error], tight=True, width=320),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Выбыл", on_click=yes)]))

    def rows(self) -> list[dict]:
        """Таблица законченного турнира; пусто, пока не определены все места."""
        t = self.store.tournament
        rows = logic.standings(t, self.store.players, self.store.games_by_id())
        for row in rows:
            elo = f"{self.store.players[row['id']]['elo']:.0f}"
            row["elo"] = f"{elo} ({row['delta']:+.0f})" if t["rated"] else elo
        return rows

    @staticmethod
    def tiles(rows: list[dict]) -> list[ft.Control]:
        medals = {1: "#e3b341", 2: "#b8bec6", 3: "#cd8c52"}
        tiles = []
        for row in rows:
            color = medals.get(row["rank"])
            tiles.append(ft.ListTile(
                key=f"place-{row['name']}",
                leading=ft.Container(
                    ft.Text(row["place"], weight=ft.FontWeight.BOLD,
                            color="#222222" if color else None),
                    width=44, height=44, border_radius=22, bgcolor=color,
                    alignment=ft.Alignment.CENTER),
                title=ft.Text(row["name"]),
                subtitle=ft.Text((f"Очки: {row['points']:g}  ·  " if "points" in row else "")
                                 + f"побед: {row['wins']}, ничьих: {row['draws']}"
                                 + ("  ·  выбыл" if row.get("out") else "")),
                trailing=ft.Text(row["elo"], size=14),
            ))
        return tiles

    def history(self) -> list[ft.Control]:
        if not self.store.history:
            return []
        return [ft.Divider(),
                ft.Row([ft.Text("Прошлые турниры", size=20, weight=ft.FontWeight.BOLD, expand=True),
                        ft.TextButton("Очистить", icon=ft.Icons.DELETE_SWEEP,
                                      on_click=self.ask_clear_history)])] + [
            ft.ExpansionTile(
                title=ft.Text(entry["date"] + (f"  ·  {entry['title']}" if entry.get("title") else "")),
                subtitle=ft.Text(f"1 место: {entry['rows'][0]['name']}"),
                controls=self.tiles(entry["rows"]))
            for entry in self.store.history
        ]

    def ask_clear_history(self, e):
        def yes(e):
            self.page.pop_dialog()
            self.store.clear_history()
            self.on_change()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Очистить историю турниров?"),
            content=ft.Text(f"Будет удалено турниров: {len(self.store.history)}. "
                            "Это нельзя отменить."),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Очистить", on_click=yes)]))

    def line(self, pid: str | None, match: dict) -> ft.Control:
        won = match["done"] and match["winner"] == pid and not match.get("cancelled")
        name = ft.Text(self.store.tournament["names"].get(pid, "?"), no_wrap=True, expand=True,
                       overflow=ft.TextOverflow.ELLIPSIS,
                       weight=ft.FontWeight.BOLD if won else None,
                       color=ft.Colors.GREEN if won else None)
        row = [name]
        if match["white"] and not match["done"]:  # кружок — цвет фигур
            row.insert(0, ft.Container(
                width=14, height=14, border_radius=7,
                bgcolor="#ffffff" if match["white"] == pid else "#222222",
                border=ft.Border.all(1, "#777777")))
        return ft.Row(row, height=24, spacing=8)

    def card(self, m: dict) -> ft.Control:
        t = self.store.tournament
        first, second = m["a"], m["b"]
        if m["white"] == second:
            first, second = second, first  # белые всегда сверху
        history = ", ".join(g["result"] for g in m["games"])
        if m["bye"]:
            lines = [self.line(m["winner"], m)]
            info = "без соперника, проходит дальше"
        else:
            lines = [self.line(first, m), self.line(second, m)]
            if m.get("forfeit"):
                info = "Неявка: игрок выбыл"
            elif m["done"]:
                info = f"Результат: {history}"
            elif m["games"] and t.get("format") != "rr":
                info = f"Ничьих: {len(m['games'])}, переигровка"
            else:
                info = "Белые сверху"
        lines.append(ft.Text(info, size=12))
        buttons = []
        if not m["done"] and not m["bye"]:
            buttons = [ft.TextButton(text, data=value, tooltip=hint,
                                     on_click=lambda e, m=m: self.record(m, e.control.data))
                       for text, value, hint in (("1-0", "1-0", "Победили белые"),
                                                 ("½", logic.DRAW, "Ничья"),
                                                 ("0-1", "0-1", "Победили чёрные"))]
        if logic.can_undo(t, m):
            buttons.append(ft.IconButton(ft.Icons.UNDO, tooltip="Отменить результат",
                                         on_click=lambda e, m=m: self.undo(m)))
        lines.append(ft.Row(buttons, spacing=0, height=40,
                            alignment=ft.MainAxisAlignment.CENTER))
        return ft.Card(content=ft.Container(ft.Column(lines, spacing=2, tight=True),
                                            padding=10, width=CARD_W))

    def record(self, m, result):
        try:
            logic.record(self.store.tournament, self.store, m, result)
        except ValueError:  # кого-то из пары удалили из списка игроков
            self.page.show_dialog(ft.AlertDialog(
                title=ft.Text("Нельзя записать партию"),
                content=ft.Text("Один из игроков удалён из списка. Верните его во вкладке «Игроки»."),
                actions=[ft.TextButton("Ок", on_click=lambda e: self.page.pop_dialog())]))
            return
        self.store.save()
        self.on_change()

    def undo(self, m):
        logic.undo(self.store.tournament, self.store, m)
        self.store.save()
        self.on_change()

    def ask_new(self, e):
        def yes(e):
            self.page.pop_dialog()
            self.store.archive_tournament(self.rows(), logic.title(self.store.tournament))
            self.on_change()
            self.page.update()

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Завершить этот турнир и составить новый?"),
            content=ft.Text("Таблица сохранится в истории." if logic.finished(self.store.tournament)
                            else "Места не определены: турнир не сохранится. Партии и Эло останутся."),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Да", on_click=yes)]))
