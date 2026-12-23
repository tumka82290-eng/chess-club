"""Вкладка «Ещё»: тема, график рейтинга, экспорт рейтинга, копия данных, очистка."""
import datetime
import json

import flet as ft
import flet.canvas as cv

import export

VERSION = "3.1.1"
THEMES = {"system": ("Как в системе", ft.ThemeMode.SYSTEM),
          "light": ("Светлая", ft.ThemeMode.LIGHT),
          "dark": ("Тёмная", ft.ThemeMode.DARK)}
PALETTE = ["#2f6fd0", "#d9822b", "#2e9d5a", "#c8434b", "#8a5cc2", "#1f9fae", "#a8892a", "#6b7280"]


def apply_theme(page: ft.Page, store):
    page.theme_mode = THEMES.get(store.settings.get("theme"), THEMES["system"])[1]


def rating_chart(store, pids: list[str], width=320, height=200) -> ft.Control:
    """Эло выбранных игроков по ходу всех партий клуба."""
    lines = store.timeline(pids)
    pts = [p for line in lines.values() for p in line]
    if len(store.games) < 1 or not pts:
        return ft.Text("График появится после первой партии", size=12)
    lo, hi = min(y for _, y in pts), max(y for _, y in pts)
    if hi - lo < 10:
        lo, hi = lo - 5, hi + 5
    steps = max(len(store.games), 1)
    left, right, top, bottom = 38, 8, 10, 10
    w, h = width - left - right, height - top - bottom
    xy = lambda x, y: (left + w * x / steps, top + h * (1 - (y - lo) / (hi - lo)))
    grid = ft.Paint(color=ft.Colors.GREY_400, stroke_width=1)
    label = ft.TextStyle(size=10, color=ft.Colors.GREY)
    shapes = [cv.Line(left, top, left, top + h, grid),
              cv.Line(left, top + h, left + w, top + h, grid),
              cv.Text(0, top - 6, f"{hi:.0f}", label),
              cv.Text(0, top + h - 6, f"{lo:.0f}", label)]
    legend = []
    for n, (pid, line) in enumerate(lines.items()):
        color = PALETTE[n % len(PALETTE)]
        paint = ft.Paint(color=color, stroke_width=2)
        points = [xy(x, y) for x, y in line]
        shapes += [cv.Line(*a, *b, paint) for a, b in zip(points, points[1:])]
        shapes += [cv.Circle(*points[-1], 3, ft.Paint(color=color))]
        legend.append(ft.Row([ft.Container(width=10, height=10, bgcolor=color, border_radius=5),
                              ft.Text(f"{store.players[pid]['name']} {store.players[pid]['elo']:.0f}",
                                      size=12)], spacing=4))
    return ft.Column([cv.Canvas(shapes, width=width, height=height),
                      ft.Text(f"По оси X: партии клуба по порядку (всего {steps})", size=11),
                      ft.Row(legend, wrap=True, spacing=12)], tight=True)


