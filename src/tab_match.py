"""Вкладка «Подбор»: соперник для игрока или самая равная пара."""
import flet as ft

import logic
from tab_elo import expected


class MatchTab:
    def __init__(self, page: ft.Page, store):
        self.page, self.store = page, store
        self.index = 0  # какой по счёту вариант показываем
        self.player = ft.Dropdown(label="Кому подобрать соперника", width=320,
                                  on_select=self.for_player)
        self.result = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.mode = None
        self.control = ft.Column([
            self.player,
            ft.FilledButton("Подобрать соперника", icon=ft.Icons.PERSON_SEARCH,
                            on_click=self.for_player),
            ft.OutlinedButton("Подобрать пару из всех", icon=ft.Icons.PEOPLE,
                              on_click=self.any_pair),
            ft.Divider(),
            self.result,
        ], expand=True, scroll=ft.ScrollMode.AUTO,
           horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.refresh()

    def refresh(self):
        self.player.options = [ft.DropdownOption(key=i, text=f"{p['name']} ({p['elo']:.0f})")
                               for i, p in self.store.ranking()]
        if self.player.value not in self.store.players:
            self.player.value = None
        self.mode, self.result.controls = None, []

    def for_player(self, e):
        self.mode, self.index = "player", 0
        self.show()

    def any_pair(self, e):
        self.mode, self.index = "pair", 0
        self.show()

    def next(self, e):
        self.index += 1
        self.show()

    def show(self):
        players = self.store.players
        if self.mode == "player":
            pid = self.player.value
            if pid not in players:
                self.result.controls = [ft.Text("Выберите игрока")]
                return
            pairs = logic.opponents_for(players, self.store.games, pid)
        else:
            pairs = logic.best_pairs(players, self.store.games)
        if not pairs:
            self.result.controls = [ft.Text("Нужно минимум 2 игрока")]
            return
        number = self.index % len(pairs)
        pair = pairs[number]
        a, b = players[pair["a"]], players[pair["b"]]
        white = players[pair["white"]]
        games = self.store.games
        chance = expected(a["elo"], b["elo"])
        self.result.controls = [
            ft.Text(a["name"], size=26, weight=ft.FontWeight.BOLD),
            ft.Text(f"{a['elo']:.0f}"),
            ft.Text("против"),
            ft.Text(b["name"], size=26, weight=ft.FontWeight.BOLD),
            ft.Text(f"{b['elo']:.0f}"),
            ft.Text(f"Разница {abs(a['elo'] - b['elo']):.0f}, "
                    f"шансы {chance:.0%} / {1 - chance:.0%}"),
            ft.Text(f"Белые: {white['name']} "
                    f"(белыми {sum(g['white'] == pair['white'] for g in games)}, "
                    f"чёрными {sum(g['black'] == pair['white'] for g in games)})"),
            ft.Text(f"Играли друг с другом: {pair['meetings']}"
                    + ("  ·  недавно" if pair["recent"] else ""),
                    color=ft.Colors.ORANGE if pair["recent"] else None),
            ft.TextButton(f"Другой вариант ({number + 1} из {len(pairs)})",
                          icon=ft.Icons.REFRESH, on_click=self.next),
        ]