class SettingsTab:
    def __init__(self, page: ft.Page, store, on_change, picker=None):
        self.page, self.store, self.on_change, self.picker = page, store, on_change, picker
        self.status = ft.Text("", size=12)
        self.theme = ft.Dropdown(
            label="Тема", width=320, value=store.settings.get("theme", "system"),
            on_select=self.set_theme,
            options=[ft.DropdownOption(key=k, text=v[0]) for k, v in THEMES.items()])
        self.control = ft.Column([
            ft.Text("Внешний вид", size=18, weight=ft.FontWeight.BOLD), self.theme,
            ft.Divider(),
            ft.Text("Рейтинг", size=18, weight=ft.FontWeight.BOLD),
            ft.OutlinedButton("График рейтинга по времени", icon=ft.Icons.SHOW_CHART,
                              on_click=self.chart_dialog),
            ft.OutlinedButton("Печать / экспорт таблицы рейтинга", icon=ft.Icons.PRINT,
                              on_click=self.export_rating),
            ft.Divider(),
            ft.Text("Данные", size=18, weight=ft.FontWeight.BOLD),
            ft.Text("Копия хранит игроков, партии, турниры и настройки одним файлом. "
                    "Ей можно перенести данные на другое устройство.", size=12),
            ft.OutlinedButton("Сохранить копию данных", icon=ft.Icons.SAVE_ALT,
                              on_click=self.save_backup),
            ft.OutlinedButton("Загрузить копию данных", icon=ft.Icons.UPLOAD_FILE,
                              on_click=self.load_backup),
            ft.OutlinedButton("Очистить данные…", icon=ft.Icons.DELETE_SWEEP,
                              on_click=self.clear_dialog),
            self.status,
            ft.Text(f"версия {VERSION}", size=11, color=ft.Colors.GREY),
        ], expand=True, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.START)

    def refresh(self):
        pass

    def say(self, text: str, error: bool = False):
        self.status.value, self.status.color = text, ft.Colors.RED if error else None
        self.page.update()

    # ---------- тема ----------

    def set_theme(self, e):
        self.store.settings["theme"] = self.theme.value
        self.store.save()
        apply_theme(self.page, self.store)
        self.page.update()

    # ---------- график и экспорт ----------

    def chart_dialog(self, e):
        ranked = [pid for pid, _ in self.store.ranking()]
        if not ranked:
            self.say("Сначала добавьте игроков")
            return
        chosen = set(ranked[:5])
        holder = ft.Column(tight=True)

        def redraw():
            holder.controls = [rating_chart(self.store, [p for p in ranked if p in chosen])]

        def toggle(e):
            (chosen.add if e.control.value else chosen.discard)(e.control.data)
            redraw()
            self.page.update()

        redraw()
        boxes = ft.Column([ft.Checkbox(label=self.store.players[p]["name"], data=p,
                                       value=p in chosen, on_change=toggle) for p in ranked],
                          height=140, scroll=ft.ScrollMode.AUTO)
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("График рейтинга"),
            content=ft.Column([holder, ft.Text("Показать игроков:", size=12), boxes],
                              tight=True, scroll=ft.ScrollMode.AUTO, width=340),
            actions=[ft.TextButton("Закрыть", on_click=lambda e: self.page.pop_dialog())]))

    def export_rating(self, e):
        if not self.store.players:
            self.say("Сначала добавьте игроков")
            return
        export.show(self.page, self.picker, export.rating_sheet(self.store),
                    "Рейтинг клуба", "reiting")

    # ---------- копия ----------

    async def save_backup(self, e):
        data = json.dumps(self.store.backup(), ensure_ascii=False, indent=1).encode("utf-8")
        name = f"chess-club-{datetime.date.today().isoformat()}.json"
        self.say(await export.save_file(self.picker, data, name, "json"))

    async def load_backup(self, e):
        if self.picker is None:
            return
        files = await self.picker.pick_files(allowed_extensions=["json"], with_data=True)
        if not files:
            return
        f = files[0]
        try:
            raw = f.bytes if f.bytes is not None else open(f.path, "rb").read()
        except (OSError, TypeError):
            self.say("Не удалось прочитать файл", True)
            return

        def yes(e):
            self.page.pop_dialog()
            try:
                self.store.restore_backup(raw)
            except (ValueError, OSError) as ex:
                self.say(str(ex), True)
                return
            self.theme.value = self.store.settings.get("theme", "system")
            apply_theme(self.page, self.store)
            self.on_change()
            self.say(f"Загружено: игроков {len(self.store.players)}, "
                     f"партий {len(self.store.games)}")

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Заменить данные копией?"),
            content=ft.Text("Все текущие игроки, партии и турниры будут заменены данными "
                            f"из файла «{f.name}». Это нельзя отменить: сначала лучше "
                            "сохранить копию текущих данных."),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Заменить", on_click=yes)]))

    # ---------- очистка ----------

    def clear_dialog(self, e):
        boxes = {
            "tournaments": ft.Checkbox(label="История турниров и текущий турнир"),
            "games": ft.Checkbox(label="Партии (и текущий турнир)"),
            "players": ft.Checkbox(label="Игроки (и всё остальное)"),
        }
        note = ft.Text("Отметьте, что удалить. Это нельзя отменить. "
                       "Эло оставшихся игроков не изменится.", size=12)

        def ok(e):
            chosen = {k: b.value for k, b in boxes.items()}
            self.page.pop_dialog()
            if not any(chosen.values()):
                return
            try:
                self.store.clear(**chosen)
            except OSError:
                self.say("Не удалось записать файл", True)
                return
            self.on_change()
            self.say("Данные удалены")

        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Очистить данные"),
            content=ft.Column([*boxes.values(), note], tight=True, width=320),
            actions=[ft.TextButton("Отмена", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Удалить", on_click=ok)]))
